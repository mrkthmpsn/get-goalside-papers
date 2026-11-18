"""Analysis script 6 of 6: every clean-up variant in the paper, scored on the four checks, with the figures.

For `pose-clean-up-ai.md`. Needs `general-sample.py`, `glitch-thresholds.py` and
`bone-lengths.py` run first, and paper 003's stage 1
(`papers/003-engagement-pose-checks/engagement-windows.py`).

The samples are the general sample (labelled ordinary or active, on the ball, and
close), the defenders' frames around paper 003's close engagements, and the kicking foot
at the classified footed passes and shots, each reported per match and pooled. No
setting is derived here: the methods use `goalside`'s defaults (glitch thresholds at 3.5
times the normal range with the error-ratio check off, and gaps of up to 2 frames
filled). The checks are limb and angle zigzag; bone consistency for thighs, shins and
upper arms, and separately for the feet, measured before a final bone fit; passes over
15m/s; and shots under 8m/s.

Writes `general_consistency.parquet`, `engagement_consistency.parquet`, `kicks.parquet`,
`methods.parquet` and the figures to `outputs/` beside this file. With `--figures-only`
it redraws the figures from the saved tables.

    uv run python papers/005-pose-clean-up/variants.py
"""

import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from goalside.skillcorner.clean import WORKING_METHOD, BoneSource, CleanMethod  # noqa: E402

from comparison import consistency_table, kick_speed_table, lengths_lookup, method_grid, method_table  # noqa: E402
from samples import MATCH_IDS, engagement_windows, kick_windows, load_sample, pass_table, shot_table  # noqa: E402

OUT = Path(__file__).parent / "outputs"
MATCH_NAMES = {1925299: "Match A", 1996435: "Match B"}
POOLED = "pooled across Match A and Match B"
LABELS = ("all", "ordinary", "active", "on_ball", "close")
#: Bone consistency is scored on these sets separately: the rigid limb bones least affected by
#: fuzzy hands, and the feet, which are short against their error.
BONE_SETS = {
    "thighs, shins, upper arms": [(f"{s}{a}", f"{s}{b}") for s in "lr"
                                  for a, b in (("Hip", "Knee"), ("Knee", "Ankle"), ("Shoulder", "Elbow"))],
    "feet": [(f"{s}Ankle", f"{s}{t}") for s in "lr" for t in ("Heel", "BigToe", "SmallToe")],
}
#: Kicking-foot speed bounds: passes above the ceiling mean noise left in, and shots below the
#: floor mean over-smoothing.
PASS_CEILING, SHOT_FLOOR = 15.0, 8.0
REFERENCE = "all"  # the bone source every method's bone consistency is measured against
METHODS = [
    *method_grid(window=[None, 5, 7, 9, 11]),
    CleanMethod(window=5, drop_glitches=True, fill=True),
    CleanMethod(window=5, drop_glitches=True, fill=True, fit_bones=True, fit_order="after", bone_source=BoneSource("all")),
    WORKING_METHOD,
    CleanMethod(window=5, drop_glitches=True, fill=True, fit_bones=True, fit_order="before", bone_source=BoneSource("first")),
    CleanMethod(window=7, drop_glitches=True, fill=True, fit_bones=True, fit_order="before", bone_source=BoneSource("all")),
    CleanMethod(window=9, drop_glitches=True, fill=True, fit_bones=True, fit_order="before", bone_source=BoneSource("all")),
]


def per_match_sets(match_id: int, masks: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Frame sets named `<match>|<label>` and `pooled|<label>`."""
    return {f"{scope}|{label}": masks[label] for label in masks for scope in (str(match_id), "pooled")}


def run() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lengths = lengths_lookup(pl.read_parquet(OUT / "bone_lengths.parquet"))
    reference = {(m, p): v for (s, m, p), v in lengths.items() if s == REFERENCE}
    method_table(METHODS).write_parquet(OUT / "methods.parquet")

    items, labels = load_sample(OUT / "general_sample.npz")
    poses = [i.pose for i in items]
    sets = [per_match_sets(p.match_id, label_masks) for p, label_masks in zip(poses, labels)]
    started = time.time()
    consistency_table(METHODS, poses, sets, lengths, reference, BONE_SETS).write_parquet(
        OUT / "general_consistency.parquet")
    print(f"general sample: {time.time() - started:.0f}s", flush=True)

    engagements, engagement_sets = engagement_windows()
    keep = [i for i, s in enumerate(engagement_sets) if "close" in s]
    print(f"close engagements: {len(keep)}", flush=True)
    started = time.time()
    consistency_table(METHODS, [engagements[i] for i in keep],
                      [per_match_sets(engagements[i].match_id, {"engagement close": engagement_sets[i]["close"]})
                       for i in keep],
                      lengths, reference, BONE_SETS).write_parquet(OUT / "engagement_consistency.parquet")
    print(f"engagement close frames: {time.time() - started:.0f}s", flush=True)

    started = time.time()
    tables = []
    for name, events, above, below in (("passes", pass_table(), PASS_CEILING, None),
                                       ("shots", shot_table(), None, SHOT_FLOOR)):
        kicks, _ = kick_windows(events)
        for scope in ("pooled", *map(str, MATCH_IDS)):
            chosen = kicks if scope == "pooled" else [k for k in kicks if str(k.pose.match_id) == scope]
            tables.append(kick_speed_table(METHODS, chosen, lengths, f"{scope}|{name}", above, below))
    pl.concat(tables).write_parquet(OUT / "kicks.parquet")
    print(f"kicks: {time.time() - started:.0f}s", flush=True)


def value(df: pl.DataFrame, method: str, set_name: str, measure: str, statistic: str) -> float:
    found = df.filter((pl.col("method") == method) & (pl.col("set") == set_name) & (pl.col("measure") == measure)
                      & (pl.col("statistic") == statistic))["value"]
    return float(found[0]) if len(found) and found[0] is not None else np.nan


def figures() -> None:
    general = pl.read_parquet(OUT / "general_consistency.parquet")
    engagement = pl.read_parquet(OUT / "engagement_consistency.parquet")
    kicks = pl.read_parquet(OUT / "kicks.parquet")
    names = [m.name for m in METHODS]

    # 1. the problems: raw pose by movement type and flag, per match
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), layout="constrained")
    x = np.arange(len(LABELS))
    for ax, (measure, stat, title) in zip(axes, (("limb_zigzag_m", "p99", "Limb zigzag, 99th percentile (cm)"),
                                                  ("bone_off.thighs, shins, upper arms", "p50",
                                                   "Worst limb bone off its usual length, median (%)"))):
        for j, match_id in enumerate(MATCH_IDS):
            ax.bar(x + (j - 0.5) * 0.38, [value(general, "raw", f"{match_id}|{l}", measure, stat) * 100 for l in LABELS],
                   0.36, label=MATCH_NAMES[match_id])
        ax.set_xticks(x, LABELS)
        ax.set_title(title, fontsize=9)
    axes[0].legend(fontsize=8)
    fig.suptitle("Raw pose by movement type and flag, all outfield players in open play, per match", fontsize=10)
    fig.savefig(OUT / "fig1-raw-problems.png", dpi=110)

    # 2. jitter against real speed, per method
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2), layout="constrained")
    y = np.arange(len(names))
    axes[0].barh(y - 0.2, [value(general, n, "pooled|all", "limb_zigzag_m", "p99") * 100 for n in names], 0.38,
                 label="open play, all frames")
    axes[0].barh(y + 0.2, [value(engagement, n, "pooled|engagement close", "limb_zigzag_m", "p99") * 100 for n in names],
                 0.38, label="defenders' close engagement frames")
    axes[0].set_yticks(y, names, fontsize=8)
    axes[0].set_title("Limb zigzag, 99th percentile (cm)", fontsize=9)
    axes[0].legend(fontsize=8)
    axes[1].barh(y - 0.2, [value(kicks, n, "pooled|passes", "kick_share_above.15", "share") * 100 for n in names], 0.38,
                 label="passes over 15m/s (noise left in)")
    axes[1].barh(y + 0.2, [value(kicks, n, "pooled|shots", "kick_share_below.8", "share") * 100 for n in names], 0.38,
                 label="shots under 8m/s (over-smoothed)")
    axes[1].set_yticks(y, [""] * len(names))
    axes[1].set_title("Kicking foot outside the bounds (% of kicks)", fontsize=9)
    axes[1].legend(fontsize=8)
    fig.suptitle(f"Each method on jitter and on real kick speed, {POOLED}", fontsize=10)
    fig.savefig(OUT / "fig2-jitter-and-speed.png", dpi=110)

    # 3. bone consistency per method
    fig, ax = plt.subplots(figsize=(9, 4.2), layout="constrained")
    for offset, (measure, label) in zip((-0.2, 0.2), (("bone_off.thighs, shins, upper arms", "thighs, shins, upper arms"),
                                                     ("bone_off.feet", "feet"))):
        ax.barh(y + offset, [value(general, n, "pooled|all", measure, "p50") * 100 for n in names], 0.38, label=label)
    ax.set_yticks(y, names, fontsize=8)
    ax.set_title(f"Worst bone off its usual length, median (%), open play, {POOLED}; before any fit after smoothing",
                 fontsize=9)
    ax.legend(fontsize=8)
    fig.savefig(OUT / "fig3-bone-consistency.png", dpi=110)

    # 5. glitch thresholds at k times the normal range
    k = pl.read_parquet(OUT / "glitch_k.parquet")
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), layout="constrained")
    for column, label in (("shots kicks flagged", "shots"), ("passes kicks flagged", "passes")):
        axes[0].plot(k["k"], k[column] * 100, marker="o", label=label)
    axes[0].set_title("Real kicks whose kicking leg is flagged (%)", fontsize=9)
    for label in LABELS:
        axes[1].plot(k["k"], k[f"general {label} joints flagged"] * 100, marker="o", label=label)
    axes[1].plot(k["k"], k["engagement close joints flagged"] * 100, marker="o", ls="--", label="engagement close")
    axes[1].set_yscale("log")
    axes[1].set_title("Joints flagged (%, log scale)", fontsize=9)
    for ax in axes:
        ax.set_xlabel("k, multiple of the normal range")
        ax.legend(fontsize=8)
    fig.suptitle(f"Glitch thresholds at k times the normal range, {POOLED}", fontsize=10)
    fig.savefig(OUT / "fig5-glitch-thresholds.png", dpi=110)

    # 6. bone sources
    sources = pl.read_parquet(OUT / "bone_sources.parquet")
    player_matches = sources.select("match_id", "player_id").unique().height
    s = (sources.with_columns(src=pl.when(pl.col("kind") == "random").then(pl.lit("random10s"))
                              .otherwise(pl.col("source")))
         .group_by("src", "needs").agg(vs=pl.col("vs_reference").median(), spread=pl.col("spread").median())
         .filter(pl.col("src") != REFERENCE).sort("vs"))
    fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
    yy = np.arange(s.height)
    ax.barh(yy, s["vs"] * 100)
    ax.set_yticks(yy, [f"{a}  ({b})" for a, b in s.select("src", "needs").iter_rows()], fontsize=8)
    ax.set_title(f"Limb bones' median difference from the all-frames length (%), {player_matches} player-matches, "
                 f"{POOLED}", fontsize=9)
    fig.savefig(OUT / "fig6-bone-sources.png", dpi=110)

    # 7. the working method against raw pose, by movement type and flag
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), layout="constrained")
    for ax, (measure, stat, title) in zip(axes, (("limb_zigzag_m", "p99", "Limb zigzag, 99th percentile (cm)"),
                                                  ("bone_off.thighs, shins, upper arms", "p50",
                                                   "Worst limb bone off its usual length, median (%)"))):
        for j, name in enumerate(("raw", WORKING_METHOD.name)):
            ax.bar(x + (j - 0.5) * 0.38, [value(general, name, f"pooled|{l}", measure, stat) * 100 for l in LABELS],
                   0.36, label=name)
        ax.set_xticks(x, LABELS)
        ax.set_title(title, fontsize=9)
        ax.legend(fontsize=8)
    fig.suptitle(f"Raw pose and the chosen clean-up, all outfield players in open play, {POOLED}", fontsize=10)
    fig.savefig(OUT / "fig7-chosen-against-raw.png", dpi=110)


if __name__ == "__main__":
    if "--figures-only" not in sys.argv:
        run()
    figures()
