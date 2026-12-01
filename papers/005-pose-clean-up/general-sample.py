"""Analysis script 1 of 6: the general sample of outfield players in open play, labelled from tracking.

For `pose-clean-up-ai.md`. It draws 200 random 3s windows of open play per match, loads
every outfield player with pose in each, and labels each pose frame from tracking:
ordinary or active movement, on the ball, and within 1m of another player.

The active-movement thresholds are the 80th percentiles of |acceleration| and turn rate
over the sample's player-frames, so any movement above them counts as active, whether
real or a tracking error.

Writes `general_sample.npz` with its index `general_sample.parquet`, and
`general_sample.json` with counts by match, movement type and flag, to `outputs/` beside
this file. Needs both matches' `skillcorner.pose`, `pose_frames`, `tracking`,
`phases_of_play` and `match_players` converted with goalside.

    uv run python papers/005-pose-clean-up/general-sample.py
"""

import json
from pathlib import Path

import numpy as np
import polars as pl

from goalside.skillcorner.frames import tracking_frame
from goalside.skillcorner.movement import with_movement
from goalside.skillcorner.tracking import scan_tracking

from samples import (
    MATCH_IDS, load_sample, movement_labels, nearest_player, sample_windows, save_sample,
    window_poses,
)

OUT = Path(__file__).parent / "outputs"
WINDOWS_PER_MATCH = 200
QUANTILE = 0.8


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    items, motion_parts = [], []
    for match_id in MATCH_IDS:
        windows = sample_windows(match_id, WINDOWS_PER_MATCH, seed=0)
        # window numbers unique across matches
        windows = windows.with_columns(pl.col("window") + MATCH_IDS.index(match_id) * WINDOWS_PER_MATCH)
        items += window_poses(windows)
        tracking = (scan_tracking().filter(pl.col("match_id") == match_id)
                    .select("match_id", "period", "player_id", "frame", "x", "y", "is_detected").collect())
        # goalside's speed, acceleration and turn rate, from detected positions only
        motion = with_movement(tracking.filter(pl.col("is_detected")))
        motion_parts.append(nearest_player(motion.with_columns(turn_deg_s=pl.col("turn_rate").abs().degrees())))
    motion = pl.concat(motion_parts)

    # the active thresholds over the sample's own player-frames
    keys = pl.concat([pl.DataFrame({"match_id": i.pose.match_id, "period": i.pose.period,
                                    "player_id": i.pose.player_id,
                                    "frame": tracking_frame(i.pose.frames)}) for i in items]).unique()
    in_sample = motion.with_columns(pl.col("match_id", "period", "player_id", "frame").cast(pl.Int64)).join(
        keys.with_columns(pl.all().cast(pl.Int64)), on=["match_id", "period", "player_id", "frame"], how="semi")
    thresholds = (float(in_sample["acceleration"].abs().quantile(QUANTILE)),
                  float(in_sample["turn_deg_s"].quantile(QUANTILE)))
    labels = movement_labels(items, motion, thresholds)
    save_sample(items, labels, OUT / "general_sample.npz")
    items, labels = load_sample(OUT / "general_sample.npz")  # counted as later scripts read it

    counts = {}
    for match_id in MATCH_IDS:
        chosen = [k for k, i in enumerate(items) if i.pose.match_id == match_id]
        counts[str(match_id)] = {
            "windows": len({items[k].window for k in chosen}),
            "player_windows": len(chosen),
            "players": len({items[k].pose.player_id for k in chosen}),
            "frames": int(sum(len(items[k].pose.points) for k in chosen)),
            "frames_with_pose": int(sum((~np.isnan(items[k].pose.points).any(axis=(1, 2))).sum() for k in chosen)),
            "frames_without_pose": int(sum(np.isnan(items[k].pose.points).all(axis=(1, 2)).sum() for k in chosen)),
            **{label: int(sum(labels[k][label].sum() for k in chosen))
               for label in ("ordinary", "active", "on_ball", "close")},
        }
    summary = {"active_thresholds": {"acceleration_m_s2": thresholds[0], "turn_rate_deg_s": thresholds[1]},
               "windows_per_match": WINDOWS_PER_MATCH, "seconds": 3.0, "counts": counts}
    (OUT / "general_sample.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
