"""Analysis script 6 of 7: whether the challenges with the defender turned away are left-right swaps in the pose data.

A swap of the left and right hip labels turns the hips' facing direction (`align.facing_angle`) by
180°, but leaves each foot's heel-to-big-toe direction where it was, so the angle between the hips'
facing and the feet's pointing direction checks the hips independently of the left-right labels.
For each challenge, at the frame where the defender's leg is closest to the carrier's feet, prints
that angle and the shoulders' facing against the hips', and whether the hips' facing turns by more
than 120° between consecutive frames within 0.5 s either side 

    uv run python papers/006-engagement-phases/turned-away.py
"""

import importlib.util
from pathlib import Path

import numpy as np
import polars as pl

from goalside.skillcorner.facing import JOINT_INDEX as J
from goalside.skillcorner.facing import facing_angle

spec = importlib.util.spec_from_file_location("figures", Path(__file__).parent / "figures.py")
figures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(figures)


def gap_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The absolute angle between two headings in radians, in degrees from 0 to 180."""
    return np.degrees(np.abs((a - b + np.pi) % (2 * np.pi) - np.pi))


def feet_heading(pose: np.ndarray) -> np.ndarray:
    """The direction the feet point, from the mean heel-to-big-toe vector of both feet.

    In radians clockwise from the positive x direction, as `goalside`'s `facing_angle` gives the hips' heading.
    """
    v = (pose[..., [J["lBigToe"], J["rBigToe"]], :2] - pose[..., [J["lHeel"], J["rHeel"]], :2]).mean(axis=-2)
    return np.arctan2(-v[..., 1], v[..., 0])


def main() -> None:
    phases = pl.read_parquet(figures.PHASES).with_columns(pl.col("match_id").cast(pl.Int64))
    challenges = phases.filter("kept", "challenge")
    loaded = figures.load({"challenges": challenges.to_dicts()})
    rows = []
    for r in challenges.iter_rows(named=True):
        _, e, timeline = loaded[(r["match_id"], r["event_id"])]
        t = timeline["t_s"].to_numpy()
        gap = timeline["leg_to_carrier_feet_m"].fill_null(np.nan).to_numpy().astype(float)
        at = int(np.nanargmin(np.where((t >= r["challenge_start"]) & (t <= r["challenge_end"]), gap, np.nan)))
        pose = e.defender.points
        hips = facing_angle(pose)
        near = np.flatnonzero(np.abs(t - t[at]) <= 0.5)
        steps = gap_deg(hips[near[1:]], hips[near[:-1]])
        rows.append({"match_id": r["match_id"], "event_id": r["event_id"], "challenge_type": r["challenge_type"],
                     "body_angle_deg": r["body_angle_deg"],
                     "hips_v_feet_deg": float(gap_deg(hips[at], feet_heading(pose[at]))),
                     "hips_v_shoulders_deg": float(gap_deg(hips[at], facing_angle(pose[at], "shoulders"))),
                     "largest_turn_deg": float(np.nanmax(steps)) if (~np.isnan(steps)).any() else None})
    d = pl.DataFrame(rows)
    with pl.Config(tbl_rows=20, tbl_cols=10, tbl_width_chars=200, float_precision=0):
        print(d.group_by("challenge_type").agg(pl.len(), pl.col("hips_v_feet_deg").median().alias("hips v feet, median"),
                                               (pl.col("hips_v_feet_deg") > 90).sum().alias("hips v feet over 90"),
                                               pl.col("hips_v_shoulders_deg").median().alias("hips v shoulders, median"),
                                               (pl.col("largest_turn_deg") > 120).sum().alias("turn over 120")))
        print(d.filter(pl.col("challenge_type") == "turned away").drop("challenge_type"))


if __name__ == "__main__":
    main()
