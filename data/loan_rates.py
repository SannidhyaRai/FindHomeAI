"""Typical home loan rates, checked by hand on the banks' own pages."""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from config.settings import PROJECT_DIR

LOAN_RATES_FILE = PROJECT_DIR / "data" / "loan_rates.json"


class BankRate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    bank: str
    low: float
    high: float
    starts: date = Field(alias="from")
    url: str


class LoanRates(BaseModel):
    """Percent a year."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    checked_on: date
    note: str
    low: float
    high: float
    example: float
    sources: tuple[BankRate, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_range(self) -> "LoanRates":
        if self.low != min(bank.low for bank in self.sources):
            raise ValueError("low must be the lowest rate in the sources")
        if self.high != max(bank.high for bank in self.sources):
            raise ValueError("high must be the highest rate in the sources")
        if not self.low <= self.example <= self.high:
            raise ValueError("example must be between low and high")
        return self


def load_loan_rates(path: Path = LOAN_RATES_FILE) -> LoanRates:
    return LoanRates.model_validate_json(path.read_text(encoding="utf-8"))
