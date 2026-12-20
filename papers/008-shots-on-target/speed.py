"""Shot speed: distance over time, with impossible speeds replaced.

Also estimates the timing error and can pull speeds towards typical to allow for it, which the main version
does not do.
"""

import numpy as np

from shots import curve, height_band

SLOWEST, FASTEST = 5.0, 35.0  # m/s; speeds outside this are treated as impossible
SPEED_KNOTS = [12, 16, 20, 25]
TECHNIQUES = ["Volley", "Half Volley", "Lob", "Overhead Kick", "Diving Header", "Backheel"]


def flight_time(rows):
    """Seconds from the shot to the goalkeeper's event.

    StatsBomb's recorded duration is the same thing except for deflected shots, where it stops at the
    deflection. The recorded duration is kept in the few cases where the keeper's time is not usable.
    """
    keeper = np.array([r["keeper_time"] or 0 for r in rows])
    return np.where(keeper > 0.03, keeper, recorded_duration(rows))


def recorded_duration(rows):
    return np.array([r["recorded_duration"] for r in rows])


def travel(rows):
    return np.array([r["travel"] for r in rows])


def typical_inputs(rows):
    """Inputs for the typical speed of a shot of its kind."""
    return np.array(
        [
            [1]
            + curve(r["distance"], [6, 11, 16.5, 25])
            + [r["header"], r["first_time"], r["free_kick"], r["gender"] == "female"]
            + [height_band(r["height"]) == b for b in range(1, 5)]
            + [r["technique"] == t for t in TECHNIQUES]
            for r in rows
        ],
        float,
    )


def plausible(speed):
    return (speed >= SLOWEST) & (speed <= FASTEST)


def typical_speed(rows, speed, A=None):
    """Fitted on the log of plausible speeds, then predicted for every shot."""
    A = typical_inputs(rows) if A is None else A
    ok = plausible(speed)
    return np.exp(A @ np.linalg.lstsq(A[ok], np.log(speed[ok]), rcond=None)[0])


def spread_by_duration(metres, speed, typical, groups=10):
    """Spread of log speed around the typical speed, in equal groups by expected flight time."""
    expected = metres / typical
    gap = np.log(speed / typical)
    edges = np.quantile(expected, np.linspace(0, 1, groups + 1))
    rows = []
    for low, high in zip(edges, edges[1:]):
        i = (expected >= low) & (expected <= high)
        spread = 1.4826 * np.median(np.abs(gap[i] - np.median(gap[i])))
        rows.append((np.median(expected[i]), spread))
    return np.array(rows)


def fit_timing_error(table):
    """Split the spread into a real part and a timing error: spread^2 = real^2 + (error / time)^2."""
    time, spread = table.T
    A = np.stack([np.ones_like(time), 1 / time**2], 1)
    real, error = np.sqrt(np.maximum(np.linalg.lstsq(A, spread**2, rcond=None)[0], 0))
    return float(real), float(error)


def pull(metres, speed, typical, real, error):
    """Pull each speed towards the typical speed, further for short flights."""
    expected = metres / typical
    weight = real**2 / (real**2 + (error / expected) ** 2)
    return typical * (speed / typical) ** weight


def replace_impossible(used, speed, typical):
    """Too-fast shots get the typical speed for their kind, and too-slow ones the slowest plausible speed."""
    return np.where(speed < SLOWEST, SLOWEST, np.where(speed > FASTEST, typical, used))


def columns(used, speed):
    """The model's speed inputs: a curve, and a flag for each kind of impossible speed."""
    return np.stack(
        [used]
        + [np.maximum(used - k, 0) for k in SPEED_KNOTS]
        + [speed > FASTEST, speed < SLOWEST],
        1,
    ).astype(float)


def fixed(value):
    """Speed inputs with every shot set to one plausible speed."""
    return np.array(curve(value, SPEED_KNOTS) + [0, 0], float)


def prepare(rows, time=None, pulled=None):
    """Speed, typical speed, timing-error estimate and the speed the model uses, for every shot.

    Speeds are used as they are unless `pulled` is "estimated" or a (real spread, timing error) pair.
    """
    metres = travel(rows)
    time = flight_time(rows) if time is None else time
    speed = metres / time
    typical = typical_speed(rows, speed)
    table = spread_by_duration(metres, speed, typical)
    estimate = fit_timing_error(table)
    used = speed
    if pulled is not None:
        used = pull(metres, speed, typical, *(estimate if pulled == "estimated" else pulled))
    used = replace_impossible(used, speed, typical)
    return dict(
        metres=metres, time=time, speed=speed, typical=typical, table=table,
        real=estimate[0], error=estimate[1], used=used, columns=columns(used, speed),
    )
