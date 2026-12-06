"""Weather risk engine: pure Python, no Django, no network.

Levels are integers so they can be compared, averaged and sent to the map as-is:
    0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel

BOUNDARY RULE (used everywhere, in code, tests and the UI): every range includes its LOWER bound.
A value equal to a threshold belongs to the higher level. So wind 25.0 mph is Moderate, rain 0.25 in/hr
is High, and snow 3.0 in/hr is No Travel. The brief's ">1.00" rain and ">3.0" snow rows are therefore read
as ">= 1.00" and ">= 3.0", which keeps one consistent rule for all three conditions.

A checkpoint's level is the WORST of wind, rain and snow, and then the load rules are applied on top.
"""
from dataclasses import dataclass

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ('Low', 'Moderate', 'High', 'Severe', 'No Travel')

# Lower bound of Moderate, High, Severe, No Travel for each condition.
WIND_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)

# Load rules. The brief says "> lb", so exactly 30,000 / 40,000 lb does not trigger them.
HEAVY_LOAD_LB = 30_000      # with Severe wind (45-54 mph) -> No Travel
VERY_HEAVY_LOAD_LB = 40_000  # with High wind (35-44 mph)   -> Severe


@dataclass(frozen=True)
class Risk:
    level: int
    wind_level: int
    rain_level: int
    snow_level: int
    load_adjusted: bool   # True when the load rules raised the level above the weather-only level


def level_for(value, thresholds):
    """Level for one reading: how many thresholds it has reached (lower bound inclusive)."""
    return sum(value >= t for t in thresholds)


def assess(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Risk at one checkpoint (or one heatmap cell and hour)."""
    wind = level_for(wind_mph, WIND_MPH)
    rain = level_for(rain_in_hr, RAIN_IN_HR)
    snow = level_for(snow_in_hr, SNOW_IN_HR)
    weather_only = max(wind, rain, snow)

    level = weather_only
    if wind == SEVERE and load_lb > HEAVY_LOAD_LB:
        level = max(level, NO_TRAVEL)
    elif wind == HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        level = max(level, SEVERE)
    # wind >= 55 mph is already No Travel for any load (it is the top wind level).
    return Risk(level, wind, rain, snow, load_adjusted=level > weather_only)


@dataclass(frozen=True)
class RiskMiles:
    """Miles driven at each level, plus miles whose weather is unknown (ETA beyond the forecast)."""
    by_level: tuple          # 5 floats: Low .. No Travel
    unknown: float

    @property
    def known(self):
        return sum(self.by_level)

    @property
    def average_risk(self):
        """Distance-weighted average level (0..4) over the miles with known weather."""
        known = self.known
        if known <= 0:
            return 0.0
        return sum(level * miles for level, miles in enumerate(self.by_level)) / known

    @property
    def no_travel(self):
        return self.by_level[NO_TRAVEL]

    @property
    def severe(self):
        return self.by_level[SEVERE]

    @property
    def high(self):
        return self.by_level[HIGH]


def miles_by_level(checkpoint_miles, levels):
    """Assign route miles to levels.

    Each checkpoint's level covers the miles since the PREVIOUS checkpoint (the first one covers the miles
    from the start). The destination is the last checkpoint, so the segments add up to the whole route.
    `levels` holds an int per checkpoint, or None when the forecast does not reach that ETA.
    """
    totals = [0.0] * 5
    unknown = 0.0
    previous = 0.0
    for mile, level in zip(checkpoint_miles, levels):
        length = max(mile - previous, 0.0)
        previous = mile
        if level is None:
            unknown += length
        else:
            totals[level] += length
    return RiskMiles(tuple(totals), unknown)
