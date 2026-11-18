"""Analysis script 2 of 6: which footed shots the shot floor can use, and why the rest are left out.

For `pose-clean-up-ai.md`. The shot floor needs each shot's kicking foot, which
`samples.classify_kicking_foot` finds at the possession's `frame_end` when two signals
agree: the kicking foot moves at least twice as fast as the other foot over the five
frames around it, and travels further forward. Shots struck on the run, where the
standing foot is moving fast too, and shots whose kick is not at the event frame, are
rejected.

Writes `shot_selection.parquet` (one row per footed shot, with each signal) to `outputs/`
beside this file and prints the counts. Needs both matches' `skillcorner.pose` and
`dynamic_events`.

    uv run python papers/005-pose-clean-up/shot-selection.py
"""

from pathlib import Path

import polars as pl

from samples import classify_kicking_foot, kick_poses, shot_table

OUT = Path(__file__).parent / "outputs"
OFFSETS = list(range(-15, 16))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    shots = shot_table()
    windows, mask = kick_poses(shots, OFFSETS)
    out = pl.concat([shots, classify_kicking_foot(windows, mask, OFFSETS.index(0))], how="horizontal")
    out.write_parquet(OUT / "shot_selection.parquet")
    complete = out.filter("complete")
    by_match = ", ".join(f"{m}: {n}" for m, n in out.group_by("match_id").len().sort("match_id").iter_rows())
    print(f"footed shots: {out.height} ({by_match})")
    print(f"complete pose from 3 frames before to 2 after: {complete.height}")
    print(f"  speed rule fails: {complete.filter(~pl.col('speed_signal')).height}; "
          f"forward-travel rule fails: {complete.filter(~pl.col('travel_signal')).height}; "
          f"both pass, kept: {out['kick_foot'].is_not_null().sum()}")
    print(out.group_by("match_id").agg(kept=pl.col("kick_foot").is_not_null().sum(), shots=pl.len()).sort("match_id"))


if __name__ == "__main__":
    main()
