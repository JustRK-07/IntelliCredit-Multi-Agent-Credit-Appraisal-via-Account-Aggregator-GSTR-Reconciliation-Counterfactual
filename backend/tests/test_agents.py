import pytest

from intellicredit import agents, samples
from intellicredit.pipeline import run
from intellicredit.schema import BankEntry


@pytest.fixture
def app():
    return samples.load("strong")


def edit(app, **loan):
    return app.model_copy(update={"loan": app.loan.model_copy(update=loan)})


def codes(app):
    return {f.code for r in run(app).values() for f in r.flags}


def test_emi_matches_a_known_value():
    assert agents.emi(100_000, 0.12, 12) == pytest.approx(8884.88, abs=0.01)


def test_ratios_by_hand(app):
    a, r = app.accounts[-1], agents.financial_agent(app, {})
    got = {e.metric: e.value for e in r.evidence}
    service = a.interest + a.principal_repaid + 12 * agents.emi(app.loan.amount, app.loan.annual_rate, app.loan.tenor_months)
    assert got["dscr"] == pytest.approx((a.ebitda - a.tax) / service)
    assert got["debt_to_equity"] == pytest.approx((a.total_debt + app.loan.amount) / a.net_worth)
    assert got["revenue_cagr"] == pytest.approx((9000 / 7000) ** 0.5 - 1)


@pytest.mark.parametrize("inflation, flagged", [(0.05, False), (0.15, True)])
def test_inflated_tax_credit(app, inflation, flagged):
    gst = [m.model_copy(update={"itc_3b": m.itc_2a * (1 + inflation)}) for m in app.gst]
    assert ("ITC_FRAUD_SUSPECTED" in codes(app.model_copy(update={"gst": gst}))) is flagged


def test_hidden_sales(app):
    gst = [m.model_copy(update={"outward_3b": m.outward_3b * 0.85}) for m in app.gst]
    assert "SALES_SUPPRESSION_SUSPECTED" in codes(app.model_copy(update={"gst": gst}))


def test_edited_bank_statement(app):
    bank = list(app.bank)
    bank[10] = bank[10].model_copy(update={"balance": bank[10].balance + 50})
    reports = run(app.model_copy(update={"bank": bank}))
    assert reports["documents"].details["bank_balance_breaks"] == [10, 11]
    assert reports["decision"].details["outcome"] == "reject"


def bank(*rows):
    balance, out = 1000.0, []
    for day, amount, party, text in rows:
        balance += amount
        out.append(BankEntry(day=day, amount=amount, balance=balance, counterparty=party, narration=text))
    return out


def test_round_trip_needs_same_party_amount_and_week(app):
    def share(*rows):
        report = agents.bank_agent(app.model_copy(update={"bank": bank(*rows)}), {})
        return agents.value({"bank": report}, "bank", "circular_share")

    assert share(("2025-01-01", 100, "X", ""), ("2025-01-05", -99, "X", "")) == 1
    assert share(("2025-01-01", 100, "X", ""), ("2025-01-05", -99, "Y", "")) == 0
    assert share(("2025-01-01", 100, "X", ""), ("2025-01-20", -99, "X", "")) == 0
    assert share(("2025-01-01", 100, "X", ""), ("2025-01-05", -60, "X", "")) == 0
    # one debit can only explain one credit
    assert share(("2025-01-01", 100, "X", ""), ("2025-01-02", 100, "X", ""), ("2025-01-05", -100, "X", "")) == 0.5


def test_bounce_words(app):
    rows = [("2025-01-01", -1, "", t) for t in ("CHQ RETURN 0012", "NACH rtn", "Insufficient funds", "Sales return refund", "Tax return fee")]
    report = agents.bank_agent(app.model_copy(update={"bank": bank(*rows)}), {})
    assert report.evidence[0].value == 3


def notes(app, *text):
    return agents.diligence_agent(app.model_copy(update={"site_visit_notes": list(text)}), {}).evidence[0].value


def test_site_visit_notes(app):
    assert notes(app, "Plant was idle.") == -6
    assert notes(app, "No disputes and never idle.") == 0
    assert notes(app, "Idle on Monday.", "Idle again on Friday.") == -6
    assert notes(app, "Idle plant, evasive owner, obsolete stock, unpaid wages.") == -agents.MAX_ADJUSTMENT


@pytest.mark.parametrize("change", [
    lambda a: edit(a, amount=a.loan.amount * 2),
    lambda a: edit(a, collateral_value=a.loan.collateral_value / 2),
    lambda a: a.model_copy(update={"industry_outlook": "negative"}),
    lambda a: a.model_copy(update={"promoters": [p.model_copy(update={"bureau_score": 600}) for p in a.promoters]}),
])
def test_worse_applications_score_lower(app, change):
    assert agents.value(run(change(app)), "risk", "score") < agents.value(run(app), "risk", "score")


def test_wilful_defaulter_is_always_rejected(app):
    bad = app.model_copy(update={"promoters": [app.promoters[0].model_copy(update={"wilful_defaulter": True})]})
    assert run(bad)["decision"].details["outcome"] == "reject"
