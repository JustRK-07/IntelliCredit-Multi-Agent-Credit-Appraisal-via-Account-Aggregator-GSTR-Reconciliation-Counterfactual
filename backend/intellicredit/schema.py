"""Input and output types. Money is in lakh rupees."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Loan(Strict):
    amount: float = Field(gt=0)
    annual_rate: float = Field(gt=0, lt=1, description="0.11 means 11%")
    tenor_months: int = Field(gt=0, le=240)
    purpose: str
    collateral_value: float = Field(ge=0)


class YearAccounts(Strict):
    year: str
    revenue: float = Field(gt=0)
    ebitda: float
    interest: float = Field(ge=0)
    tax: float = Field(ge=0)
    principal_repaid: float = Field(ge=0, description="existing term debt repaid in the year")
    total_debt: float = Field(ge=0)
    net_worth: float
    current_assets: float = Field(ge=0)
    current_liabilities: float = Field(gt=0)


class Invoice(Strict):
    """One outward supply from GSTR-1."""

    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    buyer: str
    taxable_value: float = Field(ge=0)


class GstMonth(Strict):
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    itc_2a: float = Field(ge=0, description="input tax credit from suppliers' filings (GSTR-2A)")
    itc_3b: float = Field(ge=0, description="input tax credit the borrower claimed (GSTR-3B)")
    outward_3b: float = Field(ge=0, description="taxable sales the borrower declared (GSTR-3B)")


class BankEntry(Strict):
    day: date
    narration: str
    amount: float = Field(description="credit positive, debit negative")
    balance: float
    counterparty: str = ""


class Promoter(Strict):
    name: str
    bureau_score: int = Field(ge=300, le=900)
    open_litigation: int = Field(ge=0)
    wilful_defaulter: bool = False


class Application(Strict):
    company: str
    industry: str
    industry_outlook: Literal["positive", "stable", "negative"] = "stable"
    loan: Loan
    accounts: list[YearAccounts] = Field(min_length=1, description="oldest first")
    gstr1: list[Invoice] = Field(min_length=1)
    gst: list[GstMonth] = Field(min_length=1)
    bank: list[BankEntry] = Field(min_length=1)
    promoters: list[Promoter] = Field(min_length=1)
    site_visit_notes: list[str] = []


class Evidence(BaseModel):
    """Where a computed figure came from: `sources` are JSON paths into the application."""

    metric: str
    value: float
    formula: str
    sources: list[str]


class Flag(BaseModel):
    code: str
    severity: Literal["critical", "high", "medium", "low"]
    message: str
    agent: str


class AgentReport(BaseModel):
    agent: str
    summary: str
    evidence: list[Evidence] = []
    flags: list[Flag] = []
    details: dict[str, Any] = {}
