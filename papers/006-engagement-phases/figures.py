"""The figures of the engagement phases paper: one engagement's phases, what each category means, and an example of each.

Analysis script 3 of 7, for `engagement-phases-ai.md`. Reads `outputs/phases.parquet` (`phases.py`)
to choose the examples (the best-matching one whose players both have pose throughout its
phases), then loads and cleans only those engagements' pose with the working method and draws:

- `fig1-phases.png`: one challenge's distances with its approach, hold and challenge shaded, and
  both players from above and from the side at the phase boundaries. It is the challenge
  closest to the median approach length (1.36 s), a hold of 0.5 s and the median challenge
  length (0.88 s) among those with one meeting, a hold of at least 0.2 s, and the carrier's
  possession already started when the approach starts (MT, 2026-11-25);
- `fig2-approach-categories.png`: a drawing of the six approach categories (no data);
- `fig3-approach-examples.png`: per approach category, the kept engagement whose bearing and
  crossing are closest to the category's medians (with an approach of 1 to 2.5 s that keeps its
  category throughout), from above, all at one scale, with the carrier running to the right;
- `fig4-challenge-examples.png`: per challenge category, the challenge whose body angle is
  closest to the category's median (without low hips), both players in the defender's facing
  frame at the leg's closest point to the carrier's feet.

Figures go to `figures/` beside this file, which the paper embeds.

    uv run python papers/006-engagement-phases/figures.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from encounters import (  # noqa: E402
    APPROACH_TYPES,
    CHALLENGE_TYPES,
    WORKING_METHOD,
    challenge_frame,
    engagement_pose,
    engagement_table,
    engagement_timeline,
    engagement_tracking,
    leg_length,
    load_bone_lengths,
    running_velocity,
)
from goalside.skillcorner.constants import CREDIT, POSE_FPS  # noqa: E402
from goalside.skillcorner.facing import JOINT_INDEX as J  # noqa: E402
from goalside.skillcorner.skeleton import BONES, bone_side  # noqa: E402

HERE = Path(__file__).parent
BEFORE, AFTER = 125, 50  # pose frames: 5 s before the physical start, 2 s after frame_end, as in phases.py
SIDE_COLOURS = {"left": "#2a78d6", "right": "#eb6834", "centre": "#52514e"}
PHASE_COLOURS = {"approach": "#2a6fdb", "hold": "#d99a1e", "challenge": "#c0392b"}
PHASES = HERE / "outputs" / "phases.parquet"
FIG_DIR = HERE / "figures"  # committed with the paper, which embeds them
GREY = "#9a9893"
DPI = 150
MATCH_NAMES = {1925299: "Match A", 1996435: "Match B"}
#: What each approach category looks like, in words, for the figures' panels.
APPROACH_WORDS = {
    "chasing from behind": "'chasing from behind'\nthe defender is behind the carrier",
    "alongside": "'alongside'\nbeside the carrier, both running the same way",
    "cutting across from the side": "'cutting across from the side'\nbeside the carrier, running across or towards them",
    "backing off in front": "'backing off in front'\nin front of the carrier, both moving the same way",
    "stepping in from the front": "'stepping in from the front'\nin front of the carrier, moving across their path",
    "head-on": "'head-on'\nin front, the two running at each other",
}
CHALLENGE_WORDS = {
    "squared up": "'squared up': facing the carrier, within 45°",
    "side-on": "'side-on': the carrier to one side, 45° to 135°",
    "turned away": "'turned away': the carrier behind, over 135°",
}
#: The schematic's defender per category: bearing and heading (° from the carrier's running direction).
SCHEMATIC = {
    "chasing from behind": (180, 0),
    "alongside": (90, -15),
    "cutting across from the side": (90, -90),
    "backing off in front": (0, 0),
    "stepping in from the front": (40, -90),
    "head-on": (0, 180),
}


def pick(df: pl.DataFrame, distance: pl.Expr, n: int = 8) -> list[dict]:
    """The `n` rows of `df` with the smallest `distance`, ties broken by match and event."""
    return df.with_columns(_d=distance).sort("_d", "match_id", "event_id").head(n).to_dicts()


def complete(r: dict, loaded: tuple) -> bool:
    """Whether both players have pose on every frame from the approach (or engagement) start to the engagement end."""
    t = loaded[2]["t_s"].to_numpy()
    span = (t >= (r["approach_start"] if r["approach_start"] is not None else r["approach_end"])) & (t <= r["engagement_end"])
    return not np.isnan(loaded[2]["pose_distance_m"].fill_null(np.nan).to_numpy()[span]).any()


def choose(phases: pl.DataFrame) -> dict[str, list[dict]]:
    """The candidate examples, best first, by figure panel name."""
    kept = phases.filter("kept").with_columns(approach_s=pl.col("approach_end") - pl.col("approach_start"),
                                              challenge_s=pl.col("challenge_end") - pl.col("challenge_start"))
    challenges = kept.filter("challenge")
    received = (engagement_table(before=BEFORE, after=AFTER)
                .select(pl.col("match_id").cast(pl.Int64), "event_id",
                        reception_s=(pl.col("reception") - pl.col("start")) / POSE_FPS))
    has_ball = challenges.join(received, on=["match_id", "event_id"]).filter(
        (pl.col("reception_s") <= pl.col("approach_start")) & (pl.col("spells") == 1) & (pl.col("hold_s") >= 0.2))
    examples = {"phases": pick(has_ball,
                               (pl.col("approach_s") - 1.36).abs() + (pl.col("hold_s") - 0.5).abs()
                               + (pl.col("challenge_s") - 0.88).abs())}
    for t in APPROACH_TYPES:
        part = kept.filter((pl.col("approach_type") == t) & pl.col("approach_s").is_between(1.0, 2.5) & ~pl.col("approach_changes"))
        b, c = part["bearing_deg"].median(), part["crossing_deg"].median()
        examples[t] = pick(part, (pl.col("bearing_deg") - b).abs() + (pl.col("crossing_deg") - c).abs())
    for t in CHALLENGE_TYPES:
        part = challenges.filter((pl.col("challenge_type") == t) & ~pl.col("low"))
        examples[t] = pick(part, (pl.col("body_angle_deg") - part["body_angle_deg"].median()).abs())
    return examples


def load(examples: dict[str, dict]) -> dict[tuple[int, str], tuple]:
    """Each example engagement's table row, cleaned pose and timeline, by (match_id, event_id)."""
    keys = {(r["match_id"], r["event_id"]) for rows in examples.values() for r in rows}
    table = engagement_table(before=BEFORE, after=AFTER).with_columns(pl.col("match_id").cast(pl.Int64))
    table = table.filter(pl.struct("match_id", "event_id").map_elements(
        lambda s: (s["match_id"], s["event_id"]) in keys, return_dtype=pl.Boolean))
    lengths = load_bone_lengths()
    poses, _ = engagement_pose(table, WORKING_METHOD, lengths)
    by_key = {(p.defender.match_id, p.event_id): p for p in poses}
    out = {}
    for row in table.iter_rows(named=True):
        e = by_key[(row["match_id"], row["event_id"])]
        leg = leg_length(lengths[(row["match_id"], row["player_id"])])
        out[(row["match_id"], row["event_id"])] = (row, e, engagement_timeline(e, engagement_tracking(row), leg))
    return out


def draw(ax, pose: np.ndarray, h: int, v: int, colour: str | None, alpha: float = 1.0, lw: float = 1.4) -> None:
    """One skeleton, coloured by side when `colour` is None."""
    for a, b in BONES:
        pa, pb = pose[J[a]], pose[J[b]]
        if np.isnan(pa).any() or np.isnan(pb).any():
            continue
        ax.plot([pa[h], pb[h]], [pa[v], pb[v]], lw=lw, alpha=alpha, solid_capstyle="round",
                color=SIDE_COLOURS[bone_side((a, b))] if colour is None else colour)


def turned(points: np.ndarray, origin: np.ndarray, heading: float) -> np.ndarray:
    """Points moved so `origin` (x, y) is zero and turned so `heading` points along +x."""
    c, s = np.cos(-heading), np.sin(-heading)
    out = np.array(points, dtype=float, copy=True)
    x, y = out[..., 0] - origin[0], out[..., 1] - origin[1]
    out[..., 0], out[..., 1] = c * x - s * y, s * x + c * y
    return out


def arrow(ax, path: np.ndarray, at: float, colour: str) -> None:
    """An arrowhead on an x-y `path`, pointing along it, at the fraction `at` of its length."""
    path = path[~np.isnan(path).any(axis=1)]
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    if len(path) < 2 or along[-1] < 0.6:
        return

    def point(d: float) -> tuple[float, float]:
        return float(np.interp(d, along, path[:, 0])), float(np.interp(d, along, path[:, 1]))

    tip = min(at * along[-1] + 0.2, along[-1])
    ax.annotate("", xy=point(tip), xytext=point(tip - 0.4), zorder=5,
                arrowprops={"arrowstyle": "-|>,head_width=0.45,head_length=0.75", "color": colour, "lw": 0, "shrinkA": 0, "shrinkB": 0})


def phases_figure(r: dict, loaded: tuple) -> None:
    """One engagement's distances with its phases shaded, and the two players at the phase boundaries."""
    _, e, timeline = loaded
    s = timeline["t_s"].to_numpy() - r["approach_end"]
    spans = {"approach": (r["approach_start"], r["approach_end"]), "hold": (r["approach_end"], r["challenge_start"]),
             "challenge": (r["challenge_start"], r["challenge_end"])}
    spans = {k: (a - r["approach_end"], b - r["approach_end"]) for k, (a, b) in spans.items()}
    leg = timeline["leg_to_carrier_feet_m"].fill_null(np.nan).to_numpy().astype(float)
    during = (s >= spans["challenge"][0]) & (s <= spans["challenge"][1])
    closest = int(np.nanargmin(np.where(during, leg, np.nan)))
    moments = {"approach starts": spans["approach"][0], "hold starts": 0.0, "challenge starts": spans["challenge"][0],
               "leg closest": s[closest], "challenge ends": spans["challenge"][1]}

    fig = plt.figure(figsize=(12, 10), layout="constrained")
    grid = fig.add_gridspec(4, len(moments), height_ratios=[1.2, 1.2, 1.0, 0.7])
    curves = [fig.add_subplot(grid[0, :]), fig.add_subplot(grid[1, :])]
    curves[0].plot(s, timeline["pose_distance_m"], color="black", lw=2)
    curves[0].axhline(2, color=GREY, lw=1, ls=":")
    curves[0].set_ylabel("between the two\nplayers' hips (m)")
    curves[0].set_ylim(0, 8)
    curves[1].plot(s, leg, color="black", lw=2, label="to the carrier's nearest foot")
    curves[1].plot(s, timeline["leg_to_ball_m"], color="#4a9c6d", lw=1.6, label="to the ball")
    for y in (1.0, 0.35):
        curves[1].axhline(y, color=GREY, lw=1, ls=":")
    curves[1].set_ylabel("from the defender's\nnearest leg point (m)")
    curves[1].set_ylim(0, 4)
    curves[1].legend(fontsize=8, loc="upper left")
    curves[1].set_xlabel("seconds from the start of the hold")
    for ax in curves:
        ax.set_xlim(-2.5, 2.8)
        for name, (a, b) in spans.items():
            ax.axvspan(a, b, color=PHASE_COLOURS[name], alpha=0.18, lw=0)
    for name, (a, b) in spans.items():
        curves[0].text((a + b) / 2, 7.3, name, ha="center", va="center", fontsize=11, color=PHASE_COLOURS[name])

    for col, (label, when) in enumerate(moments.items()):
        k = int(np.argmin(np.abs(s - when)))
        hips_d, hips_c = e.defender.points[k, J["midHip"], :2], e.carrier.points[k, J["midHip"], :2]
        heading = float(np.arctan2(*(hips_c - hips_d)[::-1]))
        d, c, ball = (turned(p, hips_d, heading) for p in (e.defender.points[k], e.carrier.points[k], e.ball[k]))
        for row, (h, v) in ((2, (0, 1)), (3, (0, 2))):
            ax = fig.add_subplot(grid[row, col])
            draw(ax, c, h, v, GREY)
            draw(ax, d, h, v, None)
            ax.plot(ball[h], ball[v], "o", color="black", ms=4)
            wide = -1.2, (6.4 if col == 0 else 2.9)
            ax.set_xlim(*wide)
            ax.set_ylim(*((-1.6, 1.6) if row == 2 else (-0.2, 2.0)))
            ax.set_aspect("equal")
            ax.set_xticks([])
            ax.set_yticks([])
            if row == 2:
                ax.set_title(f"{label}\n{when:+.1f}s", fontsize=9)
            if col == 0:
                ax.set_ylabel("from above" if row == 2 else "from the side", fontsize=9)
    fig.suptitle(f"One engagement ({MATCH_NAMES[r['match_id']]}, {r['event_id']}) split into its phases. Dotted lines: the 2m, "
                 "1m, and 0.35m the rules use. Below, the players at five moments,\nthe first at a smaller scale: defender "
                 f"coloured (left side blue, right side orange), carrier grey, ball black. {CREDIT}", fontsize=9)
    fig.savefig(FIG_DIR / "fig1-phases.png", dpi=DPI)
    plt.close(fig)


def schematic_figure() -> None:
    """The six approach categories drawn from above, without data."""
    fig, axes = plt.subplots(2, 3, figsize=(11, 7), layout="constrained")
    blue = PHASE_COLOURS["approach"]
    for ax, t in zip(axes.flat, APPROACH_TYPES):
        for edge in (60, -60, 120, -120):
            a = np.radians(edge)
            ax.plot([0.6 * np.cos(a), 3 * np.cos(a)], [0.6 * np.sin(a), 3 * np.sin(a)], color="#d9d7d2", lw=1, ls="--", zorder=0)
        ax.annotate("", xy=(1.2, 0), xytext=(0, 0), arrowprops={"arrowstyle": "-|>", "color": GREY, "lw": 3})
        ax.plot(0, 0, "o", color=GREY, ms=16)
        ax.text(0, -0.5, "carrier", ha="center", va="center", fontsize=9, color="#6b6a66")
        bearing, heading = SCHEMATIC[t]
        b, h = np.radians(bearing), np.radians(heading)
        x, y = 2.2 * np.cos(b), 2.2 * np.sin(b)
        ax.annotate("", xy=(x + 1.1 * np.cos(h), y + 1.1 * np.sin(h)), xytext=(x, y),
                    arrowprops={"arrowstyle": "-|>", "color": blue, "lw": 3})
        ax.plot(x, y, "o", color=blue, ms=16)
        ax.text(x, y + 0.5, "defender", ha="center", va="center", fontsize=9, color=blue)
        ax.set_xlim(-3.5, 3.5)
        ax.set_ylim(-1.6, 3.1)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(APPROACH_WORDS[t], fontsize=9)
    fig.suptitle("The six approach categories, from above, with the carrier running to the right. Arrows: each player's running "
                 "direction.\nDashed lines: 60° and 120° from the carrier's, which divide in front of, beside, and behind.", fontsize=9)
    fig.savefig(FIG_DIR / "fig2-approach-categories.png", dpi=DPI)
    plt.close(fig)


def approach_figure(examples: dict[str, dict], loaded: dict) -> None:
    """A real example of each approach category, from above, all at one scale."""
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    labelled = set()
    for ax, t in zip(axes.flat, APPROACH_TYPES):
        r = examples[t]
        _, e, timeline = loaded[(r["match_id"], r["event_id"])]
        s = timeline["t_s"].to_numpy()
        hips_c = e.carrier.points[:, J["midHip"], :2]
        approach = (s >= r["approach_start"]) & (s <= r["approach_end"])
        v = running_velocity(hips_c)[approach]
        v = v[~np.isnan(v).any(axis=1)]
        unit = (v / np.linalg.norm(v, axis=1, keepdims=True)).mean(axis=0)
        heading = float(np.arctan2(unit[1], unit[0]))
        start, end = (int(np.argmin(np.abs(s - r[m]))) for m in ("approach_start", "approach_end"))
        stop = r["challenge_end"] if r["challenge"] else min(r["engagement_end"], r["approach_end"] + 1.0)
        shown = (s >= r["approach_start"]) & (s <= stop)
        d, c = (turned(p, hips_c[end], heading) for p in (e.defender.points, e.carrier.points))
        flip = -1 if d[start, J["midHip"], 1] < 0 else 1  # the defender always drawn on the carrier's left
        d[..., 1] *= flip
        c[..., 1] *= flip
        spans = (("approach", approach),
                 ("hold", (s >= r["approach_end"]) & (s <= (r["challenge_start"] if r["challenge"] else stop))),
                 ("challenge", (s >= (r["challenge_start"] if r["challenge"] else np.inf)) & (s <= stop)))
        ax.plot(c[shown, J["midHip"], 0], c[shown, J["midHip"], 1], color=GREY, lw=2,
                label=None if "c" in labelled else "carrier's path")
        labelled.add("c")
        for name, mask in spans:
            if mask.any():
                ax.plot(d[mask, J["midHip"], 0], d[mask, J["midHip"], 1], color=PHASE_COLOURS[name], lw=2.6,
                        label=None if name in labelled else f"defender's path, {name}")
                labelled.add(name)
        arrow(ax, d[approach, J["midHip"], :2], 0.5, PHASE_COLOURS["approach"])
        arrow(ax, c[approach, J["midHip"], :2], 0.5, GREY)
        last = [(name, mask) for name, mask in spans if mask.any()][-1]
        arrow(ax, d[last[1], J["midHip"], :2], 1.0, PHASE_COLOURS[last[0]])
        arrow(ax, c[shown & (s >= r["approach_end"]), J["midHip"], :2], 1.0, GREY)
        for i, face in ((start, "white"), (end, None)):
            for body, colour in ((c, GREY), (d, PHASE_COLOURS["approach"])):
                ax.plot(*body[i, J["midHip"], :2], "o", ms=8, mec=colour, mew=2, color=face or colour)
        ax.set_xlim(-10.5, 9.5)
        ax.set_ylim(-3, 7)
        ax.set_aspect("equal")
        ax.set_xlabel("metres", fontsize=8)
        ax.grid(color="#e4e3df", lw=0.5)
        ax.set_title(f"{APPROACH_WORDS[t]}\n{MATCH_NAMES[r['match_id']]}, {r['event_id']}, "
                     f"approach of {r['approach_end'] - r['approach_start']:.1f}s", fontsize=10)
    fig.legend(fontsize=9, loc="outside lower center", ncols=4)
    fig.suptitle("A typical approach in each category, from above, with the carrier running to the right and the defender "
                 "starting on the carrier's left.\nOpen circles: the players' hips at the start of the approach. Filled circles: at the start of "
                 f"the hold. Arrowheads: the direction of movement. {CREDIT}", fontsize=10)
    fig.savefig(FIG_DIR / "fig3-approach-examples.png", dpi=DPI)
    plt.close(fig)


def challenge_figure(examples: dict[str, dict], loaded: dict) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(13, 8), layout="constrained", height_ratios=[1.2, 1])
    for col, t in enumerate(CHALLENGE_TYPES):
        r = examples[t]
        _, e, timeline = loaded[(r["match_id"], r["event_id"])]
        s = timeline["t_s"].to_numpy()
        gap = timeline["leg_to_carrier_feet_m"].fill_null(np.nan).to_numpy().astype(float)
        window = (s >= r["challenge_start"]) & (s <= r["challenge_end"])
        at = int(np.nanargmin(np.where(window, gap, np.nan)))
        d, c, _, angle = challenge_frame(e.defender.points, e.carrier.points, at)
        for row, (h, v) in enumerate(((0, 1), (0, 2))):
            ax = axes[row, col]
            draw(ax, c[at], h, v, GREY, lw=1.8)
            draw(ax, d[at], h, v, None, lw=1.8)
            ax.set_xlim(-1.4, 1.6)
            ax.set_ylim(*((-1.5, 1.0) if row == 0 else (-0.2, 1.9)))
            ax.set_aspect("equal")
            ax.grid(color="#e4e3df", lw=0.5)
            ax.set_xlabel("m in the defender's facing direction", fontsize=8)
            ax.set_ylabel("m to the defender's left" if row == 0 else "height (m, relative)", fontsize=8)
        axes[0, col].set_title(f"{CHALLENGE_WORDS[t]}\n{MATCH_NAMES[r['match_id']]}, {r['event_id']}, at {angle:.0f}°", fontsize=9)
    axes[0, 0].text(0.02, 0.98, "from above", transform=axes[0, 0].transAxes, va="top", fontsize=8)
    axes[1, 0].text(0.02, 0.98, "from the side", transform=axes[1, 0].transAxes, va="top", fontsize=8)
    fig.suptitle("A typical challenge in each category, at the frame the defender's leg is closest to the carrier's feet. The "
                 "defender faces right,\nand the picture is mirrored where needed so the carrier is on the defender's right. "
                 f"Defender coloured (left side blue, right side orange), carrier grey.\n{CREDIT}", fontsize=9)
    fig.savefig(FIG_DIR / "fig4-challenge-examples.png", dpi=DPI)
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    phases = pl.read_parquet(PHASES).with_columns(pl.col("match_id").cast(pl.Int64))
    candidates = choose(phases)
    loaded = load(candidates)
    examples = {name: next(r for r in rows if complete(r, loaded[(r["match_id"], r["event_id"])]))
                for name, rows in candidates.items()}
    for name, r in examples.items():
        print(f"{name}: {r['match_id']} {r['event_id']} spell {r['spell']}, {r['approach_type']}, "
              f"{r['hold_type']}, {r['challenge_type']}, bearing {r['bearing_deg']:.0f}, crossing {r['crossing_deg']:.0f}")
    phases_figure(examples["phases"], loaded[(examples["phases"]["match_id"], examples["phases"]["event_id"])])
    schematic_figure()
    approach_figure(examples, loaded)
    challenge_figure(examples, loaded)
    print(f"figures in {FIG_DIR}")


if __name__ == "__main__":
    main()
