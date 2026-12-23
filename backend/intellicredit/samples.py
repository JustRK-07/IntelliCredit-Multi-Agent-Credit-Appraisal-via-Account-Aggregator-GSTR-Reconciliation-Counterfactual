"""Three fictional applications, built from fixed seeds. `python -m intellicredit.samples` rewrites them."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from .schema import Application

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
PERIODS = [f"{2024 + (m > 9)}-{(m + 2) % 12 + 1:02d}" for m in range(1, 13)]   # Apr 2024 to Mar 2025


def _year(label, revenue, margin, interest, repaid, debt, net_worth, ca, cl):
    ebitda = round(revenue * margin, 1)
    return {"year": label, "revenue": revenue, "ebitda": ebitda, "interest": interest, "tax": round(max(0, ebitda - interest) * 0.2, 1),
            "principal_repaid": repaid, "total_debt": debt, "net_worth": net_worth, "current_assets": ca, "current_liabilities": cl}


def _books(rng, yearly_sales, buyers, itc_inflation=0.0):
    gstr1, gst = [], []
    for period in PERIODS:
        month = yearly_sales / 12 * rng.uniform(0.9, 1.1)
        for buyer, share in buyers.items():
            gstr1.append({"period": period, "buyer": buyer, "taxable_value": round(month * share, 2)})
        itc = month * 0.7 * 0.12
        gst.append({"period": period, "itc_2a": round(itc, 2), "itc_3b": round(itc * (1 + itc_inflation + rng.uniform(-0.02, 0.02)), 2),
                    "outward_3b": round(month * rng.uniform(0.99, 1.0), 2)})
    return gstr1, gst


def _bank(rng, yearly_sales, buyers, circular_party=None, bounces=0):
    raw = []
    day = date(2024, 4, 1)
    for w in range(52):
        monday = day + timedelta(weeks=w)
        week = yearly_sales / 52
        for buyer, share in buyers.items():
            raw.append((monday + timedelta(rng.randrange(5)), f"NEFT {buyer}", week * share * rng.uniform(0.8, 1.2), buyer))
        raw.append((monday + timedelta(2), "RTGS suppliers", -week * 0.75 * rng.uniform(0.9, 1.1), "Suppliers"))
        if w % 4 == 3:
            raw.append((monday + timedelta(4), "Salaries", -week * 0.4, ""))
        if circular_party and w % 2 == 0:
            amount = week * rng.uniform(0.6, 0.9)
            raw.append((monday + timedelta(1), f"RTGS {circular_party}", amount, circular_party))
            raw.append((monday + timedelta(4), f"RTGS {circular_party}", -amount * rng.uniform(0.99, 1.0), circular_party))
    for i in range(bounces):
        raw.append((day + timedelta(60 * (i + 1)), "NACH return insufficient funds", -0.01, ""))
    raw.sort(key=lambda e: e[0])
    balance, out = yearly_sales * 0.06, []
    for when, narration, amount, party in raw:
        amount = round(amount, 2)
        balance = round(balance + amount, 2)
        out.append({"day": when.isoformat(), "narration": narration, "amount": amount, "balance": balance, "counterparty": party})
    return out


def build() -> dict[str, dict]:
    rng = random.Random(7)
    a = {"Metro Garments": .22, "Vastra Retail": .2, "Export House One": .2, "Suvarna Stores": .2, "Loom & Co": .18}
    b = {"Orbit Trading": .55, "Delta Impex": .25, "Harbour Goods": .2}
    c = {"FreshMart Chain": .46, "Annapurna Foods": .3, "Krishi Mandi": .24}
    books = {"strong": _books(rng, 9000, a), "fraud": _books(rng, 5200, b, itc_inflation=0.38), "borderline": _books(rng, 3100, c)}
    banks = {"strong": _bank(rng, 9000, a), "fraud": _bank(rng, 5200, b, "Orbit Trading Associates", 5), "borderline": _bank(rng, 3100, c, bounces=1)}
    details = {
        "strong": {
            "company": "Kaveri Weaves Pvt Ltd (fictional)", "industry": "Textiles", "industry_outlook": "positive",
            "loan": {"amount": 1900, "annual_rate": 0.105, "tenor_months": 60, "purpose": "looms and working capital", "collateral_value": 2000},
            "accounts": [_year("FY23", 7000, .14, 110, 120, 1100, 3000, 2600, 1500), _year("FY24", 8000, .145, 105, 120, 1000, 3600, 2900, 1650),
                         _year("FY25", 9000, .15, 95, 120, 900, 4300, 3400, 1900)],
            "promoters": [{"name": "Promoter A", "bureau_score": 801, "open_litigation": 0}, {"name": "Promoter B", "bureau_score": 742, "open_litigation": 1}],
            "site_visit_notes": ["Unit running at full capacity. Machinery is well maintained."]},
        "fraud": {
            "company": "Northgate Exim (fictional)", "industry": "Import and export trading", "industry_outlook": "negative",
            "loan": {"amount": 2250, "annual_rate": 0.125, "tenor_months": 60, "purpose": "term loan", "collateral_value": 700},
            "accounts": [_year("FY23", 3600, .08, 140, 100, 1400, 800, 1500, 1500), _year("FY24", 4300, .08, 160, 110, 1700, 850, 1800, 1850),
                         _year("FY25", 5200, .075, 190, 120, 2100, 880, 2200, 2300)],
            "promoters": [{"name": "Promoter C", "bureau_score": 642, "open_litigation": 3}],
            "site_visit_notes": ["Warehouse mostly idle during the visit.", "Accountant was evasive about the main customer."]},
        "borderline": {
            "company": "Hosahalli Agro Foods (fictional)", "industry": "Food processing", "industry_outlook": "stable",
            "loan": {"amount": 900, "annual_rate": 0.115, "tenor_months": 60, "purpose": "new processing line", "collateral_value": 850},
            "accounts": [_year("FY23", 2500, .16, 60, 60, 600, 1100, 900, 700), _year("FY24", 2800, .165, 60, 60, 580, 1250, 1000, 760),
                         _year("FY25", 3100, .17, 58, 60, 560, 1420, 1120, 840)],
            "promoters": [{"name": "Promoter D", "bureau_score": 733, "open_litigation": 1}],
            "site_visit_notes": ["Plant is modern and clean.", "One wage dispute reported, being settled."]},
    }
    return {name: Application(**d, gstr1=books[name][0], gst=books[name][1], bank=banks[name]).model_dump(mode="json")
            for name, d in details.items()}


def load(name: str) -> Application:
    return Application.model_validate_json((SAMPLES_DIR / f"{name}.json").read_text())


if __name__ == "__main__":
    for key, data in build().items():
        (SAMPLES_DIR / f"{key}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
