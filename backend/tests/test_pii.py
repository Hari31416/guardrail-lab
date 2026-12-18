from __future__ import annotations

import pytest

from tests.contracts.helpers import hf_accessible

from app.core.checksums import gstin_valid, verhoeff_check_digit, verhoeff_valid
from app.core.contracts import Entity
from app.core.registry import REGISTRY
from app.layers.pii.common import has_indic_script, mask, merge, normalize, windows
from app.layers.pii.protect import PIIProtector
from app.layers.pii.vault import Vault


def ent(kind: str, s: int, e: int, score: float = 0.9) -> Entity:
    return Entity(type=kind, start=s, end=e, score=score, detector="t")


def test_normalize_keeps_length_and_offsets() -> None:
    text = "आधार ४८२१\u202f9376 5106"
    out = normalize(text)
    assert len(out) == len(text)
    assert "4821 9376 5106" in out


def test_windows_cover_long_text_with_overlap() -> None:
    text = "x" * 1000
    chunks = list(windows(text, 400, 50))
    assert chunks[0][0] == 0 and all(len(c) <= 400 for _, c in chunks)
    assert chunks[-1][0] + len(chunks[-1][1]) == 1000
    assert list(windows("short", 400, 50)) == [(0, "short")]


def test_merge_prefers_score_and_trims_names_over_identifiers() -> None:
    kept = merge([ent("IN_MOBILE", 5, 15, 0.5), ent("PERSON", 0, 15, 0.85)])
    assert {(e.type, e.start, e.end) for e in kept} == {
        ("IN_MOBILE", 5, 15),
        ("PERSON", 0, 5),
    }
    assert [
        e.type
        for e in merge([ent("IN_UPI", 0, 10, 0.9), ent("EMAIL_ADDRESS", 0, 10, 0.5)])
    ] == ["IN_UPI"]


def test_mask_replaces_spans() -> None:
    out = mask("call 9876543210 now", [ent("IN_MOBILE", 5, 15)])
    assert out.text == "call <IN_MOBILE> now" and out.replacements == 1


def test_vault_round_trip_and_stable_tokens() -> None:
    v = Vault()
    text = "from 9876543210 to 9123456780 and 9876543210"
    es = [ent("IN_MOBILE", 5, 15), ent("IN_MOBILE", 19, 29), ent("IN_MOBILE", 34, 44)]
    safe = v.protect(text, es)
    assert safe == "from <IN_MOBILE_1> to <IN_MOBILE_2> and <IN_MOBILE_1>"
    assert v.restore(safe) == text
    assert v.restore("<IN_MOBILE_9>") == "<IN_MOBILE_9>"  # not issued here
    assert "9876543210" not in repr(v)


def test_protector_masks_others_data_but_restores_the_users_own() -> None:
    protector = PIIProtector(REGISTRY.create("pii", "fake"))
    vault = Vault()
    safe_in, _ = protector.guard("my number is 9876543210", "input", vault)
    assert "9876543210" not in safe_in
    answer = "You gave <IN_MOBILE_1>. Another customer is 9123456780."
    final, _ = protector.finish(answer, vault)
    assert final == "You gave 9876543210. Another customer is <IN_MOBILE>."


def test_checksums() -> None:
    body = "27AAPFU0939F1Z"
    assert gstin_valid(body + "V") and not gstin_valid(body + "W")
    n = "48219376510"
    assert verhoeff_valid(n + verhoeff_check_digit(n))
    assert not verhoeff_valid(n + "0") or verhoeff_check_digit(n) == "0"
    assert has_indic_script("नमस्ते") and not has_indic_script("hello")


@pytest.fixture(scope="module")
def presidio() -> object:
    return REGISTRY.create("pii", "presidio")


def found(adapter: object, text: str) -> set[tuple[str, str]]:
    res = adapter.analyze(text)  # type: ignore[attr-defined]
    return {(e.type, text[e.start : e.end]) for e in res.entities}


def test_presidio_checks_the_verhoeff_digit(presidio: object) -> None:
    body = "48219376510"
    good = body + verhoeff_check_digit(body)
    bad = body + str((int(verhoeff_check_digit(body)) + 1) % 10)
    assert ("IN_AADHAAR", good) in found(presidio, f"Aadhaar {good}")
    assert not any(t == "IN_AADHAAR" for t, _ in found(presidio, f"Ref {bad}"))


def test_presidio_tells_upi_from_email(presidio: object) -> None:
    hits = found(presidio, "Pay rahul10@oksbi or mail rahul@example.com.")
    assert ("IN_UPI", "rahul10@oksbi") in hits
    assert ("EMAIL_ADDRESS", "rahul@example.com") in hits


def test_presidio_reads_devanagari_digits_and_odd_spaces(presidio: object) -> None:
    assert any(t == "IN_MOBILE" for t, _ in found(presidio, "मोबाइल ९८७६५४३२१०"))
    body = "48219376510"
    good = body + verhoeff_check_digit(body)
    spaced = f"{good[:4]}\u202f{good[4:8]}\u202f{good[8:]}"
    assert any(t == "IN_AADHAAR" for t, _ in found(presidio, f"Aadhaar {spaced}"))


def test_presidio_ignores_us_style_numbers(presidio: object) -> None:
    assert not found(presidio, "Call 415-555-0132 or SSN 078-05-1120")


def test_bank_account_needs_context(presidio: object) -> None:
    assert not any(
        t == "IN_BANK_ACCOUNT" for t, _ in found(presidio, "Order 123456789012")
    )
    assert any(
        t == "IN_BANK_ACCOUNT"
        for t, _ in found(presidio, "account number 123456789012")
    )


@pytest.mark.parametrize("profile", ["fast", "balanced", "strict"])
def test_profile_pii_settings_build_and_detect(profile: str) -> None:
    from app.core.config import load_profile

    spec = load_profile(profile).pii
    if "indicner" in str(spec.settings) or spec.adapter == "indicner":
        if not hf_accessible("ai4bharat/IndicNER"):
            pytest.skip("ai4bharat/IndicNER is not reachable")
    adapter = REGISTRY.create("pii", spec.adapter, **spec.settings)
    res = adapter.analyze("Call 9876543210 about the loan")
    assert any(e.type == "IN_MOBILE" for e in res.entities)
