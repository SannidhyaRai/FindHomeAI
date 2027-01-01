"""Works out home loans: EMIs, limits, and the loan that suits a buyer. No AI is involved.

Amounts are whole rupees, and rates are percent a year.
"""

from dataclasses import dataclass

from config.settings import LAKH

MAX_YEARS = 30  # The longest home loan banks usually give
MAX_RATE = 30  # Far above any home loan, to catch typing mistakes

# RBI's limits: a loan up to this size can cover at most this percentage of the home's value.
# https://www.rbi.org.in/Scripts/BS_ViewMasCirculardetails.aspx?id=12824
_LOAN_LIMITS = ((30 * LAKH, 90), (75 * LAKH, 80), (None, 75))


@dataclass(frozen=True)
class Loan:
    amount: int
    rate: float
    years: int
    emi: int  # Paid every month
    interest: int  # Paid over the whole loan

    @property
    def total(self) -> int:
        return self.amount + self.interest


@dataclass(frozen=True)
class LoanPlan:
    """A loan for one home. loan is None when the buyer needs no loan, or can't afford one yet."""

    price: int
    down_payment: int
    needed: int  # Price minus the down payment
    largest: int  # The most a bank may lend for this home
    loan: Loan | None
    longer: Loan | None = None  # The same loan over more years: a lower EMI, but more interest
    if_rate_rises: Loan | None = None  # The same loan at a rate 1 point higher
    extra_down_payment: int = 0  # How much more the buyer needs before the loan works

    @property
    def over_limit(self) -> bool:
        return self.needed > self.largest


def get_loan(amount: int, rate: float, years: int) -> Loan:
    """EMI = P x r x (1+r)^n / ((1+r)^n - 1), where r is the monthly rate and n the months."""
    _check(rate, years)
    if amount <= 0:
        raise ValueError("The loan must be more than 0")
    exact = amount * _emi_per_rupee(rate, years)
    return Loan(amount, rate, years, round(exact), round(exact * years * 12) - amount)


def largest_loan(price: int) -> int:
    """The most RBI lets a bank lend for a home. Banks may offer less."""
    return max(
        price * percent // 100 if top is None else min(price * percent // 100, top)
        for top, percent in _LOAN_LIMITS
    )


def affordable_loan(emi: int, rate: float, years: int) -> int:
    """The largest loan that this EMI can repay."""
    _check(rate, years)
    if emi <= 0:
        raise ValueError("The EMI must be more than 0")
    return int(emi / _emi_per_rupee(rate, years))


def affordable_price(down_payment: int, emi: int, rate: float, years: int) -> int:
    """The highest price a buyer can manage, without stamp duty and registration."""
    if down_payment < 0:
        raise ValueError("The down payment can't be negative")
    price = down_payment + affordable_loan(emi, rate, years)
    if price - largest_loan(price) <= down_payment:
        return price
    # The EMI would allow more, but the down payment is too small for a loan that big.
    low, high = down_payment, price
    while high - low > 1:
        middle = (low + high) // 2
        if middle - largest_loan(middle) <= down_payment:
            low = middle
        else:
            high = middle
    return low


def plan_loan(price: int, down_payment: int, comfortable_emi: int, rate: float) -> LoanPlan:
    """The shortest loan with an EMI the buyer is comfortable with, as it costs the least."""
    if price <= 0 or down_payment < 0:
        raise ValueError("The price must be more than 0, and the down payment can't be negative")
    needed, largest = max(0, price - down_payment), largest_loan(price)
    if needed == 0:
        return LoanPlan(price, down_payment, needed, largest, None)

    most = min(largest, affordable_loan(comfortable_emi, rate, MAX_YEARS))
    if needed > most:
        return LoanPlan(
            price, down_payment, needed, largest, None, extra_down_payment=needed - most
        )
    options = (get_loan(needed, rate, years) for years in range(1, MAX_YEARS + 1))
    loan = next(option for option in options if option.emi <= comfortable_emi)
    longer = min(loan.years + 5, MAX_YEARS)
    return LoanPlan(
        price,
        down_payment,
        needed,
        largest,
        loan,
        longer=get_loan(needed, rate, longer) if longer > loan.years else None,
        if_rate_rises=get_loan(needed, rate + 1, loan.years) if rate + 1 <= MAX_RATE else None,
    )


def _emi_per_rupee(rate: float, years: int) -> float:
    monthly, months = rate / 1200, years * 12
    if monthly == 0:
        return 1 / months
    growth = (1 + monthly) ** months
    return monthly * growth / (growth - 1)


def _check(rate: float, years: int) -> None:
    if not 0 <= rate <= MAX_RATE:
        raise ValueError(f"The interest rate must be between 0 and {MAX_RATE}")
    if not 1 <= years <= MAX_YEARS:
        raise ValueError(f"The loan must last 1 to {MAX_YEARS} years")
