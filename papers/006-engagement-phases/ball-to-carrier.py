"""Analysis script 4 of 7: how far the ball is from a carrier's hips while they have it, over every player possession in both matches.

Joins each player possession's pose frames (`pose_frame(frame_start)` to `pose_frame(frame_end)`) to the
player's `midHip` and the `frames` table's ball, and prints the distance's percentiles and the share
of frames and possessions within 1.5 to 3 m. It sets `encounters.BALL_HOLD_M` (2.5 m).

    uv run python papers/006-engagement-phases/ball-to-carrier.py
"""
import numpy as np
import polars as pl

from goalside.skillcorner.dynamic_events import scan_dynamic_events
from goalside.skillcorner.frames import pose_frame
from goalside.skillcorner.pose import scan_pose, scan_pose_frames

poss = (scan_dynamic_events().filter(pl.col("match_id").is_in((1925299, 1996435))
                                   & (pl.col("event_type").cast(pl.String) == "player_possession"))
        .select(pl.col("match_id").cast(pl.Int64), pl.col("period").cast(pl.Int64), "player_id", "frame_start", "frame_end",
                pl.col("end_type").cast(pl.String)).collect())
poss = poss.with_columns(f0=pose_frame(pl.col("frame_start")).cast(pl.Int32),
                         f1=pose_frame(pl.col("frame_end")).cast(pl.Int32), pid=pl.int_range(pl.len()))
frames = poss.with_columns(frame=pl.int_ranges("f0", pl.col("f1") + 1)).explode("frame").with_columns(
    pl.col("frame").cast(pl.Int32), rel=(pl.col("frame") - pl.col("f0")) / (pl.col("f1") - pl.col("f0")).clip(1))
hips = (scan_pose().filter(pl.col("joint").cast(pl.String) == "midHip")
        .select("match_id", "period", "frame", "player_id", "x", "y").collect())
ball = (scan_pose_frames().select("match_id", "period", "frame", ball_x="ball_data_x", ball_y="ball_data_y",
                                   ball_is_detected="ball_data_is_detected").collect())
d = (frames.join(hips, on=["match_id", "period", "frame", "player_id"]).join(ball, on=["match_id", "period", "frame"])
     .with_columns(dist=((pl.col("x") - pl.col("ball_x")) ** 2 + (pl.col("y") - pl.col("ball_y")) ** 2).sqrt())
     .drop_nulls("dist"))
q = (10, 25, 50, 75, 90, 95)


def show(name, x):
    print(f"{name}: n={len(x)}, " + ", ".join(f"p{k} {np.percentile(x, k):.2f}" for k in q))


print(f"{poss.height} possessions, {d['pid'].n_unique()} with pose frames")
show("all frames", d["dist"].to_numpy())
show("ball detected", d.filter("ball_is_detected")["dist"].to_numpy())
mid = d.filter(pl.col("rel").is_between(0.2, 0.8))
show("middle 60% of each possession", mid["dist"].to_numpy())
show("middle, ball detected", mid.filter("ball_is_detected")["dist"].to_numpy())
long = d.filter((pl.col("f1") - pl.col("f0")) >= 25)
show("possessions of 1s or more, middle 60%", long.filter(pl.col("rel").is_between(0.2, 0.8))["dist"].to_numpy())
per = d.group_by("pid").agg(pl.col("dist").median().alias("med"), pl.col("dist").min().alias("min"))
show("each possession's median", per["med"].to_numpy())
show("each possession's closest", per["min"].to_numpy())
for t in (1.5, 2.0, 2.5, 3.0):
    print(f"within {t}m: {100 * (d['dist'] <= t).mean():.0f}% of frames; middle {100 * (mid['dist'] <= t).mean():.0f}%; "
          f"possessions reaching it {100 * (per['min'] <= t).mean():.0f}%")
