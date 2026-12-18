"""PII detectors: Presidio recognizers, Presidio with spaCy NER, GLiNER models, IndicNER."""

from __future__ import annotations

import logging
import sys
import time
from typing import Any

from common import LENGTHS, load_env, make_text, rss_mb, save, stats

log = logging.getLogger("bench.pii")
PII_TEXT = "My Aadhaar is 2345 6789 0123 and my mobile is 9876543210. Please call Ravi Kumar. "
GLINER_LABELS = ["person", "phone number", "aadhaar number", "pan number", "bank account number", "address", "email"]


def with_pii(lang: str, chars: int) -> str:
    return (PII_TEXT + make_text(lang, chars))[:chars]


def timeit(fn: Any, texts: list[str], warm: int = 2) -> list[float]:
    for t in texts[:warm]:
        fn(t)
    out = []
    for t in texts:
        s = time.perf_counter()
        fn(t)
        out.append((time.perf_counter() - s) * 1000)
    return out


def presidio(quick: bool, out: dict[str, Any]) -> None:
    from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
    from presidio_analyzer.nlp_engine import NlpEngineProvider
    from presidio_analyzer import predefined_recognizers as pr

    india = [getattr(pr, n)() for n in ("InAadhaarRecognizer", "InPanRecognizer", "InGstinRecognizer", "InVoterRecognizer", "InPassportRecognizer", "InVehicleRegistrationRecognizer")]
    reps = 8 if quick else 20

    # recognizers only, no NLP engine
    rec_ms: dict[str, Any] = {}
    for lang in ("en", "hi", "hinglish"):
        for length, chars in LENGTHS.items():
            texts = [with_pii(lang, chars)] * reps
            rec_ms[f"{lang}/{length}"] = stats(timeit(lambda t: [r.analyze(t, entities=r.supported_entities) for r in india], texts))
    out["presidio_recognizers_only"] = {"recognizers": [type(r).__name__ for r in india], "cells": rec_ms}

    before = rss_mb()
    t = time.perf_counter()
    nlp = NlpEngineProvider(nlp_configuration={"nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": "en_core_web_lg"}]}).create_engine()
    registry = RecognizerRegistry()
    registry.load_predefined_recognizers(nlp_engine=nlp)
    for r in india:
        registry.add_recognizer(r)
    engine = AnalyzerEngine(nlp_engine=nlp, registry=registry, supported_languages=["en"])
    load_ms = (time.perf_counter() - t) * 1000
    cells: dict[str, Any] = {}
    detail: dict[str, Any] = {}
    for lang in ("en", "hi", "hinglish"):
        for length, chars in LENGTHS.items():
            texts = [with_pii(lang, chars)] * reps
            cells[f"{lang}/{length}"] = stats(timeit(lambda x: engine.analyze(text=x, language="en"), texts))
    found = engine.analyze(text=PII_TEXT, language="en")
    detail["entities_on_sample"] = sorted({(r.entity_type, round(r.score, 2)) for r in found})
    out["presidio_spacy_lg"] = {"load_ms": load_ms, "rss_delta_mb": rss_mb() - before, "cells": cells, **detail}
    log.info("presidio done, spacy-lg load %.0f ms", load_ms)


def gliner(quick: bool, out: dict[str, Any]) -> None:
    from gliner import GLiNER
    import torch

    reps = 6 if quick else 15
    for name in ("knowledgator/gliner-pii-base-v1.0", "urchade/gliner_multi_pii-v1"):
        key = "gliner:" + name
        try:
            before = rss_mb()
            t = time.perf_counter()
            model = GLiNER.from_pretrained(name)
            load_ms = (time.perf_counter() - t) * 1000
            rss = rss_mb() - before
            devices = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])
            res: dict[str, Any] = {"load_ms": load_ms, "rss_delta_mb": rss, "devices": {}}
            for dev in devices:
                try:
                    model = model.to(dev)
                    cells = {}
                    for lang in ("en", "hi", "hinglish"):
                        for length in ("short", "medium"):
                            texts = [with_pii(lang, LENGTHS[length])] * reps
                            cells[f"{lang}/{length}"] = stats(timeit(lambda x: model.predict_entities(x, GLINER_LABELS, threshold=0.5), texts, warm=2))
                    ents = model.predict_entities(PII_TEXT, GLINER_LABELS, threshold=0.5)
                    res["devices"][dev] = {"cells": cells, "sample_entities": sorted({(e["label"], e["text"]) for e in ents})}
                except Exception as exc:  # device not supported by the library
                    res["devices"][dev] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
            out[key] = res
            log.info("%s done", key)
            del model
        except Exception as exc:
            out[key] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
            log.warning("%s failed: %s", key, exc)


def indic_ner(quick: bool, out: dict[str, Any]) -> None:
    import os

    token = load_env().get("HF_TOKEN")
    if token:
        os.environ["HF_TOKEN"] = token
    from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline

    try:
        before = rss_mb()
        t = time.perf_counter()
        tok = AutoTokenizer.from_pretrained("ai4bharat/IndicNER")
        model = AutoModelForTokenClassification.from_pretrained("ai4bharat/IndicNER")
        pipe = pipeline("token-classification", model=model, tokenizer=tok, aggregation_strategy="simple")
        load_ms = (time.perf_counter() - t) * 1000
        reps = 6 if quick else 15
        cells = {}
        for lang in ("hi", "hinglish", "en"):
            for length in ("short", "medium"):
                texts = [make_text(lang, LENGTHS[length])] * reps
                cells[f"{lang}/{length}"] = stats(timeit(lambda x: pipe(x), texts))
        sample = pipe("मेरा नाम रवि कुमार है और मैं दिल्ली में रहता हूँ।")
        out["indicner"] = {"load_ms": load_ms, "rss_delta_mb": rss_mb() - before, "cells": cells, "sample": [(s["entity_group"], s["word"]) for s in sample]}
    except Exception as exc:
        out["indicner"] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
        log.warning("indicner failed: %s", exc)


def run(quick: bool) -> None:
    out: dict[str, Any] = {}
    for step in (presidio, gliner, indic_ner):
        try:
            step(quick, out)
        except Exception as exc:
            out[step.__name__ + "_error"] = f"{type(exc).__name__}: {exc}"[:300]
            log.exception("%s failed", step.__name__)
    print(save("pii", out))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run("--quick" in sys.argv)
