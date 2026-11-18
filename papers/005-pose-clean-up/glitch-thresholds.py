"""Analysis script 3 of 6: the glitch checks' normal range, and what k times it drops.

For `pose-clean-up-ai.md`. Needs `general-sample.py` run first, and paper 003's stage 1
(`papers/003-engagement-pose-checks/engagement-windows.py`).

The normal range of each check is its 99th percentile per body part on raw pose, over
every on-screen frame of the general sample together with the passer's pose 15 frames
either side of each pass whose kicking foot is classified. The error ratio's range comes
from the general sample alone, because the pass windows carry no error radii. Shots are
kept out of the range so they can test it. For each multiple k, a joint is dropped when a
check exceeds k times its normal range, and the script measures how often that happens
to the kicking leg of real kicks and to the joints of each kind of frame.

Writes `normal_range.json` and `glitch_k.parquet` to `outputs/` beside this file, and
fails if the measured normal range differs from `goalside`'s `clean.NORMAL_RANGE` by more
than its rounding.

    uv run python papers/005-pose-clean-up/glitch-thresholds.py
"""

import json
from pathlib import Path

import numpy as np
import polars as pl

from goalside.skillcorner.clean import JOINT_INDEX, NORMAL_RANGE, glitch_measures, on_screen, per_joint, usual_error

from comparison import FEET, glitch_threshold_table, player_errors
from samples import engagement_windows, kick_windows, load_sample, pass_table, shot_table

OUT = Path(__file__).parent / "outputs"
CHECKS = ("zigzag_m", "jump_m_s")  # the error-ratio check is off by default; its range is still recorded
MULTIPLES = (1.0, 1.5, 2.0, 3.0, 3.5, 4.0)
FRAME_LABELS = ("all", "ordinary", "active", "on_ball", "close")


def main() -> None:
    items, labels = load_sample(OUT / "general_sample.npz")
    general = [i.pose for i in items]
    passes, _ = kick_windows(pass_table())
    shots, _ = kick_windows(shot_table())
    print(f"classified kicks: {len(passes)} passes, {len(shots)} shots", flush=True)

    normal = glitch_threshold_table(general + [k.pose for k in passes],
                                    [on_screen(p.points) for p in general] + [on_screen(k.pose.points) for k in passes])
    ranges = {check: dict(normal.filter(pl.col("check") == check).select("part", "value").iter_rows())
              for check in ("zigzag_m", "jump_m_s", "error_ratio")}
    (OUT / "normal_range.json").write_text(json.dumps(ranges, indent=2), encoding="utf-8")

    errors = player_errors(general, [on_screen(p.points) for p in general])
    engagements, engagement_sets = engagement_windows()
    engagement_errors = player_errors(engagements, [s["ordinary"] for s in engagement_sets])
    general_measures = [glitch_measures(p.points, p.error, errors[(p.match_id, p.player_id)]) for p in general]
    engagement_measures = [glitch_measures(p.points, p.error,
                                           engagement_errors.get((p.match_id, p.player_id), np.full(29, np.nan)))
                           for p in engagements]
    kick_measures = {name: [(k, glitch_measures(k.pose.points, k.pose.error, usual_error(k.pose.error))) for k in kicks]
                     for name, kicks in (("shots", shots), ("passes", passes))}

    rows = []
    for multiple in MULTIPLES:
        limits = {check: per_joint({part: multiple * v for part, v in ranges[check].items()}) for check in CHECKS}

        def flagged(measures: dict, rows_chosen) -> np.ndarray:
            return np.any([np.nan_to_num(measures[c][rows_chosen], nan=-np.inf) > limits[c] for c in CHECKS], axis=0)

        row = {"k": multiple}
        for name, pairs in kick_measures.items():
            hits = []
            for kick, measures in pairs:
                columns = [JOINT_INDEX[j] for j in FEET[kick.side]] + [JOINT_INDEX[f"{kick.side[0]}Knee"]]
                hits.append(bool(flagged(measures, slice(kick.at - 3, kick.at + 4))[:, columns].any()))
            row[f"{name} kicks flagged"] = float(np.mean(hits))
        for label in FRAME_LABELS:
            hit = present = 0
            for pose, measures, label_masks in zip(general, general_measures, labels):
                chosen = label_masks[label]
                joints_present = ~np.isnan(pose.points[chosen]).any(axis=2)
                hit += int((flagged(measures, chosen) & joints_present).sum())
                present += int(joints_present.sum())
            row[f"general {label} joints flagged"] = hit / present
        hit = present = 0
        for pose, measures, sets in zip(engagements, engagement_measures, engagement_sets):
            if "close" in sets:
                joints_present = ~np.isnan(pose.points[sets["close"]]).any(axis=2)
                hit += int((flagged(measures, sets["close"]) & joints_present).sum())
                present += int(joints_present.sum())
        row["engagement close joints flagged"] = hit / present
        rows.append(row)
    table = pl.DataFrame(rows)
    table.write_parquet(OUT / "glitch_k.parquet")
    pl.Config.set_tbl_width_chars(250)
    pl.Config.set_tbl_cols(20)
    pl.Config.set_float_precision(4)
    print(normal.pivot(on="check", index="part", values="value"))
    print(table)

    drift = {check: {part: (round(v, 3 if check != "jump_m_s" else 2), NORMAL_RANGE[check][part])
                     for part, v in ranges[check].items()
                     if abs(v - NORMAL_RANGE[check][part]) > (0.0006 if check != "jump_m_s" else 0.006)}
             for check in ranges}
    if any(drift.values()):
        raise SystemExit(f"clean.NORMAL_RANGE differs from the measured normal range: {drift}")


if __name__ == "__main__":
    main()
