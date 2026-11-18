"""Analysis script 5 of 6: the longest gap filling may close, on the general open-play sample.

For `pose-clean-up-ai.md`. Needs `general-sample.py` and `bone-lengths.py` run first.

The sample is clean stretches from the general sample: runs of at least 21 consecutive
frames with complete, uncollapsed pose that `goalside`'s default glitch thresholds do not
flag, each labelled by the movement type at its centre frame, ordinary or active, with
1,500 of each drawn with a fixed seed. Frames the glitch checks flag, and kicks, are left
out.

For gaps of 1 to 8 frames deleted from each stretch's middle and filled linearly or
cubically, the script measures how far the cleaned output moves, against the data's own
jitter (raw frames' distance from the cleaned path) on the same frames. The clean-up is
the working method without dropping: 5 frames, with bone lengths fitted to all on-screen
frames before smoothing. A gap limit per body part is the longest gap whose
90th-percentile fill error is no larger than the 90th-percentile jitter.

Writes to `outputs/gap_limits/` beside this file.

    uv run python papers/005-pose-clean-up/gap-limits.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from goalside.skillcorner.clean import BoneSource, CleanMethod, GlitchThresholds, glitch_flags, on_screen, runs  # noqa: E402
from goalside.skillcorner.skeleton import PARTS  # noqa: E402

from comparison import gap_fill_table, lengths_lookup, noise_floor_table, player_errors  # noqa: E402
from samples import load_sample  # noqa: E402

PAPER = Path(__file__).parent / "outputs"
OUT = PAPER / "gap_limits"
GAPS = range(1, 9)
KINDS = ("linear", "cubic")
STRETCH = 21  # the longest gap, 8, with at least 6 frames either side
PER_TYPE = 1500  # stretches sampled per movement type, with a fixed seed
METHOD = CleanMethod(window=5, fit_bones=True, fit_order="before", bone_source=BoneSource("all"))


def gap_limits(fill: pl.DataFrame, floor: pl.DataFrame) -> dict[str, dict[str, int]]:
    """Per fill kind and body part, the longest gap from 1 whose p90 fill error is within the p90 jitter."""
    p90 = fill.filter(pl.col("statistic") == "p90")
    noise = dict(floor.filter(pl.col("statistic") == "p90").select(
        pl.col("measure").str.replace("noise_cm.", ""), "value").iter_rows())
    out = {}
    for kind in KINDS:
        out[kind] = {}
        for part, limit in noise.items():
            within = {int(s) for s, v in p90.filter((pl.col("method") == f"fill-{kind}")
                                                     & (pl.col("measure") == f"fill_error_cm.{part}"))
                      .select("set", "value").iter_rows() if v <= limit}
            longest = 0
            while longest + 1 in within:
                longest += 1
            out[kind][part] = longest
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    items, labels = load_sample(PAPER / "general_sample.npz")
    poses = [i.pose for i in items]
    errors = player_errors(poses, [on_screen(p.points) for p in poses])

    thresholds = GlitchThresholds()
    stretches = {"ordinary": [], "active": []}
    for w, (pose, label_masks) in enumerate(zip(poses, labels)):
        clean = on_screen(pose.points) & ~glitch_flags(pose.points, pose.error, thresholds,
                                                       errors[(pose.match_id, pose.player_id)]).any(axis=1)
        for start, stop in runs(clean):
            if stop - start >= STRETCH:
                centre = (start + stop) // 2
                kind = ("active" if label_masks["active"][centre] else
                        "ordinary" if label_masks["ordinary"][centre] else None)
                if kind:
                    stretches[kind].append((w, int(start), int(stop)))
    generator = np.random.default_rng(0)
    found = {kind: len(v) for kind, v in stretches.items()}
    stretches = {kind: [v[i] for i in sorted(generator.choice(len(v), size=min(PER_TYPE, len(v)), replace=False))]
                 for kind, v in stretches.items()}
    print(f"clean stretches found: {found}; used: { {k: len(v) for k, v in stretches.items()} }", flush=True)

    lengths = lengths_lookup(pl.read_parquet(PAPER / "bone_lengths.parquet"))
    results = {}
    for name, chosen in stretches.items():
        fill = gap_fill_table(poses, chosen, GAPS, KINDS, METHOD, lengths)
        masks = [np.zeros(len(p.points), dtype=bool) for p in poses]
        for w, start, stop in chosen:
            masks[w][start:stop] = True
        floor = noise_floor_table(poses, masks, METHOD, lengths)
        fill.write_parquet(OUT / f"gap_fill_{name}.parquet")
        floor.write_parquet(OUT / f"noise_floor_{name}.parquet")
        results[name] = {"stretches": len(chosen), "limits": gap_limits(fill, floor), "fill": fill, "floor": floor}
        print(f"{name}: limits {results[name]['limits']}", flush=True)

    (OUT / "gap_limits.json").write_text(json.dumps(
        {"stretches_found": found, **{n: {"stretches": r["stretches"], "limits": r["limits"]} for n, r in results.items()},
         "method": METHOD.to_dict()}, indent=2), encoding="utf-8")

    fig, axes = plt.subplots(1, len(PARTS), figsize=(4 * len(PARTS), 3.6), sharex=True, layout="constrained")
    for ax, part in zip(axes, PARTS):
        for name, style in (("ordinary", "-"), ("active", "--")):
            r = results[name]
            for kind, colour in (("linear", "#2a78d6"), ("cubic", "#eb6834")):
                d = (r["fill"].filter((pl.col("method") == f"fill-{kind}")
                                      & (pl.col("measure") == f"fill_error_cm.{part}")
                                      & (pl.col("statistic") == "p90"))
                     .with_columns(pl.col("set").cast(pl.Int32)).sort("set"))
                ax.plot(d["set"], d["value"], style, color=colour, label=f"{kind}, {name}")
            jitter = r["floor"].filter((pl.col("measure") == f"noise_cm.{part}")
                                       & (pl.col("statistic") == "p90"))["value"][0]
            ax.axhline(jitter, color="#898781", ls=style, lw=1)
        ax.axvline(2, color="#c3c2b7", lw=1)
        ax.set_title(part, fontsize=10)
        ax.set_xlabel("gap (frames)")
    axes[0].set_ylabel("90th percentile error (cm)")
    axes[-1].legend(fontsize=7)
    fig.suptitle("Fill error against gap length; all outfield players in open play, pooled across Match A and "
                 "Match B (grey: jitter of measured frames; vertical line: the 2-frame limit)", fontsize=10)
    fig.savefig(OUT / "gap-limits.png", dpi=110)


if __name__ == "__main__":
    main()
