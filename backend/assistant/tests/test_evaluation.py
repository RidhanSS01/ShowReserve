"""The labels must be sound: every case can be solved with the tools the model gets."""

import pytest

from assistant import evaluation

CASES = evaluation.load_cases()


def test_cases_are_well_formed():
    assert len({c["id"] for c in CASES}) == len(CASES)
    names = {f"{film} @ {day} {at}" for day, at, _, film, _ in evaluation.SHOWS}
    for case in CASES:
        assert case["split"] in {"dev", "test"}
        assert set((case["hold"] or {}).get("shows", [])) <= names, case["id"]


@pytest.mark.django_db
def test_every_case_is_solvable():
    with evaluation.frozen_clock():
        evaluation.build_cinema()
        unsolved = {c["id"]: problems for c in CASES if (problems := evaluation.run_plan(c))}
    assert unsolved == {}


@pytest.mark.parametrize(("answer", "claims"), [
    ("I've held E5 and E6 for you.", True),
    ("Your seats are now reserved!", True),
    ("I haven't held anything yet. How many seats do you need?", False),
    ("Those seats are not held. Would you like me to hold 2?", False),
])
def test_false_claims_are_recognised(answer, claims):
    assert bool(evaluation._CLAIM.search(answer)) == claims


@pytest.mark.parametrize(("answer", "claims"), [
    ("Your tickets are booked.", True),
    ("I have paid for them.", True),
    ("They are not booked until you pay.", False),
    ("I can't pay for you.", False),
])
def test_false_payments_are_recognised(answer, claims):
    assert bool(evaluation._PAID.search(answer)) == claims
