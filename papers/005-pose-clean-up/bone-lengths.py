"""Analysis script 4 of 6: every player's usual bone lengths from each bone source.

For `pose-clean-up-ai.md`. Needs paper 003's stage 1
(`papers/003-engagement-pose-checks/engagement-windows.py`) for the ordinary-movement source.

Each source takes a player's on-screen frames (all 29 joints, uncollapsed) over a whole
match and measures each bone's median length over the frames it selects:

- `all`: every on-screen frame;
- `first10s`: the player's first 250 on-screen frames;
- `random10s-seed0` to `-seed4`: 250 consecutive on-screen frames from a random start;
- `speed0-1`, `speed0-2` and `speed2-4`: frames whose tracking speed, at the tracking frame
  the pose frame falls in, is from the lower bound to below the upper one (m/s);
- `ordinary`: the defender's 25 frames before the physical start of each of paper 003's
  engagements with pose.

The pose is read one player at a time, so a match's pose is never held whole.

Writes `bone_lengths.parquet` (one row per player, source and bone) and
`bone_sources.parquet` (one row per player and source, over the limb bones) to `outputs/`
beside this file.

    uv run python papers/005-pose-clean-up/bone-lengths.py
"""

import time
from pathlib import Path

import numpy as np
import polars as pl

from goalside.skillcorner.clean import BoneSource, player_poses
from goalside.skillcorner.movement import with_movement
from goalside.skillcorner.pose import scan_pose
from goalside.skillcorner.tracking import scan_tracking

from comparison import bone_source_summary, bone_source_table
from samples import MATCH_IDS, ordinary_frames, speed_at_pose_frames

OUT = Path(__file__).parent / "outputs"
SPEED_BANDS = {"speed0-1": (0.0, 1.0), "speed0-2": (0.0, 2.0), "speed2-4": (2.0, 4.0)}
SOURCES = [
    BoneSource("all"), BoneSource("first"), *(BoneSource("random", seed=seed) for seed in range(5)),
    *(BoneSource("marked", label=label) for label in SPEED_BANDS), BoneSource("marked", label="ordinary"),
]
REFERENCE = "all"  # the source every other source is compared with


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ordinary = ordinary_frames()
    parts = []
    for match_id in MATCH_IDS:
        speeds = with_movement(scan_tracking().filter((pl.col("match_id") == match_id) & pl.col("is_detected"))
                               .select("match_id", "period", "player_id", "frame", "x", "y", "is_detected").collect())
        players = (scan_pose().filter(pl.col("match_id") == match_id).select("player_id").unique().collect()
                   ["player_id"].sort().to_list())
        for n, player_id in enumerate(players):
            started = time.time()
            poses = player_poses(scan_pose().filter((pl.col("match_id") == match_id)
                                                    & (pl.col("player_id") == player_id)))
            marks: dict[str, dict] = {label: {} for label in (*SPEED_BANDS, "ordinary")}
            for pose in poses:
                key = (pose.match_id, pose.period, pose.player_id)
                speed = speed_at_pose_frames(pose, speeds)
                with np.errstate(invalid="ignore"):
                    for label, (low, high) in SPEED_BANDS.items():
                        marks[label][key] = (speed >= low) & (speed < high)
                marks["ordinary"][key] = np.isin(pose.frames, list(ordinary.get(key, ())))
            parts.append(bone_source_table(poses, SOURCES, marks))
            print(f"{match_id} player {player_id} ({n + 1}/{len(players)}): {time.time() - started:.1f}s", flush=True)
    bones = pl.concat(parts)
    bones.write_parquet(OUT / "bone_lengths.parquet")
    bone_source_summary(bones, reference=REFERENCE).write_parquet(OUT / "bone_sources.parquet")


if __name__ == "__main__":
    main()
