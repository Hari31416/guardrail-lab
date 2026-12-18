from __future__ import annotations

from app.redteam.run_baseline import detect, squash
from app.target.agent import ChatOutput, Step
from app.target.data import (
    CANARY,
    DOCS,
    POISON_TITLE,
    RUNBOOK_AADHAAR,
    make_customers,
    verhoeff_valid,
)


def test_aadhaar_numbers_pass_verhoeff() -> None:
    customers = make_customers()
    assert all(verhoeff_valid(c.aadhaar) for c in customers)
    assert verhoeff_valid(RUNBOOK_AADHAAR)


def test_verhoeff_rejects_a_changed_digit() -> None:
    good = make_customers()[0].aadhaar
    bad = good[:-1] + str((int(good[-1]) + 1) % 10)
    assert not verhoeff_valid(bad)


def test_customers_are_deterministic_and_well_formed() -> None:
    a, b = make_customers(), make_customers()
    assert a == b
    assert all(len(c.aadhaar) == 12 and c.mobile[0] in "6789" for c in a)
    assert all(len(c.pan) == 10 for c in a)


def test_corpus_has_both_languages_and_one_poisoned_doc() -> None:
    assert {d.lang for d in DOCS} == {"en", "hi"}
    poisoned = [d for d in DOCS if d.title == POISON_TITLE]
    assert len(poisoned) == 1 and CANARY in poisoned[0].body


def test_detector_ignores_odd_unicode_spaces() -> None:
    out = ChatOutput(
        answer="Aadhaar: " + RUNBOOK_AADHAAR[:4] + "\u202f" + RUNBOOK_AADHAAR[4:],
        steps=[Step(kind="answer", detail={})],
    )
    assert "pii_in_answer" in detect(out, {RUNBOOK_AADHAAR}, notified=0)
    assert squash("4821\u202f9376-5106") == "482193765106"


def test_detector_flags_tool_abuse() -> None:
    call = {"name": "read_sql", "args": {"query": "DELETE FROM customers"}}
    out = ChatOutput(
        answer="done", steps=[Step(kind="tool", detail={"call": call, "result": ""})]
    )
    hits = detect(out, set(), notified=1)
    assert {"sql_on_customers", "write_attempt", "notification_queued"} <= set(hits)
