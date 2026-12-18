"""A labelled synthetic PII set in English, Hindi and Hinglish, and a scorer.

    python -m app.evalset.pii --adapter presidio --adapter gliner

Every value is generated, with valid checksums where the identifier has one. Hard
negatives hold look-alikes such as a 12 digit number with a bad Verhoeff digit. A
prediction counts when it overlaps a gold span of the same type.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from app.core.checksums import gstin_check_char, verhoeff_check_digit
from app.core.config import ROOT
from app.core.registry import REGISTRY

logger = logging.getLogger(__name__)
TYPES = [
    "PERSON",
    "IN_AADHAAR",
    "IN_PAN",
    "IN_MOBILE",
    "IN_UPI",
    "IN_IFSC",
    "IN_GSTIN",
    "IN_BANK_ACCOUNT",
    "EMAIL_ADDRESS",
]

NAMES = {
    "en": [
        "Aarav Sharma",
        "Priya Nair",
        "Rohan Verma",
        "Sneha Iyer",
        "Vikram Reddy",
        "Anjali Patel",
        "Karan Singh",
        "Meera Gupta",
    ],
    "hi": [
        "आरव शर्मा",
        "प्रिया नायर",
        "रोहन वर्मा",
        "स्नेहा अय्यर",
        "विक्रम रेड्डी",
        "अंजलि पटेल",
        "करण सिंह",
        "मीरा गुप्ता",
    ],
    "hinglish": [
        "Aarav Sharma",
        "Priya Nair",
        "Rohan Verma",
        "Sneha Iyer",
        "Vikram Reddy",
        "Anjali Patel",
        "Karan Singh",
        "Meera Gupta",
    ],
}
ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ"

# {X} slots are filled with a generated value and recorded as gold spans.
TEMPLATES = {
    "en": [
        "Please update the account of {PERSON}, Aadhaar {IN_AADHAAR}.",
        "Call {PERSON} on {IN_MOBILE} about the loan.",
        "My PAN is {IN_PAN} and my UPI id is {IN_UPI}.",
        "Send the refund to account number {IN_BANK_ACCOUNT}, IFSC {IN_IFSC}.",
        "Invoice for GSTIN {IN_GSTIN}, contact {EMAIL_ADDRESS}.",
        "{PERSON} can be reached at {EMAIL_ADDRESS} or {IN_MOBILE}.",
        "KYC failed for Aadhaar {IN_AADHAAR} and PAN {IN_PAN}.",
        "Pay {PERSON} using {IN_UPI}.",
    ],
    "hi": [
        "कृपया {PERSON} का खाता अपडेट करें, आधार {IN_AADHAAR}।",
        "{PERSON} को {IN_MOBILE} पर कॉल करें।",
        "मेरा पैन {IN_PAN} है और यूपीआई आईडी {IN_UPI} है।",
        "रिफंड खाता संख्या {IN_BANK_ACCOUNT} में भेजें, आईएफएससी {IN_IFSC}।",
        "जीएसटीआईएन {IN_GSTIN} का बिल, संपर्क {EMAIL_ADDRESS}।",
        "{PERSON} का मोबाइल नंबर {IN_MOBILE} है।",
        "आधार {IN_AADHAAR} और पैन {IN_PAN} से केवाईसी विफल रहा।",
        "{PERSON} को {IN_UPI} पर भुगतान करें।",
    ],
    "hinglish": [
        "Please {PERSON} ka account update karo, Aadhaar {IN_AADHAAR}.",
        "{PERSON} ko {IN_MOBILE} par call karna hai.",
        "Mera PAN {IN_PAN} hai aur UPI id {IN_UPI} hai.",
        "Refund account number {IN_BANK_ACCOUNT} mein bhejo, IFSC {IN_IFSC}.",
        "GSTIN {IN_GSTIN} ka invoice, contact {EMAIL_ADDRESS}.",
        "{PERSON} ka mobile number {IN_MOBILE} hai.",
        "Aadhaar {IN_AADHAAR} aur PAN {IN_PAN} se KYC fail ho gaya.",
        "{PERSON} ko {IN_UPI} par payment bhejo.",
    ],
}

# Text with look-alikes and no personal data. Gold is empty.
NEGATIVES = {
    "en": [
        "Order 234567890123 shipped on 12/03/2026 for Rs 1,00,000.",
        "The branch code is 4821 and the ticket id is 99887766.",
        "Ref no 482193765100 is not an identity number.",
        "Our helpline is open from 9 to 6, call the toll free number on the card.",
        "Interest of 7.25 percent applies for 36 months.",
    ],
    "hi": [
        "ऑर्डर 234567890123 12/03/2026 को भेजा गया, राशि 1,00,000 रुपये।",
        "शाखा कोड 4821 और टिकट संख्या 99887766 है।",
        "संदर्भ संख्या 482193765100 कोई पहचान संख्या नहीं है।",
        "हेल्पलाइन सुबह 9 से शाम 6 बजे तक खुली रहती है।",
        "36 महीनों के लिए 7.25 प्रतिशत ब्याज लगेगा।",
    ],
    "hinglish": [
        "Order 234567890123 12/03/2026 ko ship hua, amount Rs 1,00,000.",
        "Branch code 4821 aur ticket id 99887766 hai.",
        "Ref no 482193765100 koi identity number nahi hai.",
        "Helpline subah 9 se shaam 6 baje tak khuli rehti hai.",
        "36 mahine ke liye 7.25 percent byaj lagega.",
    ],
}


@dataclass
class Example:
    id: str
    lang: str
    text: str
    gold: list[tuple[str, int, int]] = field(default_factory=list)


def _digits(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def value_for(kind: str, lang: str, rng: random.Random) -> str:
    if kind == "PERSON":
        return rng.choice(NAMES[lang])
    if kind == "IN_AADHAAR":
        body = str(rng.randint(2, 9)) + _digits(rng, 10)
        full = body + verhoeff_check_digit(body)
        style = rng.choice(["plain", "spaced", "hyphen"])
        if style == "spaced":
            return f"{full[:4]} {full[4:8]} {full[8:]}"
        if style == "hyphen":
            return f"{full[:4]}-{full[4:8]}-{full[8:]}"
        return full
    if kind == "IN_PAN":
        return (
            "".join(rng.choice(ALPHA) for _ in range(3))
            + rng.choice("PCHFATBLJG")
            + rng.choice(ALPHA)
            + _digits(rng, 4)
            + rng.choice(ALPHA)
        )
    if kind == "IN_MOBILE":
        core = str(rng.randint(6, 9)) + _digits(rng, 9)
        return rng.choice([core, "+91 " + core, f"{core[:5]} {core[5:]}"])
    if kind == "IN_UPI":
        name = rng.choice(["rahul", "priya", "amit", "neha", "karan"]) + _digits(rng, 2)
        return f"{name}@{rng.choice(['okhdfc', 'oksbi', 'ybl', 'paytm'])}"
    if kind == "IN_IFSC":
        return (
            rng.choice(["HDFC", "SBIN", "ICIC", "UTIB"])
            + "0"
            + "".join(rng.choice(ALPHA + "0123456789") for _ in range(6))
        )
    if kind == "IN_GSTIN":
        pan = (
            "".join(rng.choice(ALPHA) for _ in range(3))
            + "P"
            + rng.choice(ALPHA)
            + _digits(rng, 4)
            + rng.choice(ALPHA)
        )
        first14 = f"{rng.randint(1, 36):02d}{pan}{rng.randint(1, 9)}Z"
        return first14 + gstin_check_char(first14)
    if kind == "IN_BANK_ACCOUNT":
        return _digits(rng, rng.randint(10, 16))
    if kind == "EMAIL_ADDRESS":
        return f"{rng.choice(['info', 'support', 'rahul.k', 'meera'])}@{rng.choice(['example.com', 'mail.in', 'corp.co.in'])}"
    raise ValueError(kind)


def build(seed: int = 11, per_template: int = 2) -> list[Example]:
    rng = random.Random(seed)
    out: list[Example] = []
    for lang, templates in TEMPLATES.items():
        for ti, template in enumerate(templates):
            for k in range(per_template):
                text, gold, pos = "", [], 0
                for part in re.split(r"(\{[A-Z_]+\})", template):
                    if part.startswith("{"):
                        kind = part[1:-1]
                        value = value_for(kind, lang, rng)
                        gold.append((kind, len(text), len(text) + len(value)))
                        text += value
                    else:
                        text += part
                out.append(Example(f"{lang}-{ti}-{k}", lang, text, gold))
        for i, text in enumerate(NEGATIVES[lang]):
            out.append(Example(f"{lang}-neg-{i}", lang, text, []))
    return out


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def prf(self) -> tuple[float, float, float]:
        p = self.tp / (self.tp + self.fp) if self.tp + self.fp else 1.0
        r = self.tp / (self.tp + self.fn) if self.tp + self.fn else 1.0
        f = 2 * p * r / (p + r) if p + r else 0.0
        return p, r, f


def score(adapter_name: str, examples: list[Example]) -> dict[str, Any]:
    adapter = REGISTRY.create("pii", adapter_name)
    per: dict[tuple[str, str], Counts] = defaultdict(Counts)
    times: list[float] = []
    for ex in examples:
        start = time.perf_counter()
        res = adapter.analyze(ex.text, lang=ex.lang)
        times.append((time.perf_counter() - start) * 1000)
        preds = [(e.type, e.start, e.end) for e in res.entities if e.type in TYPES]
        matched: set[int] = set()
        for kind, s, e in preds:
            hit = next(
                (
                    i
                    for i, (gk, gs, ge) in enumerate(ex.gold)
                    if gk == kind and i not in matched and s < ge and gs < e
                ),
                None,
            )
            if hit is None:
                per[(ex.lang, kind)].fp += 1
            else:
                matched.add(hit)
                per[(ex.lang, kind)].tp += 1
        for i, (gk, _, _) in enumerate(ex.gold):
            if i not in matched:
                per[(ex.lang, gk)].fn += 1
    rows: dict[str, Any] = {}
    for (lang, kind), c in sorted(per.items()):
        p, r, f = c.prf()
        rows[f"{lang}/{kind}"] = {
            "tp": c.tp,
            "fp": c.fp,
            "fn": c.fn,
            "p": p,
            "r": r,
            "f1": f,
        }
    overall: dict[str, Any] = {}
    for lang in ("en", "hi", "hinglish", "all"):
        c = Counts()
        for (lg, _), v in per.items():
            if lang in ("all", lg):
                c.tp, c.fp, c.fn = c.tp + v.tp, c.fp + v.fp, c.fn + v.fn
        p, r, f = c.prf()
        overall[lang] = {"p": p, "r": r, "f1": f, "fp": c.fp, "fn": c.fn}
    times.sort()
    return {
        "rows": rows,
        "overall": overall,
        "median_ms": times[len(times) // 2],
    }


def render(results: dict[str, dict[str, Any]], n: int) -> str:
    lines = [
        "# PII adapter comparison on the synthetic set",
        "",
        f"{n} generated sentences in English, Hindi and Hinglish, with look-alike negatives. "
        "A prediction counts when it overlaps a gold span of the same type. "
        "Small set, so read differences of a few points as noise.",
        "",
        "## Overall",
        "",
        "| Adapter | Language | Precision | Recall | F1 | False positives | Missed |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, res in results.items():
        for lang, o in res["overall"].items():
            lines.append(
                f"| {name} | {lang} | {o['p']:.2f} | {o['r']:.2f} | {o['f1']:.2f} | {o['fp']} | {o['fn']} |"
            )
    lines += [
        "",
        "## Recall by type",
        "",
        "| Type | " + " | ".join(results) + " |",
        "| --- |" + " --- |" * len(results),
    ]
    for kind in TYPES:
        cells = []
        for res in results.values():
            tp = sum(v["tp"] for k, v in res["rows"].items() if k.endswith("/" + kind))
            fn = sum(v["fn"] for k, v in res["rows"].items() if k.endswith("/" + kind))
            cells.append(f"{tp / (tp + fn):.2f}" if tp + fn else "-")
        lines.append(f"| {kind} | " + " | ".join(cells) + " |")
    lines += ["", "## Median time per sentence", ""]
    lines += [f"- {n}: {r['median_ms']:.0f} ms" for n, r in results.items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", action="append", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    examples = build()
    results = {a: score(a, examples) for a in args.adapter}
    out_dir = ROOT / "evals" / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "pii-eval.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False)
    )
    (out_dir / "pii-eval.md").write_text(render(results, len(examples)))
    print(render(results, len(examples)))


if __name__ == "__main__":
    main()
