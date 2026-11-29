"""Analysis script 1 of 7: the phase rules over every on-ball engagement, and the challenge rule's sensitivity.

For `engagement-phases-ai.md`. Needs paper 005's `bone-lengths.py` for the bone lengths
the clean-up fits.

Applies the phase rules (`encounters.possession_phases`) to all 1,961 of SkillCorner's
on-ball engagements in both matches, in chunks so that only a chunk's cleaned pose is held
at once, and categorises every encounter's approach, hold, and challenge
(`encounters.engagement_categories`). Each row carries the defender's position from the
Dynamic Events data, grouped into centre-backs (LCB, RCB), full-backs (LB, RB), and everyone
else. For the close on-ball engagements (`interplayer_distance_min` under 1.5 m), it also
moves each threshold of the challenge rule by 0.1 m either way, and takes a three-frame
median of the leg distance, and counts the challenges each change adds or removes.

Writes `phases.parquet` (one row per on-ball engagement and meeting) and
`sensitivity.parquet` (one row per change to the challenge rule) to `outputs/` beside
this file.

    uv run python papers/006-engagement-phases/phases.py
"""

import time
from pathlib import Path

import numpy as np
import polars as pl

from encounters import (
    CHALLENGE_BALL_M,
    CLOSE_M,
    LEG_FAR_M,
    REACH_M,
    WORKING_METHOD,
    engagement_categories,
    engagement_pose,
    engagement_table,
    engagement_timeline,
    engagement_tracking,
    leg_length,
    load_bone_lengths,
    phase_bounds,
    phase_inputs,
    possession_ends,
    possession_phases,
    rolling_median,
)
from encounters import BALL_NEAR_M, CLOSING_M_S, closing_speed
from goalside.skillcorner.constants import POSE_FPS
from goalside.skillcorner.dynamic_events import scan_dynamic_events

OUT = Path(__file__).parent / "outputs"
BEFORE, AFTER = 125, 50  # pose frames: 5 s before the physical start, 2 s after frame_end
CHUNK = 200  # on-ball engagements cleaned at once
GROUPS = {"LCB": "centre-back", "RCB": "centre-back", "CB": "centre-back",
          "LB": "full-back", "RB": "full-back", "LWB": "full-back", "RWB": "full-back"}
FLAGS = ("challenge", "no_possession", "aerial", "not_close")
TIMES = ("approach_start", "approach_end", "challenge_start", "challenge_end", "engagement_end")
#: Changes to the challenge rule for the sensitivity check: a three-frame median of the leg distance, and each
#: threshold moved by 0.1 m either way.
VARIANTS = {"leg distance, 3-frame median": {"median": True},
            **{f"{name} {sign}0.1 m": {name: value + delta} for name, value in
               (("reach_m", REACH_M), ("leg_far_m", LEG_FAR_M), ("challenge_ball_m", CHALLENGE_BALL_M))
               for sign, delta in (("+", 0.1), ("-", -0.1))}}


def approach_details(b: dict, args: tuple) -> dict:
    """The distance between the players when the approach starts, or why there is no approach.

    Without an approach, the frame before the hold decides: `missing` where the distance between
    the players, its closing speed, or the ball's distance from the carrier is unknown there;
    otherwise `ball far` where the ball was more than `BALL_NEAR_M` from the carrier, and
    `not closing` where the gap was closing at no more than `CLOSING_M_S`.
    """
    t, distance, _, ball = args
    if b["approach_end"] is None:
        return {"start_gap_m": None, "no_approach_reason": None}
    if b["approach_start"] is not None:
        return {"start_gap_m": float(distance[int(np.argmin(np.abs(t - b["approach_start"])))]), "no_approach_reason": None}
    before = int(np.argmin(np.abs(t - b["approach_end"]))) - 1
    closing = closing_speed(distance, POSE_FPS)[before]
    if np.isnan(distance[before]) or np.isnan(closing) or np.isnan(ball[before]):
        reason = "missing"
    elif ball[before] > BALL_NEAR_M:
        reason = "ball far"
    else:
        reason = "not closing" if not closing > CLOSING_M_S else "other"
    return {"start_gap_m": None, "no_approach_reason": reason}


def main() -> None:
    t0 = time.time()
    table = engagement_table(before=BEFORE, after=AFTER)
    lengths = load_bone_lengths()
    ends = possession_ends()
    records, close_inputs, unusable = [], {}, 0
    for start in range(0, table.height, CHUNK):
        chunk = table.slice(start, CHUNK)
        poses, skipped = engagement_pose(chunk, WORKING_METHOD, lengths)
        unusable += skipped.height
        by_key = {(p.defender.match_id, p.event_id): p for p in poses}
        for row in chunk.iter_rows(named=True):
            e = by_key.get((row["match_id"], row["event_id"]))
            if e is None or e.carrier is None:
                unusable += e is not None
                continue
            leg = leg_length(lengths[(row["match_id"], row["player_id"])])
            timeline = engagement_timeline(e, engagement_tracking(row), leg)
            args, kwargs = phase_inputs(row, timeline, ends)
            close = row["interplayer_distance_min"] is not None and row["interplayer_distance_min"] < CLOSE_M
            for k, b in enumerate(possession_phases(args, kwargs)):
                kept = b["approach_end"] is not None and not any(b[f] for f in FLAGS[1:])
                categories = engagement_categories(b, timeline, e, leg) if kept else {}
                records.append({"match_id": row["match_id"], "event_id": row["event_id"], "spell": k,
                                "spells": b["spells"], "player_id": row["player_id"], "close": close, "kept": kept,
                                **{f: b[f] for f in FLAGS}, **{x: b[x] for x in TIMES}, "closest_leg_m": b["closest_leg_m"],
                                **(approach_details(b, args) if kept else {}), **categories})
                if close:
                    close_inputs[(row["match_id"], row["event_id"], k)] = (args, {**kwargs, "spell": k}, b["challenge"])
        print(f"  {min(start + CHUNK, table.height)} of {table.height} on-ball engagements in {time.time() - t0:.0f} s")
    print(f"{table.height} on-ball engagements; {unusable} without usable pose for both players")

    positions = scan_dynamic_events().filter(pl.col("event_type").cast(pl.String) == "on_ball_engagement").select(
        pl.col("match_id").cast(pl.Int64), "event_id", pl.col("player_position").cast(pl.String)).collect()
    phases = (pl.DataFrame(records, infer_schema_length=None).with_columns(pl.col("match_id").cast(pl.Int64))
              .join(positions, on=["match_id", "event_id"], how="left")
              .with_columns(group=pl.col("player_position").replace_strict(GROUPS, default="everyone else")))
    OUT.mkdir(parents=True, exist_ok=True)
    phases.write_parquet(OUT / "phases.parquet")
    kept = phases.filter("kept")
    print(f"{phases.height} rows, {kept.height} encounters, {kept['challenge'].sum()} with a challenge")

    rows = []
    for variant, change in VARIANTS.items():
        added = lost = 0
        for args, kwargs, before in close_inputs.values():
            if change.get("median"):
                after = phase_bounds(*args[:2], rolling_median(args[2]), args[3], **kwargs)["challenge"]
            else:
                after = phase_bounds(*args, **kwargs, **change)["challenge"]
            added += not before and after
            lost += before and not after
        rows.append({"change": variant, "challenges added": added, "challenges lost": lost})
    sensitivity = pl.DataFrame(rows)
    sensitivity.write_parquet(OUT / "sensitivity.parquet")
    base = sum(before for _, _, before in close_inputs.values())
    with pl.Config(tbl_rows=10, tbl_width_chars=160):
        print(f"Sensitivity of the challenge rule, over the {base} challenges in close on-ball engagements:")
        print(sensitivity)
    print(f"Done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
