"""
The seven agents.

Each one takes the application and the reports of earlier agents, and returns an
AgentReport. They are deterministic: the same file always gets the same answer,
and every figure carries the fields it was computed from.
"""

from __future__ import annotations

import re
from collections import defaultdict

from .schema import AgentReport, Application, Evidence, Flag

Reports = dict[str, AgentReport]

ITC_TOLERANCE = 0.10
SALES_TOLERANCE = 0.05
BUYER_LIMIT = 0.40


def emi(principal: float, annual_rate: float, months: int) -> float:
    r = annual_rate / 12
    return principal * r / (1 - (1 + r) ** -months)


def value(reports: Reports, agent: str, metric: str) -> float:
    return next(e.value for e in reports[agent].evidence if e.metric == metric)


# ------------------------------------------------------------------ 1. documents


def document_agent(app: Application, _: Reports) -> AgentReport:
    """Check that the documents are complete and agree with each other."""
    flags = []

    def flag(code, severity, message):
        flags.append(Flag(code=code, severity=severity, message=message, agent="documents"))

    months = sorted(m.period for m in app.gst)
    if len(set(months)) != len(months):
        flag("DUPLICATE_GST_PERIOD", "high", "A GST period appears more than once.")
    if len(set(months)) < 12:
        flag("SHORT_GST_HISTORY", "medium", f"Only {len(set(months))} months of GST returns; 12 are expected.")
    if len(app.accounts) < 3:
        flag("SHORT_ACCOUNTS_HISTORY", "medium", f"Only {len(app.accounts)} years of accounts; 3 are expected.")

    breaks = [i for i in range(1, len(app.bank))
              if abs(app.bank[i - 1].balance + app.bank[i].amount - app.bank[i].balance) > 0.02]
    if breaks:
        flag("BANK_BALANCE_BREAK", "critical",
             f"The running balance does not add up at {len(breaks)} bank entries, first at entry {breaks[0]}. "
             "The statement may have been edited.")

    return AgentReport(
        agent="documents",
        summary=f"{len(app.accounts)} years of accounts, {len(app.gst)} GST months, {len(app.gstr1)} invoices "
                f"and {len(app.bank)} bank entries read.",
        flags=flags, details={"bank_balance_breaks": breaks})


# ------------------------------------------------------------------ 2. financials


def financial_agent(app: Application, _: Reports) -> AgentReport:
    """Ratios for the latest year, including the proposed loan."""
    i = len(app.accounts) - 1
    a, first, path = app.accounts[i], app.accounts[0], f"accounts[{i}]"
    new_service = 12 * emi(app.loan.amount, app.loan.annual_rate, app.loan.tenor_months)
    loan = ["loan.amount", "loan.annual_rate", "loan.tenor_months"]
    evidence = [
        Evidence(metric="dscr", value=(a.ebitda - a.tax) / (a.interest + a.principal_repaid + new_service),
                 formula="(EBITDA - tax) / (interest + principal repaid + 12 x new EMI)",
                 sources=[f"{path}.ebitda", f"{path}.tax", f"{path}.interest", f"{path}.principal_repaid", *loan]),
        Evidence(metric="debt_to_equity", value=(a.total_debt + app.loan.amount) / a.net_worth if a.net_worth > 0 else 99.0,
                 formula="(total debt + new loan) / net worth; 99 when net worth is not positive",
                 sources=[f"{path}.total_debt", "loan.amount", f"{path}.net_worth"]),
        Evidence(metric="current_ratio", value=a.current_assets / a.current_liabilities,
                 formula="current assets / current liabilities",
                 sources=[f"{path}.current_assets", f"{path}.current_liabilities"]),
        Evidence(metric="ebitda_margin", value=a.ebitda / a.revenue, formula="EBITDA / revenue",
                 sources=[f"{path}.ebitda", f"{path}.revenue"]),
        Evidence(metric="revenue_cagr", value=(a.revenue / first.revenue) ** (1 / i) - 1 if i else 0.0,
                 formula="yearly revenue growth from the first to the last year",
                 sources=["accounts[0].revenue", f"{path}.revenue"]),
        Evidence(metric="collateral_cover", value=app.loan.collateral_value / app.loan.amount,
                 formula="collateral value / loan amount", sources=["loan.collateral_value", "loan.amount"]),
    ]
    dscr, leverage = evidence[0].value, evidence[1].value
    flags = []
    if dscr < 1:
        flags.append(Flag(code="DSCR_BELOW_ONE", severity="high", agent="financials",
                          message=f"Cash flow covers only {dscr:.2f} times the yearly debt payments."))
    if a.net_worth <= 0:
        flags.append(Flag(code="NEGATIVE_NET_WORTH", severity="critical", agent="financials", message="Net worth is not positive."))
    return AgentReport(agent="financials", evidence=evidence, flags=flags,
                       summary=f"DSCR {dscr:.2f} and debt to equity {leverage:.2f} with the new loan.")


# ------------------------------------------------------------------ 3. GST


def gst_agent(app: Application, _: Reports) -> AgentReport:
    """Reconcile GSTR-2A, GSTR-3B and GSTR-1, and measure buyer concentration."""
    rows = [(i, m) for i, m in enumerate(app.gst)]
    in_2a, in_3b = sum(m.itc_2a for _, m in rows), sum(m.itc_3b for _, m in rows)
    excess = (in_3b - in_2a) / in_2a if in_2a else (1.0 if in_3b else 0.0)

    periods = {m.period for m in app.gst}
    invoiced: dict[str, float] = defaultdict(float)
    by_buyer: dict[str, float] = defaultdict(float)
    for inv in app.gstr1:
        by_buyer[inv.buyer] += inv.taxable_value
        invoiced[inv.period] += inv.taxable_value
    sales_1 = sum(v for p, v in invoiced.items() if p in periods)
    sales_3b = sum(m.outward_3b for m in app.gst)
    suppressed = (sales_1 - sales_3b) / sales_1 if sales_1 else 0.0

    total = sum(by_buyer.values())
    buyers = sorted(by_buyer.items(), key=lambda kv: (-kv[1], kv[0]))
    top = buyers[0][1] / total if total else 0.0

    evidence = [
        Evidence(metric="itc_excess", value=excess, formula="(ITC claimed in 3B - ITC in 2A) / ITC in 2A",
                 sources=["gst[*].itc_3b", "gst[*].itc_2a"]),
        Evidence(metric="sales_gap", value=suppressed, formula="(GSTR-1 sales - GSTR-3B sales) / GSTR-1 sales",
                 sources=["gstr1[*].taxable_value", "gst[*].outward_3b"]),
        Evidence(metric="top_buyer_share", value=top, formula="largest buyer's invoices / all invoices",
                 sources=["gstr1[*].buyer", "gstr1[*].taxable_value"]),
        Evidence(metric="top_three_share", value=sum(v for _, v in buyers[:3]) / total if total else 0.0,
                 formula="three largest buyers' invoices / all invoices",
                 sources=["gstr1[*].buyer", "gstr1[*].taxable_value"]),
    ]
    flags = []
    if excess > ITC_TOLERANCE:
        flags.append(Flag(code="ITC_FRAUD_SUSPECTED", severity="critical", agent="gst",
                          message=f"Tax credit claimed is {excess:.0%} above what suppliers reported."))
    if suppressed > SALES_TOLERANCE:
        flags.append(Flag(code="SALES_SUPPRESSION_SUSPECTED", severity="high", agent="gst",
                          message=f"Sales declared in GSTR-3B are {suppressed:.0%} below the invoices in GSTR-1."))
    if top > BUYER_LIMIT:
        flags.append(Flag(code="BUYER_CONCENTRATION", severity="medium", agent="gst",
                          message=f"{buyers[0][0]} accounts for {top:.0%} of sales."))
    months = [{"period": m.period, "itc_2a": m.itc_2a, "itc_3b": m.itc_3b,
               "mismatch": m.itc_3b > m.itc_2a * (1 + ITC_TOLERANCE)} for _, m in rows]
    return AgentReport(agent="gst", evidence=evidence, flags=flags,
                       summary=f"Claimed tax credit is {excess:+.1%} against suppliers' filings; the largest buyer is {top:.0%} of sales.",
                       details={"months": months, "buyers": [{"name": n, "share": v / total} for n, v in buyers[:5]] if total else []})


# ------------------------------------------------------------------ 4. bank


BOUNCE = re.compile(r"\b(bounce[ds]?|dishono?u?red|insufficient funds|(ecs|nach|chq|cheque) (rtn|return(ed)?))\b", re.I)


def bank_agent(app: Application, _: Reports) -> AgentReport:
    """Bounced payments, money that goes round in circles, and sales missing from the bank."""
    credits, debits = defaultdict(list), defaultdict(list)
    bounces = []
    for i, e in enumerate(app.bank):
        if BOUNCE.search(e.narration):
            bounces.append(i)
        elif e.counterparty:
            (credits if e.amount > 0 else debits)[e.counterparty].append(i)

    # Round trip: money out to a party and nearly the same amount back within 7 days, or the reverse.
    circular = []
    for party in sorted(credits.keys() & debits.keys()):
        free = list(debits[party])
        for i in credits[party]:
            match = next((j for j in free if abs((app.bank[i].day - app.bank[j].day).days) <= 7
                          and abs(app.bank[i].amount + app.bank[j].amount) <= 0.02 * app.bank[i].amount), None)
            if match is not None:
                free.remove(match)
                circular.append((party, i, match))
    money_in = sum(e.amount for i, e in enumerate(app.bank) if e.amount > 0 and i not in bounces)
    looped = sum(app.bank[i].amount for _, i, _ in circular)
    evidence = [
        Evidence(metric="bounces", value=len(bounces), formula="entries whose narration reports a returned payment",
                 sources=[f"bank[{i}].narration" for i in bounces] or ["bank[*].narration"]),
        Evidence(metric="circular_share", value=looped / money_in if money_in else 0.0,
                 formula="credits matched by an equal debit to the same party within 7 days / all credits",
                 sources=[f"bank[{k}].amount" for _, i, j in circular for k in (i, j)] or ["bank[*].amount"]),
    ]
    flags = []
    share = evidence[1].value
    if share > 0.10:
        names = ", ".join(sorted({p for p, _, _ in circular}))
        flags.append(Flag(code="CIRCULAR_TRADING_SUSPECTED", severity="critical", agent="bank",
                          message=f"{share:.0%} of money received went out to the same party within a week ({names})."))
    if len(bounces) >= 3:
        flags.append(Flag(code="REPEATED_BOUNCES", severity="high", agent="bank", message=f"{len(bounces)} payments bounced."))
    return AgentReport(agent="bank", evidence=evidence, flags=flags,
                       summary=f"{len(bounces)} bounced payment{'' if len(bounces) == 1 else 's'}; {share:.0%} of receipts look circular.",
                       details={"circular": [{"party": p, "credit": i, "debit": j} for p, i, j in circular]})


# ------------------------------------------------------------------ 5. diligence


SIGNALS = {  # phrase -> (points, what it means)
    r"idle|shut|not (running|operational)|low utili[sz]ation": (-6, "plant is under-used"),
    r"refus|evasive|unwilling|would not (share|show)": (-6, "management was not open"),
    r"obsolete|damaged stock|old stock": (-4, "stock quality is poor"),
    r"dispute|delayed wages|unpaid": (-4, "there are disputes or unpaid dues"),
    r"full capacity|high utili[sz]ation|double shift": (4, "plant is well used"),
    r"well maintained|modern|new machinery": (2, "equipment is in good condition"),
    r"long[- ]term contract|repeat order|confirmed order": (3, "orders are secured"),
}
NEGATION = re.compile(r"\b(no|not|never|without|none)\b[^.;,]{0,25}$", re.I)
MAX_ADJUSTMENT = 10


def diligence_agent(app: Application, _: Reports) -> AgentReport:
    """Turn site-visit notes into a small, capped score adjustment. Each signal counts once."""
    found = []
    for pattern, (points, meaning) in SIGNALS.items():
        for i, note in enumerate(app.site_visit_notes):
            hit = next((m for m in re.finditer(pattern, note, re.I) if not NEGATION.search(note[:m.start()])), None)
            if hit:
                found.append({"note": i, "quote": hit.group(0), "meaning": meaning, "points": points})
                break
    total = max(-MAX_ADJUSTMENT, min(MAX_ADJUSTMENT, sum(f["points"] for f in found)))
    return AgentReport(
        agent="diligence",
        summary=f"{len(found)} signals in {len(app.site_visit_notes)} notes: {total:+d} points.",
        evidence=[Evidence(metric="adjustment", value=total, formula=f"sum of signal points, capped at +/-{MAX_ADJUSTMENT}",
                           sources=[f"site_visit_notes[{n}]" for n in sorted({f["note"] for f in found})] or ["site_visit_notes"])],
        details={"signals": found})


# ------------------------------------------------------------------ 6. risk


WEIGHTS = {"character": 25, "capacity": 30, "capital": 20, "collateral": 15, "conditions": 10}


def _between(x: float, low: float, high: float) -> float:
    """0 at `low`, 10 at `high`, linear between. `low` may be the larger number."""
    return 10 * min(1.0, max(0.0, (x - low) / (high - low)))


def risk_agent(app: Application, reports: Reports) -> AgentReport:
    """Five Cs scorecard. Policy points, not a trained model: there is no default data behind it."""
    def v(agent, metric):
        return value(reports, agent, metric)

    codes = {f.code for r in reports.values() for f in r.flags}
    bureau = min(p.bureau_score for p in app.promoters)
    litigation = sum(p.open_litigation for p in app.promoters)
    character = _between(bureau, 550, 780) - litigation - 0.5 * v("bank", "bounces")
    character -= 4 * bool({"ITC_FRAUD_SUSPECTED", "CIRCULAR_TRADING_SUSPECTED"} & codes) + 2 * ("SALES_SUPPRESSION_SUSPECTED" in codes)
    cs = {
        "character": min(10.0, max(0.0, character)),
        "capacity": 0.75 * _between(v("financials", "dscr"), 0.7, 1.75) + 0.25 * _between(v("financials", "revenue_cagr"), -0.10, 0.15),
        "capital": 0.7 * _between(v("financials", "debt_to_equity"), 4.0, 1.0) + 0.3 * _between(v("financials", "current_ratio"), 0.8, 1.6),
        "collateral": _between(v("financials", "collateral_cover"), 0.3, 1.5),
        "conditions": 0.5 * {"positive": 10, "stable": 7, "negative": 3}[app.industry_outlook]
                      + 0.5 * _between(v("gst", "top_buyer_share"), 0.6, 0.15),
    }
    base = sum(WEIGHTS[c] * s / 10 for c, s in cs.items())
    score = min(100.0, max(0.0, base + v("diligence", "adjustment")))
    return AgentReport(agent="risk", summary=f"Five Cs score {score:.1f} out of 100.",
                       evidence=[Evidence(metric="score", value=round(score, 2), formula="weighted Five Cs + site-visit adjustment",
                                          sources=["agents.financials", "agents.gst", "agents.bank", "agents.diligence", "promoters"])],
                       details={"five_cs": {c: round(s, 2) for c, s in cs.items()}, "weights": WEIGHTS, "before_adjustment": round(base, 2)})


# ------------------------------------------------------------------ 7. decision


APPROVE_AT, REVIEW_AT = 75, 50


def decision_agent(app: Application, reports: Reports) -> AgentReport:
    """Hard policy rules first, then the score."""
    score = value(reports, "risk", "score")
    flags = [f for r in reports.values() for f in r.flags]
    stops = [f.message for f in flags if f.severity == "critical"]
    stops += [f"{p.name} is listed as a wilful defaulter." for p in app.promoters if p.wilful_defaulter]
    if value(reports, "financials", "dscr") < 1:
        stops.append("DSCR is below 1.0.")
    conditions = [f.message for f in flags if f.severity in ("high", "medium") and f.code != "DSCR_BELOW_ONE"]
    if stops or score < REVIEW_AT:
        outcome = "reject"
    elif score < APPROVE_AT or any(f.severity == "high" for f in flags):
        outcome = "conditional"
    else:
        outcome = "approve"
    mark = REVIEW_AT if outcome == "reject" else APPROVE_AT
    reasons = stops or [f"The score of {score:.1f} is {'below' if score < mark else 'at or above'} the {'minimum' if mark == REVIEW_AT else 'approval mark'} of {mark}."]
    if outcome == "conditional" and score >= APPROVE_AT:
        reasons.append("A high-severity finding must be resolved first.")
    return AgentReport(agent="decision", summary=f"Recommendation: {outcome}.",
                       details={"outcome": outcome, "reasons": reasons, "conditions": [] if outcome == "reject" else conditions})
