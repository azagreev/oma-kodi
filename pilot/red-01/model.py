"""Synthetic amounts only; money and hours use exact decimal arithmetic.

Six occupied nights earn 18000 before discount. Fixed cash costs are 1500;
each checkout, including the final one, needs one cleaning costing 500 and
two hours. Owner time is valued at 600 per hour. No other costs, demand
changes or gaps are assumed. A helper replaces hours one for one, quoted
at 600 per hour in the comparison. These assumptions do not set real prices.
"""

from dataclasses import dataclass
from decimal import Decimal


def nonnegative(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("A numeric value is required")
    value = Decimal(str(value))
    if not value.is_finite() or value < 0:
        raise ValueError("A finite nonnegative value is required")
    return value


@dataclass(frozen=True)
class Contribution:
    cash: Decimal
    after_labor: Decimal
    owner_hours: Decimal


def contribution(revenue, cash_costs, hours, hourly_rate, *,
                 helper_hours=0, helper_cost=None):
    """cash_costs excludes helper pay and imputed owner labor.

    hours is total required work; helper_hours replaces part of it.
    Deduct helper pay once in cash and only remaining owner time in labor.
    A replacement needs an explicit quote, which may be zero.
    """
    revenue, cash_costs, hours, hourly_rate, helper_hours = map(
        nonnegative, (revenue, cash_costs, hours, hourly_rate, helper_hours))
    if helper_cost is None:
        if helper_hours:
            raise ValueError("Replacement requires an explicit helper quote")
        helper_cost = 0
    helper_cost = nonnegative(helper_cost)
    if helper_hours > hours or (helper_cost and not helper_hours):
        raise ValueError("Helper pay must cover valid replacement hours")
    owner_hours = hours - helper_hours
    cash = revenue - cash_costs - helper_cost
    return Contribution(cash, cash - owner_hours * hourly_rate, owner_hours)


@dataclass(frozen=True)
class StayPlan:
    nights: int
    stays: int
    cleanings: int
    revenue: Decimal
    cash_costs: Decimal
    result: Contribution


@dataclass(frozen=True)
class Comparison:
    short: StayPlan
    long: StayPlan
    alternative: StayPlan
    max_discount: Decimal
    cash_delta: Decimal
    warning: str


def compare_six_nights(discount=0):
    """Compare three two-night stays, one six-night stay and a helper option.

    Revenue is equal before discount. Only the long stay receives discount.
    The alternative keeps three stays and delegates all cleaning hours.
    max_discount preserves cash contribution, independent of time saved.
    """
    discount = nonnegative(discount)
    gross = Decimal(18000)
    fixed, cleaning, hours_per_cleaning, rate = map(
        Decimal, (1500, 500, 2, 600))
    if discount > gross:
        raise ValueError("Discount exceeds gross revenue")

    def plan(stays, reduction=0, helper=False):
        revenue = gross - reduction
        costs = fixed + cleaning * stays
        hours = hours_per_cleaning * stays
        result = contribution(revenue, costs, hours, rate,
                              helper_hours=hours if helper else 0,
                              helper_cost=hours * rate if helper else 0)
        return StayPlan(6, stays, stays, revenue, costs, result)

    short, long, alternative = plan(3), plan(1, discount), plan(3, helper=True)
    max_discount = short.cash_costs - long.cash_costs
    delta = long.result.cash - short.result.cash
    warning = "Cash contribution falls despite fewer owner hours." if delta < 0 else ""
    return Comparison(short, long, alternative, max_discount, delta, warning)
