"""Turn the raw shots into the shots on target being modelled: five outcomes, and the inputs for each shot.

StatsBomb's pitch is 120 by 80 yards, with the goal between y = 36 and y = 44. Distances are in metres.
"""

import gzip
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

DATA = Path(__file__).parent / "data"
OUTPUTS = Path(__file__).parent / "outputs"
YARD = 0.9144
NEAR_POST, FAR_POST, GOAL_LINE = 36.0, 44.0, 120.0
OUTCOMES = ["goal", "held", "out", "loose_safe", "loose_danger"]
KEEPER_OUTCOMES = {
    "Success": "held",
    "Saved Twice": "held",
    "Touched Out": "out",
    "In Play Safe": "loose_safe",
    "In Play Danger": "loose_danger",
}
HEIGHT_EDGES = [0.19, 0.5, 1.2, 1.8]


def read(filename):
    with gzip.open(DATA / filename, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def distance_to_segment(point, a, b):
    """Distance from a point to the segment a-b, and how far along it the nearest point is (0 to 1)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0 if length == 0 else max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy), t


def goal_angle(x, y):
    """Angle between the posts as seen from the shot, in degrees."""
    near = math.atan2(NEAR_POST - y, GOAL_LINE - x)
    far = math.atan2(FAR_POST - y, GOAL_LINE - x)
    return math.degrees(abs(far - near))


def goal_distance(x, y):
    return math.hypot(GOAL_LINE - x, 40 - y) * YARD


def is_modelled(shot):
    """Penalties and shootout kicks are left out everywhere."""
    return shot["period"] < 5 and shot["type"] != "Penalty"


def on_target(raw):
    """The shots on target to model, and a count of those dropped with the reason."""
    rows, dropped = [], Counter()
    for s in raw:
        if s["outcome"] not in ("Goal", "Saved", "Saved to Post"):
            continue
        if s["period"] >= 5:
            dropped["shootout"] += 1
            continue
        if s["type"] == "Penalty":
            dropped["penalty"] += 1
            continue
        outcome = "goal" if s["outcome"] == "Goal" else KEEPER_OUTCOMES.get(s["keeper_outcome"])
        if outcome is None:
            dropped[f"save outcome {s['keeper_outcome']}"] += 1
            continue
        frame = s["freeze_frame"] or []
        keepers = [
            f["location"] for f in frame if not f["teammate"] and f["position"]["name"] == "Goalkeeper"
        ]
        if not keepers:
            dropped["no keeper in the freeze frame"] += 1
            continue
        if len(s["end"]) < 3:
            dropped["no end height"] += 1
            continue
        x0, y0 = s["x"], s["y"]
        x1, y1, z = s["end"]
        if s["outcome"] == "Goal" or x1 >= 119.9:
            line_y = y1
        elif x1 - x0 <= 0.5:
            dropped["save not ahead of the shot"] += 1
            continue
        else:  # carry the shot's line on from the save to the goal line
            line_y = y0 + (y1 - y0) * (GOAL_LINE - x0) / (x1 - x0)
        kx, ky = keepers[0]
        level = min(max((kx - x0) / max(GOAL_LINE - x0, 1e-6), 0), 1)  # how far along its path the ball is level with the keeper
        in_channel = 0
        for f in frame:
            if f["location"] == keepers[0]:
                continue
            gap, along = distance_to_segment(f["location"], (x0, y0), (kx, ky))
            in_channel += gap * YARD <= 1.5 and 0 < along < 1
        rows.append(
            dict(
                event_id=s["event_id"],
                match=s["match_id"],
                player_id=s["player_id"],
                keeper_id=s["keeper_id"],
                keeper=s["keeper"],
                keeper_team=s["keeper_team"],
                gender=s["gender"],
                competition=s["competition"],
                season=s["season"],
                date=s["date"],
                outcome=outcome,
                distance=goal_distance(x0, y0),
                angle=goal_angle(x0, y0),
                reach=abs(y0 + level * (line_y - y0) - ky) * YARD,
                off_line=max(GOAL_LINE - kx, 0) * YARD,
                goal_line_reach=math.hypot(GOAL_LINE - kx, line_y - ky) * YARD,
                inside_post=min(line_y - NEAR_POST, FAR_POST - line_y) * YARD,
                height=z * YARD,
                in_channel=in_channel,
                body_part=s["body_part"],
                header=s["body_part"] == "Head",
                technique=s["technique"],
                first_time=s["first_time"],
                deflected=s["deflected"],
                free_kick=s["type"] == "Free Kick",
                xg=s["xg"],
                travel=math.hypot(x1 - x0, y1 - y0) * YARD,
                recorded_duration=s["duration"],
                keeper_time=s["keeper_time"],
                block_times=s["block_times"],
            )
        )
    return rows, dropped


def curve(value, knots):
    """A line that can change slope at each knot."""
    return [value] + [max(value - k, 0) for k in knots]


def height_band(metres):
    return int(np.searchsorted(HEIGHT_EDGES, metres, side="left"))


def techniques(rows):
    """Techniques with at least 100 shots, apart from 'Normal', which is the baseline."""
    counts = Counter(r["technique"] for r in rows)
    return [t for t, c in counts.items() if c >= 100 and t != "Normal"]


def inputs(r, technique_names):
    """The model's inputs for one shot, without speed."""
    f = {}
    for label, value, knots in (
        ("distance", r["distance"], [6, 11, 16.5, 25]),
        ("angle", r["angle"], [15, 25, 40]),
        ("reach", r["reach"], [0.5, 1, 2, 3]),
        ("off_line", r["off_line"], [1, 2, 3, 5]),
        ("inside_post", max(r["inside_post"], -0.5), [0.5, 1, 2]),
    ):
        for i, v in enumerate(curve(value, knots)):
            f[f"{label}_{i}"] = v
    band = height_band(r["height"])
    for b in range(1, 5):
        f[f"height_{b}"] = band == b
    for flag in ("header", "first_time", "deflected", "free_kick"):
        f[flag] = r[flag]
    for t in technique_names:
        f[f"technique_{t}"] = r["technique"] == t
    for c in (1, 2, 3):
        f[f"in_channel_{c}"] = min(r["in_channel"], 3) == c
    f["female"] = r["gender"] == "female"
    return f


def load():
    return on_target(read("shots.jsonl.gz"))
