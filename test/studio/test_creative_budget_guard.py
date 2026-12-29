"""S-064: the budget guard stops a paid writer before the call that would pass the limit.

Every call is fake: the transport is replaced, nothing leaves the machine and nothing is billed.
"""

import pytest

from app.creative.contracts import CreativeRequest
from app.creative.planner import llm


@pytest.fixture
def paid(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(llm, "identify", lambda settings: ("fake-paid", "fake-model", "https://paid.example"))
    monkeypatch.setattr(llm, "is_free", lambda provider, model, base_url: False)

    def transport(message, settings, timeout):
        sent.append(message)
        return "x" * 4000  # a long answer: the ledger then carries its real price

    monkeypatch.setattr(llm, "transport", transport)
    return sent


def _request(budget: float) -> CreativeRequest:
    return CreativeRequest(topic="biển", count=1, duration=30, budget_usd=budget,
                           allow_paid_api=True, prices={"fake-paid/fake-model": (1.0, 1.0)})


MESSAGE = "Viết kịch bản " * 40


def test_guard_refuses_a_call_whose_worst_case_passes_the_limit(paid):
    request = _request(budget=0.001)
    ledger: list[llm.Cost] = []

    with pytest.raises(llm.BudgetError) as error:
        llm.submit("writer", MESSAGE, {}, request=request, ledger=ledger)

    assert "budget_usd" in str(error.value)
    assert paid == []  # refused before anything left the machine
    assert ledger == []


def test_guard_lets_one_call_through_then_stops_the_next(paid):
    worst = (llm.tokens(MESSAGE) * 1.0 + llm.ANSWER_TOKENS * 1.0) / 1e6
    request = _request(budget=100)
    ledger: list[llm.Cost] = []

    llm.submit("writer", MESSAGE, {}, request=request, ledger=ledger)  # the first call fits
    spent = sum(c.usd for c in ledger)
    # The limit now leaves less than one more worst-case call.
    request = request.model_copy(update={"budget_usd": spent + worst / 2})
    with pytest.raises(llm.BudgetError):
        llm.submit("writer", MESSAGE, {}, request=request, ledger=ledger)

    assert len(paid) == 1
    assert len(ledger) == 1


def test_within_the_limit_every_call_goes_through(paid):
    request = _request(budget=100)
    ledger: list[llm.Cost] = []
    for _ in range(3):
        llm.submit("writer", "ngắn", {}, request=request, ledger=ledger)
    assert len(paid) == 3
    assert sum(c.usd for c in ledger) < 100
