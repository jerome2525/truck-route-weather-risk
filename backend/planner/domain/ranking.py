"""Route recommendation: pure Python.

Routes are ranked by these criteria, in this exact order (smaller is better):
    1. any No Travel miles       (a route with No Travel weather always goes after one without)
    2. Severe miles
    3. High miles
    4. average risk
    5. travel time

Comparing floats directly would let noise decide ties, so values are rounded first: miles to 0.1,
average risk to 0.01 and time to the whole minute. Equal after rounding = a tie, and the next criterion decides.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    average_risk: float
    minutes: float


def sort_key(s):
    return (round(s.no_travel_miles, 1) > 0, round(s.severe_miles, 1), round(s.high_miles, 1),
            round(s.average_risk, 2), round(s.minutes))


def rank(scores):
    """Best route first. Python's sort is stable, so full ties keep the input order."""
    return sorted(scores, key=sort_key)


def _minutes(m):
    m = round(m)
    h, rem = divmod(m, 60)
    return f'{h} h {rem} min' if h else f'{m} min'


def explain(ranked):
    """One plain-English line saying why the first route wins (compared with the runner-up)."""
    best = ranked[0]
    if len(ranked) == 1:
        return f'Route {best.route_id} is the only route found.'
    other = ranked[1]
    fastest = min(ranked, key=lambda s: round(s.minutes))
    k_best, k_other = sort_key(best), sort_key(other)

    if k_best[0] != k_other[0]:
        why = (f'it avoids No Travel weather (Route {other.route_id} has '
               f'{other.no_travel_miles:.0f} miles of it)')
    elif k_best[1] != k_other[1]:
        why = f'{best.severe_miles:.0f} severe miles vs {other.severe_miles:.0f} on Route {other.route_id}'
    elif k_best[2] != k_other[2]:
        why = f'{best.high_miles:.0f} high-risk miles vs {other.high_miles:.0f} on Route {other.route_id}'
    elif k_best[3] != k_other[3]:
        why = (f'lowest average risk ({best.average_risk:.2f} vs {other.average_risk:.2f} '
               f'on Route {other.route_id})')
    else:
        # Same weather risk as the runner-up: travel time decided it.
        if all(sort_key(s)[:4] == k_best[:4] for s in ranked):
            return f'Route {best.route_id}: all routes have the same weather risk, and this one is the fastest.'
        gap = round(other.minutes) - round(best.minutes)
        if gap <= 0:
            return f'Route {best.route_id}: same weather risk and travel time as Route {other.route_id}.'
        return (f'Route {best.route_id}: same weather risk as Route {other.route_id}, '
                f'but {_minutes(gap)} faster.')

    if round(best.minutes) > round(fastest.minutes):
        extra = (f', only {_minutes(best.minutes - fastest.minutes)} slower than the fastest '
                 f'(Route {fastest.route_id})')
    else:
        extra = ' and it is also the fastest' if len(ranked) > 1 else ''
    return f'Route {best.route_id}: {why}{extra}.'
