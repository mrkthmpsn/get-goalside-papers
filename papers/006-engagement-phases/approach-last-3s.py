"""Analysis script 5 of 7: approaches longer than 3 s: their category over the whole approach and over its last 3 s (`encounters.APPROACH_WINDOW_S`), and path diagrams of those that change.

Writes `approach-last-3s-changes.png` to `outputs/` beside this file.

    uv run python papers/006-engagement-phases/approach-last-3s.py
"""
import importlib.util

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from pathlib import Path  # noqa: E402

from encounters import approach_angles, approach_type, running_velocity  # noqa: E402
from goalside.skillcorner.constants import CREDIT  # noqa: E402
from goalside.skillcorner.facing import JOINT_INDEX as J  # noqa: E402

spec = importlib.util.spec_from_file_location("f", Path(__file__).parent / "figures.py")
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)
OUT = Path(__file__).parent / "outputs"
OUT.mkdir(parents=True, exist_ok=True)

phases = pl.read_parquet(f.PHASES).with_columns(pl.col("match_id").cast(pl.Int64))
long = phases.filter("kept").filter((pl.col("approach_end") - pl.col("approach_start")) > 3.0)
loaded = f.load({"long": long.to_dicts()})
rows = []
for r in long.iter_rows(named=True):
    _, e, tl = loaded[(r["match_id"], r["event_id"])]
    t = tl["t_s"].to_numpy()
    d, c = e.defender.points[:, J["midHip"], :2], e.carrier.points[:, J["midHip"], :2]
    whole = approach_angles(d, c, (t >= r["approach_start"]) & (t <= r["approach_end"]))
    last = approach_angles(d, c, (t >= r["approach_end"] - 3.0) & (t <= r["approach_end"]))
    r = {**r, "approach_type": approach_type(whole["bearing_deg"], whole["crossing_deg"]), "bearing_deg": whole["bearing_deg"], "crossing_deg": whole["crossing_deg"]}
    rows.append({**r, "last3": approach_type(last["bearing_deg"], last["crossing_deg"]),
                 "bearing3": last["bearing_deg"], "crossing3": last["crossing_deg"],
                 "complete": f.complete(r, loaded[(r["match_id"], r["event_id"])])})
d = pl.DataFrame(rows, infer_schema_length=None).with_columns(approach_s=pl.col("approach_end") - pl.col("approach_start"))
both = d.filter(pl.col("approach_type").is_not_null() & pl.col("last3").is_not_null())
changed = both.filter(pl.col("approach_type") != pl.col("last3"))
print(f"{phases.filter('kept').filter(pl.col('approach_start').is_not_null()).height} approaches, {d.height} over 3 s, "
      f"{both.height} categorised both ways, {changed.height} change; "
      f"{d.filter(pl.col('approach_type').is_null() != pl.col('last3').is_null()).height} gain or lose a category")
with pl.Config(tbl_rows=60, tbl_cols=12, tbl_width_chars=220, fmt_str_lengths=40):
    print(changed.group_by("approach_type", "last3").len().sort("len", descending=True))
    print(changed.select("match_id", "event_id", "approach_s", "approach_type", "last3", "bearing_deg", "crossing_deg",
                         "bearing3", "crossing3", "challenge", "complete").sort("approach_s", descending=True))

# path diagrams of the changed approaches with pose for both players throughout, longest first
show = changed.filter("complete").sort("approach_s", descending=True).head(9)
cols = 3
fig, axes = plt.subplots(int(np.ceil(show.height / cols)), cols, figsize=(15, 4.3 * np.ceil(show.height / cols)),
                         layout="constrained", squeeze=False)
labelled = set()
for ax, r in zip(axes.flat, show.iter_rows(named=True)):
    _, e, tl = loaded[(r["match_id"], r["event_id"])]
    s = tl["t_s"].to_numpy()
    hips_c = e.carrier.points[:, J["midHip"], :2]
    cut = r["approach_end"] - 3.0
    approach = (s >= r["approach_start"]) & (s <= r["approach_end"])
    v = running_velocity(hips_c)[(s >= cut) & approach]
    v = v[~np.isnan(v).any(axis=1)]
    unit = (v / np.linalg.norm(v, axis=1, keepdims=True)).mean(axis=0)
    heading = float(np.arctan2(unit[1], unit[0]))
    start, end, mid = (int(np.argmin(np.abs(s - x))) for x in (r["approach_start"], r["approach_end"], cut))
    stop = r["challenge_end"] if r["challenge"] else min(r["engagement_end"], r["approach_end"] + 1.0)
    shown = (s >= r["approach_start"]) & (s <= stop)
    dd, cc = (f.turned(p, hips_c[end], heading) for p in (e.defender.points, e.carrier.points))
    flip = -1 if dd[mid, J["midHip"], 1] < 0 else 1
    dd[..., 1] *= flip
    cc[..., 1] *= flip
    early = approach & (s <= cut)
    spans = (("earlier approach", early, "#9ec1f0"), ("last 3s of the approach", (s >= cut) & approach, f.PHASE_COLOURS["approach"]),
             ("hold", (s >= r["approach_end"]) & (s <= (r["challenge_start"] if r["challenge"] else stop)), f.PHASE_COLOURS["hold"]),
             ("challenge", (s >= (r["challenge_start"] if r["challenge"] else np.inf)) & (s <= stop), f.PHASE_COLOURS["challenge"]))
    ax.plot(cc[shown, J["midHip"], 0], cc[shown, J["midHip"], 1], color=f.GREY, lw=2, label=None if "c" in labelled else "carrier's path")
    labelled.add("c")
    f.arrow(ax, cc[early, J["midHip"], :2], 0.5, f.GREY)
    f.arrow(ax, cc[shown & (s >= cut), J["midHip"], :2], 1.0, f.GREY)
    for name, mask, colour in spans:
        if mask.any():
            ax.plot(dd[mask, J["midHip"], 0], dd[mask, J["midHip"], 1], color=colour, lw=2.6,
                    label=None if name in labelled else f"defender's path, {name}")
            labelled.add(name)
            f.arrow(ax, dd[mask, J["midHip"], :2], 0.6, colour)
    for i, face, marker in ((start, "white", "o"), (mid, "white", "D"), (end, None, "o")):
        for body, colour in ((cc, f.GREY), (dd, f.PHASE_COLOURS["approach"])):
            ax.plot(*body[i, J["midHip"], :2], marker, ms=8, mec=colour, mew=2, color=face or colour)
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(color="#e4e3df", lw=0.5)
    ax.set_xlabel("metres", fontsize=8)
    ax.set_title(f"{f.MATCH_NAMES[r['match_id']]}, {r['event_id']}, approach of {r['approach_s']:.1f}s\n"
                 f"whole approach: '{r['approach_type']}'\nlast 3s: '{r['last3']}'", fontsize=9)
for ax in axes.flat[show.height:]:
    ax.axis("off")
fig.legend(fontsize=9, loc="outside lower center", ncols=5)
fig.suptitle("Approaches over 3s whose category changes when only the last 3s is used, from above, with the carrier running to the right over "
             "the last 3s and the defender on their left at its start.\nOpen circles: the start of the approach. Open diamonds: the start of the "
             f"last 3s. Filled circles: the start of the hold. Arrowheads: the direction of movement. {CREDIT}", fontsize=9)
fig.savefig(OUT / "approach-last-3s-changes.png", dpi=130)
print(OUT / "approach-last-3s-changes.png")
