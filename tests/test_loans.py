"""Loans, checked against hand calculations and a month-by-month repayment."""

import pytest

from config.settings import CRORE, LAKH
from data.loan_rates import LoanRates, load_loan_rates
from utils.loans import (
    MAX_YEARS,
    affordable_loan,
    affordable_price,
    get_loan,
    largest_loan,
    plan_loan,
)


def test_emi_matches_a_hand_calculation():
    # r = 0.085 / 12 = 0.00708333 and (1 + r)^240 = 5.4412
    # EMI = 60,00,000 x 0.00708333 x 5.4412 / 4.4412 = 52,069
    loan = get_loan(60 * LAKH, 8.5, 20)
    assert loan.emi == 52_069
    assert loan.interest == pytest.approx(52_069 * 240 - 60 * LAKH, abs=240)
    assert loan.total == loan.amount + loan.interest


@pytest.mark.parametrize(
    ("amount", "rate", "years"), [(60 * LAKH, 8.5, 20), (30 * LAKH, 7.9, 10), (CRORE, 10.4, 30)]
)
def test_paying_the_emi_every_month_clears_the_loan(amount, rate, years):
    """Repays the loan one month at a time, without using the formula."""
    loan = get_loan(amount, rate, years)
    left, interest = float(amount), 0.0
    for _ in range(years * 12):
        charged = left * rate / 1200
        interest += charged
        left += charged - loan.emi
    # The EMI is rounded to a rupee, so a little may be left over.
    assert abs(left) < 2000
    assert interest == pytest.approx(loan.interest, abs=2000)


def test_a_loan_without_interest_is_split_evenly():
    loan = get_loan(12 * LAKH, 0, 10)
    assert (loan.emi, loan.interest) == (10_000, 0)


@pytest.mark.parametrize(
    ("amount", "rate", "years"),
    [(0, 9, 20), (-5, 9, 20), (LAKH, -1, 20), (LAKH, 31, 20), (LAKH, 9, 0), (LAKH, 9, 31)],
)
def test_impossible_loans_are_rejected(amount, rate, years):
    with pytest.raises(ValueError):
        get_loan(amount, rate, years)


@pytest.mark.parametrize(
    ("price", "loan"),
    [
        (20 * LAKH, 18 * LAKH),  # 90%
        (35 * LAKH, 30 * LAKH),  # 90% would be over ₹30 lakh, and 80% is less
        (40 * LAKH, 32 * LAKH),  # 80%
        (90 * LAKH, 72 * LAKH),  # 80%
        (95 * LAKH, 75 * LAKH),  # 80% would be over ₹75 lakh, and 75% is less
        (2 * CRORE, 150 * LAKH),  # 75%
    ],
)
def test_loans_stay_within_rbi_limits(price, loan):
    assert largest_loan(price) == loan


def test_affordable_loan_is_the_most_the_emi_can_repay():
    loan = affordable_loan(50_000, 9, 20)
    assert get_loan(loan, 9, 20).emi == 50_000
    assert get_loan(loan + 1000, 9, 20).emi > 50_000


def test_affordable_price_when_the_emi_is_the_limit():
    assert affordable_price(40 * LAKH, 50_000, 9, 20) == 40 * LAKH + affordable_loan(50_000, 9, 20)


def test_affordable_price_when_the_down_payment_is_the_limit():
    # ₹5 lakh down only allows the ₹30 lakh loan, however large the EMI.
    assert affordable_price(5 * LAKH, 200_000, 9, 20) == 35 * LAKH
    assert affordable_price(0, 50_000, 9, 20) == 0


@pytest.mark.parametrize("down", [3 * LAKH, 10 * LAKH, 22 * LAKH, 60 * LAKH])
def test_affordable_price_never_breaks_the_limits(down):
    price = affordable_price(down, 100_000, 9, 20)
    assert price - down <= largest_loan(price)
    assert price - down <= affordable_loan(100_000, 9, 20)


def test_plan_picks_the_shortest_loan_the_buyer_is_comfortable_with():
    plan = plan_loan(90 * LAKH, 30 * LAKH, 60_000, 8.5)
    assert (plan.loan.amount, plan.loan.years) == (60 * LAKH, 15)
    assert plan.loan.emi <= 60_000 < get_loan(60 * LAKH, 8.5, 14).emi
    assert (plan.longer.years, plan.longer.emi) == (20, 52_069)
    assert plan.longer.interest > plan.loan.interest
    assert plan.if_rate_rises.emi == get_loan(60 * LAKH, 9.5, 15).emi
    assert plan.extra_down_payment == 0 and not plan.over_limit


def test_plan_says_how_much_more_is_needed_when_the_emi_is_too_low():
    plan = plan_loan(90 * LAKH, 30 * LAKH, 30_000, 8.5)
    assert plan.loan is None and not plan.over_limit
    fixed = plan_loan(90 * LAKH, 30 * LAKH + plan.extra_down_payment, 30_000, 8.5)
    assert fixed.loan.years == MAX_YEARS and fixed.longer is None


def test_plan_says_when_the_bank_cannot_lend_enough():
    plan = plan_loan(90 * LAKH, 10 * LAKH, 200_000, 8.5)
    assert plan.loan is None and plan.over_limit
    assert plan.extra_down_payment == 8 * LAKH  # ₹80 lakh needed, and ₹72 lakh is the limit


def test_no_loan_is_needed_when_the_down_payment_covers_the_price():
    plan = plan_loan(50 * LAKH, 60 * LAKH, 20_000, 9)
    assert plan.needed == 0 and plan.loan is None and plan.extra_down_payment == 0


def test_plan_works_at_the_highest_rate():
    assert plan_loan(20 * LAKH, 10 * LAKH, 50_000, 30).if_rate_rises is None


def test_loan_rates_are_dated_and_sourced():
    rates = load_loan_rates()
    assert rates.low <= rates.example <= rates.high
    assert all(bank.url.startswith("https://") for bank in rates.sources)
    assert all(bank.starts <= rates.checked_on for bank in rates.sources)


@pytest.mark.parametrize("wrong", [{"low": 7.0}, {"high": 12.0}, {"example": 7.5}])
def test_loan_rates_must_match_their_sources(wrong):
    saved = load_loan_rates().model_dump(by_alias=True)
    with pytest.raises(ValueError):
        LoanRates.model_validate(saved | wrong)
