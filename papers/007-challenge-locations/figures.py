"""Analysis script 3: paper 007's figures and tables.

Reads script 1's `locations.parquet` and `defending_players.parquet`, and script 2's
`block_candidates.parquet`, keeping `goalside.block`'s "simple" block (the defensive and front
lines and the sides each halfway between the two outermost players, and the midpoint
between the defensive and front lines, built from the nine outfield players other than
the engaging defender). Every position is
the defender's at the end of the approach, with the defending team's own goal on the left.

Writes the figures to `figures/` and the tables to `outputs/tables/`:

- `fig1-approach-types-drawn.png`: a drawing of the six approach types, without data;
- `fig2-block-example.png`: how a block is drawn, on one encounter;
- `fig3-pitch.png`: challenges over the encounters, above a table giving each pitch zone's
  share of all encounters and the share of its encounters with a challenge;
- `fig4-block.png`: as Fig 3, against the block, scaled onto a reference pitch;
- `fig5-distance.png`: encounters and challenges by metres outside the outline of the block;
- `fig6-approach-types.png`: encounters and challenges per approach type;
- `fig7-block-approach-types.png`: the block view per approach type, each on its own median block;
- `fig8-wide-thirds.png`: the encounters in each wide third, on the pitch and on that third's own block;
- `*.csv`: the counts behind them.

    uv run python figures.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Arc, Circle, Rectangle  # noqa: E402

from scipy.spatial import ConvexHull  # noqa: E402

import figure_style as style  # noqa: E402
from goalside.block import PITCH_HALF_LENGTH as L, PITCH_HALF_WIDTH as W, team_block, zone  # noqa: E402

from block import ACROSS, ALONG  # noqa: E402
from locations import KEYS  # noqa: E402

OUT = Path(__file__).parent / "outputs"
TABLES = OUT / "tables"
FIGURES = Path(__file__).parent / "figures"
CHOSEN = "simple"
APPROACHES = ("alongside", "chasing from behind", "cutting across from the side", "stepping in from the front",
              "backing off in front", "head-on")
# For Fig 1, as in paper 006: what each type means, then where the defender is and which way they run, in degrees
# anticlockwise from the carrier's running direction.
DRAWN = {"chasing from behind": ("the defender is behind\nthe carrier", 180, 0),
         "alongside": ("beside the carrier, both\nrunning the same way", 90, -15),
         "cutting across from the side": ("beside the carrier, running\nacross or towards them", 90, -90),
         "backing off in front": ("in front of the carrier, both\nmoving the same way", 0, 0),
         "stepping in from the front": ("in front of the carrier,\nmoving across their path", 40, -90),
         "head-on": ("in front of the carrier, the two\nrunning at each other", 0, 180)}
ENCOUNTER, CHALLENGE = "#9c9c9c", "#257de0"  # neutral, and the reference palette's first categorical slot
MIN_RATE = 20  # a zone with fewer encounters than this shows its challenge share unshaded, in grey
# The tables' shading for the two shares, light tints of the map's dot colours so dark text stays readable.
SHADES = {3: LinearSegmentedColormap.from_list("encounters", ["#ffffff", "#bdbdbd"]),
          5: LinearSegmentedColormap.from_list("challenges", ["#ffffff", "#84b9f3"])}
SHADE_WIDTH, SHADE_PAD = 0.11, 0.012  # a shaded cell's width, and the text's inset from its right edge
DISTANCE_BANDS = (1e-9, 2, 4, 6, 8, 10)  # metres outside the outline; below the first is inside it
THIRDS = (-L, -L / 3, L / 3, L)
CHANNELS = (-W, -W / 3, W / 3, W)
THIRD_NAMES = ("defending third", "middle third", "attacking third")
CHANNEL_NAMES = ("defending team's right", "centre", "defending team's left")


def pitch(ax) -> None:
    """Pitch markings for a 105 x 68 m pitch centred on the origin, defending goal on the left."""
    marking = dict(fill=False, color=style.MARKING, lw=1)
    ax.add_patch(Rectangle((-L, -W), 2 * L, 2 * W, **marking))
    ax.plot([0, 0], [-W, W], color=style.MARKING, lw=1)
    ax.add_patch(Circle((0, 0), 9.15, **marking))
    for side in (-1, 1):
        box_x = side * L - (16.5 if side > 0 else 0)
        ax.add_patch(Rectangle((box_x, -20.16), 16.5, 40.32, **marking))
        ax.add_patch(Rectangle((side * L - (5.5 if side > 0 else 0), -9.16), 5.5, 18.32, **marking))
        ax.add_patch(Arc((side * (L - 11), 0), 18.3, 18.3, theta1=127 if side > 0 else -53,
                         theta2=233 if side > 0 else 53, color=style.MARKING, lw=1))
    ax.set(xlim=(-L - 1, L + 1), ylim=(-W - 1, W + 1))
    ax.set_aspect("equal")
    ax.axis("off")


def scatter(ax, frame: pl.DataFrame, x: str, y: str, size: float = 18) -> None:
    rest = frame.filter(~pl.col("challenge"))
    ax.scatter(rest[x], rest[y], s=size, color=ENCOUNTER, alpha=0.55, linewidths=0)
    hit = frame.filter(pl.col("challenge"))
    ax.scatter(hit[x], hit[y], s=size * 1.4, color=CHALLENGE, edgecolors="white", linewidths=0.6, zorder=3)


def finish(fig, path: Path, title: str, handles: list | None = None, table=None) -> None:
    """Add the title, the legend and the credit, and save the figure if it passes the readability check.

    `table`, if given, fills a table axes once the layout has fixed its size, since the table
    is laid out in inches; the layout is frozen first so the table's text cannot move the axes.
    """
    fig.suptitle(title, x=0.01, ha="left")
    if handles is None:
        handles = [Line2D([], [], marker="o", ls="", color=ENCOUNTER, label="encounter without a challenge"),
                   Line2D([], [], marker="o", ls="", color=CHALLENGE, label="encounter with a challenge")]
    height = fig.get_figheight()
    credit, rows = 0.3 / height, -(-len(handles) // 2)  # the credit's line, and the legend's rows above it
    if handles:
        fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, credit), ncols=2, frameon=False)
    fig.text(0.99, 0.08 / height, style.CREDIT, ha="right", va="bottom", fontsize=style.SMALL, color=style.SECONDARY)
    reserved = credit + (0.3 * rows + 0.1) / height
    fig.get_layout_engine().set(rect=(0, reserved, 1, 1 - reserved))
    if table is not None:
        fig.canvas.draw()
        fig.set_layout_engine("none")
        table()
    style.save(fig, path)


def zone_index(values: np.ndarray, edges: tuple) -> np.ndarray:
    return np.clip(np.searchsorted(edges, values, side="right") - 1, 0, len(edges) - 2)


def pitch_zones(frame: pl.DataFrame) -> pl.DataFrame:
    return frame.with_columns(third=pl.Series(zone_index(frame["defender_x"].to_numpy(), THIRDS)),
                              channel=pl.Series(zone_index(frame["defender_y"].to_numpy(), CHANNELS)))


def zone_counts(frame: pl.DataFrame, rows: str, cols: str) -> pl.DataFrame:
    return frame.group_by(rows, cols).agg(pl.len().alias("encounters"), pl.col("challenge").sum().alias("challenges"))


def goal_label(ax) -> None:
    ax.text(-L, -W - 1.5, "\u2190 defending team's goal", va="top", fontsize=style.SMALL, color=style.SECONDARY)


TABLE_ROW_IN, TABLE_HEADER_IN, TABLE_NOTE_IN = 0.27, 0.55, 0.5
# Each column's right edge (left edge for the two zone columns), as a fraction of the table's width.
TABLE_COLUMNS = (("along", 0.0, "left"), ("across", 0.36, "left"), ("Encounters", 0.58, "right"),
                 ("Share of all\nencounters", 0.72, "right"), ("Challenges", 0.86, "right"),
                 ("Share with a\nchallenge", 1.0, "right"))


def table_height(rows: int) -> float:
    return TABLE_HEADER_IN + rows * TABLE_ROW_IN + TABLE_NOTE_IN


def zone_table(ax, encounters: np.ndarray, challenges: np.ndarray, along: list[str], across: list[str],
               headings: tuple[str, str], note: str) -> None:
    """A row per zone: its encounters, their share of all encounters, its challenges and their share of its encounters.

    Rows run along the pitch from the defending team's goal, and across it within each step
    along. The share of all encounters is shaded grey and the share with a challenge blue, as
    the map's dots are, darker for a larger share; a challenge share from fewer than `MIN_RATE`
    encounters is left unshaded and grey.
    """
    total, height = encounters.sum(), ax.get_position().height * ax.figure.get_figheight()
    with np.errstate(invalid="ignore", divide="ignore"):
        shares = {3: encounters / total, 5: np.where(encounters >= MIN_RATE, challenges / encounters, np.nan)}
    tops = {k: np.nanmax(v) for k, v in shares.items()}
    ax.set(xlim=(0, 1), ylim=(height, 0))
    ax.axis("off")
    for (name, x, align), heading in zip(TABLE_COLUMNS, (*headings, *(c[0] for c in TABLE_COLUMNS[2:]))):
        inset = SHADE_PAD if name in (c[0] for k, c in enumerate(TABLE_COLUMNS) if k in SHADES) else 0
        ax.text(x - inset, TABLE_HEADER_IN - 0.08, heading, ha=align, va="bottom", fontsize=style.SMALL,
                color=style.SECONDARY)
    ax.plot([0, 1], [TABLE_HEADER_IN, TABLE_HEADER_IN], color=style.SECONDARY, lw=0.8)
    y = TABLE_HEADER_IN
    for i, along_name in enumerate(along):
        if i:
            ax.plot([0, 1], [y, y], color=style.MARKING, lw=0.8)
        for j, across_name in enumerate(across):
            n, hits = encounters[i, j], challenges[i, j]
            middle = y + TABLE_ROW_IN / 2
            cells = (along_name if j == 0 else "", across_name, f"{n}", f"{100 * n / total:.0f}%", f"{hits}",
                     f"{100 * hits / n:.0f}%" if n else "\u2013")
            for k, ((_, x, align), cell) in enumerate(zip(TABLE_COLUMNS, cells)):
                inset = 0
                if k in SHADES:
                    inset, value = SHADE_PAD, shares[k][i, j]
                    if not np.isnan(value):
                        ax.add_patch(Rectangle((x - SHADE_WIDTH, y + 0.02), SHADE_WIDTH, TABLE_ROW_IN - 0.04, lw=0,
                                               facecolor=SHADES[k](value / tops[k])))
                ax.text(x - inset, middle, cell, ha=align, va="center", fontsize=style.BODY, color=style.INK)
            if 0 < n < MIN_RATE:
                ax.texts[-1].set_color(style.SECONDARY)
            y += TABLE_ROW_IN
    ax.plot([0, 1], [y, y], color=style.SECONDARY, lw=0.8)
    ax.text(0, y + 0.1, f"{note}\nUnshaded grey: a share from fewer than {MIN_RATE} encounters.", va="top",
            fontsize=style.SMALL, color=style.SECONDARY)


def example(located: pl.DataFrame, team: pl.DataFrame) -> dict:
    """The encounter Fig 2 shows: the most typical of those outside the outline.

    Among encounters whose ten outfield players are all detected and whose defender is outside the
    outline of the other nine, the one whose distance outside it is nearest the median.
    """
    seen = team.filter(pl.col("role") != "GK").group_by(KEYS).agg(pl.col("is_detected").all().alias("seen")).filter("seen")
    outside = located.filter(pl.col("outside_m") > 0)
    middle = outside["outside_m"].median()
    return outside.join(seen, on=KEYS, how="semi").sort((pl.col("outside_m") - middle).abs(), *KEYS).row(0, named=True)


def fig_example(enc: dict, team: pl.DataFrame, path: Path) -> None:
    """One encounter's block: the nine teammates, the outline around them, the two lines and the midpoint, and the sides."""
    group = team.filter(pl.all_horizontal(pl.col(k) == enc[k] for k in KEYS) & (pl.col("role") != "GK")
                        & (pl.col("player_id") != enc["player_id"]))
    points = group.select("x", "y").to_numpy().astype(float)
    block = team_block(points)
    z = zone(enc["defender_x"], enc["defender_y"], block)
    fig, ax = plt.subplots(figsize=(style.WIDTH_IN, 6.7), layout="constrained")
    pitch(ax)
    goal_label(ax)
    corners = points[ConvexHull(points).vertices]
    ax.fill(corners[:, 0], corners[:, 1], color="#ececea", zorder=0)
    draw_block(ax, block.lines, block.sides)
    ax.scatter(points[:, 0], points[:, 1], s=70, color=ENCOUNTER, zorder=3)
    ax.scatter([enc["defender_x"]], [enc["defender_y"]], s=90, color=CHALLENGE, zorder=4)
    ax.scatter([enc["carrier_x"]], [enc["carrier_y"]], s=70, color=style.INK, marker="X", zorder=4)
    print(f"Fig 2: match {enc['match_id']}, {enc['event_id']}, {enc['approach_type']}, {enc['outside_m']:.1f} m outside; "
          f"zone {ALONG[z.along]}, {ACROSS[z.across]}; lines {np.round(block.lines, 1)}, sides {np.round(block.sides, 1)}")
    finish(fig, path, "How a block is drawn", [
        Line2D([], [], marker="o", ls="", ms=8, color=CHALLENGE, label="defender in the encounter"),
        Line2D([], [], marker="X", ls="", ms=8, color=style.INK, label="carrier"),
        Line2D([], [], marker="o", ls="", ms=8, color=ENCOUNTER, label="the other nine outfield players"),
        Rectangle((0, 0), 1, 1, color="#ececea", label="outline around the nine"),
        Line2D([], [], color=style.SECONDARY, lw=1.4, label="defensive and front lines"),
        Line2D([], [], color=style.SECONDARY, lw=1.4, ls=":", label="midpoint of the block"),
        Line2D([], [], color=style.SECONDARY, lw=1.2, ls="--", label="the block's sides")])


def fig_distance(located: pl.DataFrame, path: Path) -> None:
    """Encounters inside the outline, and in bands of distance outside it, with the ones with a challenge in blue."""
    band = np.digitize(located["outside_m"].to_numpy(), DISTANCE_BANDS)
    labels = ["inside", *(f"{low:.0f}\u2013{high:.0f}" for low, high in zip((0, *DISTANCE_BANDS[1:]), DISTANCE_BANDS[1:])),
              f"over {DISTANCE_BANDS[-1]:.0f}"]
    total = np.bincount(band, minlength=len(labels))
    hits = np.bincount(band[located["challenge"].to_numpy()], minlength=len(labels))
    fig, ax = plt.subplots(figsize=(style.WIDTH_IN, 5.0), layout="constrained")
    spots = np.arange(len(labels))
    ax.bar(spots, hits, width=0.75, color=CHALLENGE)
    ax.bar(spots, total - hits, bottom=hits, width=0.75, color="#c4c4c4")
    for spot, n in zip(spots, total):
        ax.text(spot, n + 4, f"{n}", ha="center", va="bottom", color=style.INK)
    ax.set(xticks=spots, xticklabels=labels, ylim=(0, 270), yticks=range(0, 251, 50), xlabel="distance outside the outline (m)", ylabel="encounters")
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", length=0)
    finish(fig, path, "How far outside the block's outline the defender is",
           [Rectangle((0, 0), 1, 1, color="#c4c4c4", label="encounter without a challenge"),
            Rectangle((0, 0), 1, 1, color=CHALLENGE, label="encounter with a challenge")])


def fig_zones(located: pl.DataFrame, path: Path, title: str, x: str, y: str, draw, zones: tuple[str, str],
              along: list[str], across: list[str], headings: tuple[str, str], note: str, map_in: float) -> None:
    """A map of encounters and challenges above a table of the zones."""
    encounters, challenges = (np.zeros((len(along), len(across)), dtype=int) for _ in range(2))
    for i, j, n, hits in zone_counts(located, *zones).iter_rows():
        encounters[i, j], challenges[i, j] = n, hits
    table_in = table_height(encounters.size)
    fig = plt.figure(figsize=(style.WIDTH_IN, map_in + table_in + 1.3), layout="constrained")
    grid = fig.add_gridspec(2, 1, height_ratios=[map_in, table_in])
    ax = fig.add_subplot(grid[0])
    draw(ax)
    goal_label(ax)
    scatter(ax, located, x, y)
    table = fig.add_subplot(grid[1])
    finish(fig, path, title, table=lambda: zone_table(table, encounters, challenges, along, across, headings, note))


def draw_thirds(ax) -> None:
    pitch(ax)
    for v in THIRDS[1:-1]:
        ax.plot([v, v], [-W, W], color=style.MARKING, ls="--", lw=1)
    for v in CHANNELS[1:-1]:
        ax.plot([-L, L], [v, v], color=style.MARKING, ls="--", lw=1)


def fig_by_approach(located: pl.DataFrame, path: Path, x: str, y: str, draw, title: str, extra: tuple = ()) -> None:
    """One panel per approach type; `draw(ax, part)` draws the panel's pitch and returns the part to plot."""
    fig, axes = plt.subplots(3, 2, figsize=(style.WIDTH_IN, 10.0), layout="constrained")
    for ax, approach in zip(axes.flat, APPROACHES):
        part = draw(ax, located.filter(pl.col("approach_type") == approach))
        scatter(ax, part, x, y, size=16)
        ax.set_title(f"{approach[0].upper()}{approach[1:]}\n{int(part['challenge'].sum())} of {part.height} with a challenge")
    handles = [Line2D([], [], marker="o", ls="", color=ENCOUNTER, label="encounter without a challenge"),
               Line2D([], [], marker="o", ls="", color=CHALLENGE, label="encounter with a challenge"), *extra]
    finish(fig, path, title, handles)


def block_reference(block: pl.DataFrame) -> tuple[np.ndarray, tuple[float, float]]:
    """The reference pitch's lines and sides: the medians over encounters, as script 2 scaled them."""
    m = block.select(pl.col("defence_line", "midfield_line", "front_line", "right_side", "left_side").median()).row(0)
    return np.array(m[:3]), (m[3], m[4])


def draw_block(ax, lines: np.ndarray, sides: tuple[float, float], labels: bool = True) -> None:
    for line, label in zip(lines, ("defensive\nline", "midpoint", "front\nline")):
        ax.plot([line, line], [-W, W], color=style.SECONDARY, lw=1.4, ls=":" if label == "midpoint" else "-")
        if labels:
            ax.text(line, W + 1, label, ha="center", va="bottom", fontsize=style.SMALL, color=style.SECONDARY)
    for side in sides:
        ax.plot([-L, L], [side, side], color=style.SECONDARY, ls="--", lw=1.2)


def block_drawer(lines: np.ndarray, sides: tuple[float, float]):
    def draw(ax) -> None:
        pitch(ax)
        draw_block(ax, lines, sides)
    return draw


def markers(lines: np.ndarray, sides: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """The points `block.scaled` maps between: the goal lines, the two lines and the midpoint, the touchlines and the two sides."""
    return np.r_[-L, lines, L], np.r_[-W, sides, W]


def type_block_drawer(lines: np.ndarray, sides: tuple[float, float]):
    """Draw a panel on its own approach type's median block.

    Positions scaled onto the overall block are moved onto the type's by matching the two sets of
    markers piece by piece, which gives the point `block.scaled` would give from the encounter's
    own block, since that is linear between neighbouring markers.
    """
    along, across = markers(lines, sides)

    def draw(ax, part: pl.DataFrame) -> pl.DataFrame:
        type_lines, type_sides = block_reference(part)
        type_along, type_across = markers(type_lines, type_sides)
        pitch(ax)
        draw_block(ax, type_lines, type_sides, labels=False)
        return part.with_columns(scaled_x=pl.Series(np.interp(part["scaled_x"].to_numpy(), along, type_along)),
                                 scaled_y=pl.Series(np.interp(part["scaled_y"].to_numpy(), across, type_across)))
    return draw


def tables(located: pl.DataFrame) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    zoned = pitch_zones(located)
    (zone_counts(zoned, "third", "channel")
     .with_columns(pl.col("third").map_elements(lambda i: THIRD_NAMES[i], return_dtype=pl.String),
                   pl.col("channel").map_elements(lambda i: CHANNEL_NAMES[i], return_dtype=pl.String),
                   (pl.col("challenges") / pl.col("encounters")).round(3).alias("challenge_share"))
     .sort("third", "channel").write_csv(TABLES / "pitch_zones.csv"))
    (zoned.group_by(pl.col("approach_type").fill_null("no approach"), "third")
     .agg(pl.len().alias("encounters"), pl.col("challenge").sum().alias("challenges"))
     .with_columns(pl.col("third").map_elements(lambda i: THIRD_NAMES[i], return_dtype=pl.String))
     .sort("approach_type", "third").write_csv(TABLES / "approach_types_by_third.csv"))
    (zoned.group_by("match_id").agg(
        pl.len().alias("encounters"), pl.col("challenge").sum().alias("challenges"),
        *[(pl.col("third") == i).sum().alias(name) for i, name in enumerate(THIRD_NAMES)],
        (pl.col("channel") != 1).sum().alias("outer thirds"),
        *[(pl.col("along") == i).sum().alias(name) for i, name in enumerate(ALONG)],
        (pl.col("across") == 1).sum().alias("inside the width"),
        ((pl.col("across") == 1) & (pl.col("channel") != 1)).sum().alias("outer thirds and inside the width"))
     .sort("match_id").write_csv(TABLES / "by_match.csv"))
    block_zones = (zone_counts(located, "along", "across")
                   .with_columns(pl.col("along").map_elements(lambda i: ALONG[i], return_dtype=pl.String),
                                 pl.col("across").map_elements(lambda i: ACROSS[i], return_dtype=pl.String))
                   .sort("along", "across"))
    block_zones.write_csv(TABLES / "block_zones.csv")
    (located.group_by(pl.col("approach_type").fill_null("no approach"), "along", "across")
     .agg(pl.len().alias("encounters"), pl.col("challenge").sum().alias("challenges"))
     .with_columns(pl.col("along").map_elements(lambda i: ALONG[i], return_dtype=pl.String),
                   pl.col("across").map_elements(lambda i: ACROSS[i], return_dtype=pl.String))
     .sort("approach_type", "along", "across").write_csv(TABLES / "block_zones_by_approach.csv"))
    outer, wide = pl.col("defender_y").abs() > W / 3, pl.col("across") != 1
    near = pl.when(pl.col("defender_y") > 0).then(W - pl.col("left_side")).otherwise(W + pl.col("right_side"))
    far = pl.when(pl.col("defender_y") > 0).then(W + pl.col("right_side")).otherwise(W - pl.col("left_side"))
    shape = [pl.len().alias("encounters"), pl.col("challenge").sum().alias("challenges"),
             (pl.col("defender_x") + L).median().round(1).alias("defender from own goal line, median (m)"),
             (100 * (pl.col("defender_x") < -L / 3).mean()).round(1).alias("defending third (%)"),
             (100 * outer.mean()).round(1).alias("outer thirds (%)"),
             (pl.col("defence_line") + L).median().round(1).alias("defensive line from own goal line, median (m)"),
             (100 * (~wide).mean()).round(1).alias("inside the block's width (%)"),
             (100 * (pl.col("outside_m") == 0).mean()).round(1).alias("inside the outline (%)"),
             pl.col("outside_m").quantile(0.75).round(1).alias("metres outside, 75th percentile"),
             pl.col("deepest_of_all").sum().alias("no teammate behind"), pl.col("furthest_of_all").sum().alias("no teammate ahead"),
             (pl.col("widest_of_all") & outer).sum().alias("outer thirds: no teammate further out"),
             *[(pl.col("along") == i).sum().alias(name) for i, name in enumerate(ALONG)],
             (~wide & pl.col("along").is_in([1, 2])).sum().alias("between the outer lines and inside the width"),
             (wide & outer).sum().alias("wide and outer thirds"),
             (pl.col("left_side") - pl.col("right_side")).median().round(1).alias("width, median (m)"),
             near.filter(outer).median().round(1).alias("outer thirds: near side to its touchline, median (m)"),
             far.filter(outer).median().round(1).alias("outer thirds: far side to its touchline, median (m)"),
             (far > near).filter(outer).mean().round(3).alias("outer thirds: block shifted towards the encounter")]
    everyone = located.with_columns(pl.lit("all encounters").alias("group"))
    pl.concat([part.group_by("group").agg(shape) for part in (
        everyone, located.with_columns(pl.col("approach_type").fill_null("no type").alias("group")),
        located.with_columns(pl.format("match {}", "match_id").alias("group")),
        located.with_columns(pl.format("team {}", "team_id").alias("group")),
        located.with_columns(pl.when("challenge").then(pl.lit("with a challenge")).otherwise(pl.lit("without a challenge")).alias("group")))]
    ).sort("group").write_csv(TABLES / "against_the_block.csv")
    (located.drop_nulls("approach_type").group_by("approach_type", "team_id")
     .agg(pl.len().alias("encounters"), (pl.col("defence_line") + L).median().round(1).alias("defensive line from own goal line, median (m)"))
     .sort("approach_type", "team_id").write_csv(TABLES / "approach_types_by_team.csv"))
    gaps = []
    for label, part in (("all encounters", located), ("challenges", located.filter("challenge"))):
        q = part["line_gap_m"].quantile
        gaps.append({"set": label, "n": part.height, **{f"p{p}": round(q(p / 100), 2) for p in (10, 25, 50, 75, 90)}})
    pl.DataFrame(gaps).write_csv(TABLES / "line_gap_m.csv")


def detection(located: pl.DataFrame, team: pl.DataFrame) -> None:
    """How often the camera saw the nine teammates, and the players who set the block's edges, and what changes when it saw most of them."""
    mates = (team.filter(pl.col("role") != "GK").join(located.select(*KEYS, "defender_x", "defender_y", pl.col("player_id").alias("defender")), on=KEYS)
             .filter(pl.col("player_id") != pl.col("defender"))
             .with_columns(metres=((pl.col("x") - pl.col("defender_x")) ** 2 + (pl.col("y") - pl.col("defender_y")) ** 2).sqrt(),
                           towards=pl.col("y") * pl.col("defender_y").sign()))
    edge = mates.group_by(KEYS).agg(pl.col("is_detected").sort_by("towards").last().alias("near"),
                                    pl.col("is_detected").sort_by("towards").first().alias("far"),
                                    pl.col("is_detected").sort_by("x").first().alias("deepest"), pl.col("is_detected").sum().alias("seen"))
    clear = located.join(edge, on=KEYS).filter(pl.col("seen") >= 8)
    rows = {"teammates detected (%)": 100 * mates["is_detected"].mean(),
            "detected teammates to the defender, median (m)": mates.filter("is_detected")["metres"].median(),
            "extrapolated teammates to the defender, median (m)": mates.filter(~pl.col("is_detected"))["metres"].median(),
            **{f"{name} player extrapolated (%)": 100 - 100 * edge[c].mean()
               for name, c in (("widest, near side", "near"), ("widest, far side", "far"), ("deepest", "deepest"))},
            "encounters with 8 or 9 of the nine detected": clear.height,
            "of those, inside the outline (%)": 100 * (clear["outside_m"] == 0).mean(),
            "of those, wide of the block (%)": 100 * (clear["across"] != 1).mean()}
    (pl.DataFrame({"measure": list(rows), "value": [round(float(v), 1) for v in rows.values()]}).write_csv(TABLES / "detection.csv"))


def fig_approaches_drawn(path: Path) -> None:
    """The six approach types drawn from above, redrawn from paper 006's figure at this paper's text sizes."""
    fig, axes = plt.subplots(2, 3, figsize=(style.WIDTH_IN, 6.4))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.82, bottom=0.09, wspace=0.04, hspace=0.42)
    for ax, (name, (words, bearing, heading)) in zip(axes.flat, DRAWN.items()):
        for edge in np.radians((60, -60, 120, -120)):
            ax.plot(np.array([0.6, 2.9]) * np.cos(edge), np.array([0.6, 2.9]) * np.sin(edge), color=style.MARKING, lw=1, ls="--", zorder=0)
        place_at, run = np.radians(bearing), np.radians(heading)
        x, y = 2.2 * np.cos(place_at), 2.2 * np.sin(place_at)
        for px, py, to, colour, label, label_y in ((0, 0, 0, style.INK, "carrier", -0.62), (x, y, run, CHALLENGE, "defender", y + 0.58)):
            ax.annotate("", xy=(px + 1.15 * np.cos(to), py + 1.15 * np.sin(to)), xytext=(px, py),
                        arrowprops={"arrowstyle": "-|>", "color": colour, "lw": 2.5, "mutation_scale": 14})
            ax.plot(px, py, "o", color=colour, ms=12)
            ax.text(px, label_y, label, ha="center", va="center", fontsize=style.SMALL, color=style.SECONDARY)
        ax.set(xlim=(-3.4, 3.4), ylim=(-1.5, 3.1), aspect="equal")
        ax.axis("off")
        ax.text(0.5, 1.24, name.capitalize(), transform=ax.transAxes, ha="center", va="bottom", fontsize=style.BODY, weight="bold")
        ax.text(0.5, 1.2, words, transform=ax.transAxes, ha="center", va="top", fontsize=style.SMALL)
    fig.suptitle("The six types of approach, from above", x=0.01, y=0.985, ha="left")
    fig.text(0.01, 0.015, "Arrows: each player's running direction. Dashed lines: 60° and 120° from the carrier's running\ndirection, "
             "which divide in front of, beside, and behind.", fontsize=style.SMALL, color=style.SECONDARY, va="bottom")
    style.save(fig, path)


def fig_wide_thirds(located: pl.DataFrame, lines: np.ndarray, sides: tuple[float, float], path: Path) -> None:
    """Each wide third's encounters on the pitch and on that third's typical block, with the counts in `wide_thirds.csv`."""
    thirds = {"Left third": pl.col("defender_y") > W / 3, "Right third": pl.col("defender_y") < -W / 3}
    own_block = type_block_drawer(lines, sides)
    fig, axes = plt.subplots(2, 2, figsize=(style.WIDTH_IN, 6.8), layout="constrained")
    rows = []
    for row, (name, rule) in zip(axes, thirds.items()):
        part = located.filter(rule)
        counts = f"{int(part['challenge'].sum())} of {part.height} with a challenge"
        draw_thirds(row[0])
        scatter(row[0], part, "defender_x", "defender_y", size=16)
        scatter(row[1], own_block(row[1], part), "scaled_x", "scaled_y", size=16)
        row[0].set_title(f"{name}, on the pitch\n{counts}")
        row[1].set_title(f"{name}, against the block\n{counts}")
        _, (right, left) = block_reference(part)
        rows.append({"third": name, "encounters": part.height, "challenges": int(part["challenge"].sum()),
                     "wide of the block (%)": round(100 * (part["across"] != 1).mean(), 1),
                     "typical right side, y (m)": round(right, 1), "typical left side, y (m)": round(left, 1)})
    pl.DataFrame(rows).write_csv(TABLES / "wide_thirds.csv")
    handles = [Line2D([], [], marker="o", ls="", color=ENCOUNTER, label="encounter without a challenge"),
               Line2D([], [], marker="o", ls="", color=CHALLENGE, label="encounter with a challenge"),
               Line2D([], [], color=style.SECONDARY, lw=1.4, label="defensive and front lines"),
               Line2D([], [], color=style.SECONDARY, lw=1.4, ls=":", label="midpoint of the block"),
               Line2D([], [], color=style.SECONDARY, lw=1.2, ls="--", label="the block's sides")]
    finish(fig, path, "Encounters in the two wide thirds", handles)


def definitions(located: pl.DataFrame) -> None:
    """The share of encounters in each zone of the block, by each of script 2's definitions of it."""
    table = (pl.read_parquet(OUT / "block_candidates.parquet").join(located.select(KEYS), on=KEYS)
             .group_by("candidate", maintain_order=True)
             .agg(*[(100 * (pl.col("along") == i).mean()).round(1).alias(f"{name} (%)") for i, name in enumerate(ALONG)],
                  (100 * (pl.col("across") != 1).mean()).round(1).alias("wide of the block (%)")))
    table.write_csv(TABLES / "block_definitions.csv")


def main() -> None:
    located = pl.read_parquet(OUT / "locations.parquet")
    block = (pl.read_parquet(OUT / "block_candidates.parquet").filter(pl.col("candidate") == CHOSEN)
             .select(*KEYS, "along", "across", "line_gap_m", "outside_m", "defence_line", "midfield_line", "front_line",
                     "right_side", "left_side", "scaled_x", "scaled_y"))
    located = located.join(block, on=KEYS, how="left", validate="1:1")
    ends = (pl.read_parquet(OUT / "defending_players.parquet").filter(pl.col("role") != "GK")
            .join(located.select(*KEYS, pl.col("player_id").alias("defender")), on=KEYS).filter(pl.col("player_id") != pl.col("defender"))
            .group_by(KEYS).agg(pl.col("x").min().alias("deepest_x"), pl.col("x").max().alias("furthest_x"),
                                pl.col("y").min().alias("right_y"), pl.col("y").max().alias("left_y")))
    located = located.join(ends, on=KEYS, validate="1:1").with_columns(
        deepest_of_all=pl.col("defender_x") < pl.col("deepest_x"), furthest_of_all=pl.col("defender_x") > pl.col("furthest_x"),
        widest_of_all=~pl.col("defender_y").is_between("right_y", "left_y"))
    lines, sides = block_reference(located)
    style.apply()
    FIGURES.mkdir(exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    team = pl.read_parquet(OUT / "defending_players.parquet")
    fig_approaches_drawn(FIGURES / "fig1-approach-types-drawn.png")
    fig_example(example(located, team), team, FIGURES / "fig2-block-example.png")
    fig_distance(located, FIGURES / "fig5-distance.png")
    sides_note = "Right and left are the defending team's, the bottom and top of the map."
    fig_zones(pitch_zones(located), FIGURES / "fig3-pitch.png", "Where encounters and challenges happen",
              "defender_x", "defender_y", draw_thirds, ("third", "channel"),
              ["Defending third", "Middle third", "Attacking third"], ["right", "centre", "left"],
              ("Third", "Channel"), sides_note, map_in=5.2)
    fig_by_approach(located, FIGURES / "fig6-approach-types.png", "defender_x", "defender_y", lambda ax, part: (pitch(ax), part)[1],
                    "Encounters and challenges by approach type")
    fig_zones(located, FIGURES / "fig4-block.png", "Where encounters and challenges happen against the block",
              "scaled_x", "scaled_y", block_drawer(lines, sides), ("along", "across"),
              ["Behind the defensive line", "Back half of the block", "Front half of the block", "In front of the front line"],
              ["wide right", "inside", "wide left"], ("Along the block", "Across it"), sides_note,
              map_in=5.7)
    fig_by_approach(located, FIGURES / "fig7-block-approach-types.png", "scaled_x", "scaled_y",
                    type_block_drawer(lines, sides), "Encounters against each approach type's block",
                    (Line2D([], [], color=style.SECONDARY, lw=1.4, label="defensive and front lines"),
                     Line2D([], [], color=style.SECONDARY, lw=1.4, ls=":", label="midpoint of the block"),
                     Line2D([], [], color=style.SECONDARY, lw=1.2, ls="--", label="the block's sides")))
    fig_wide_thirds(located, lines, sides, FIGURES / "fig8-wide-thirds.png")
    tables(located)
    detection(located, team)
    definitions(located)
    print(f"reference lines {np.round(lines, 1)}, sides {np.round(sides, 1)}")
    for name in ("pitch_zones", "block_zones", "line_gap_m"):
        print(f"\n{name}\n" + pl.read_csv(TABLES / f"{name}.csv").__repr__())


if __name__ == "__main__":
    main()
