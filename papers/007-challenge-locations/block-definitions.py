"""Analysis script 2: every encounter placed against its block, by four definitions of the block.

Each encounter is placed against its defending team's block (`block.place`), built from the outfield players
other than the engaging defender, so that the defender can be outside it. The four definitions are:

- "halfway", the paper's: the defensive and front lines each halfway between the two players at that end,
  the midpoint between them, and each side halfway between the two widest players on that side;
- "outermost players": the lines at the deepest and furthest forward players, the midpoint between them, and
  the sides at the widest players, which is the usual measure of a team's length and width;
- "groups by listed role": the nine split into defence, midfield, and attack by the roles in the team sheet,
  the lines at each unit's deepest player, and the sides at the widest players;
- "groups by position": the same, with the groups from where the players are standing.

Needs script 1's outputs. Writes `outputs/block_candidates.parquet`: one row per encounter and definition, with
the zone, the distance to the nearest line, the distance outside the outline, the lines, the sides, and the
position scaled onto that definition's typical block (its median lines and sides). Prints each definition's
typical block and how many encounters it puts in each zone.

    GOALSIDE_DATA_DIR=<data> uv run python block-definitions.py
"""

from pathlib import Path

import numpy as np
import polars as pl

from block import ALONG, ROLE_UNITS, outside_outline, place, scaled, units_by_position, units_by_role
from goalside.skillcorner.dynamic_events import scan_dynamic_events
from locations import KEYS, MATCH_IDS

OUT = Path(__file__).parent / "outputs"
#: Each definition's units, lines, and sides, in `block.place`'s terms.
DEFINITIONS = {"halfway": ("position", "pair", "pair"),
               "outermost players": ("position", "outer", "box"),
               "groups by listed role": ("role", "deepest", "box"),
               "groups by position": ("position", "deepest", "box")}


def usual_roles() -> dict[tuple[int, int], str]:
    """Each player's most common `player_position` per match in the Dynamic Events data, for substitutes."""
    rows = (scan_dynamic_events().filter(pl.col("match_id").is_in(MATCH_IDS))
            .select(pl.col("match_id").cast(pl.Int64), pl.col("player_id").cast(pl.Int64),
                    pl.col("player_position").cast(pl.String))
            .drop_nulls().collect()
            .group_by("match_id", "player_id").agg(pl.col("player_position").mode().first()))
    return {(m, p): r for m, p, r in rows.iter_rows()}


def outfield_sets(team: pl.DataFrame) -> dict[tuple, tuple[np.ndarray, list[str], np.ndarray]]:
    """Per encounter, the outfield players' (x, y), listed roles (substitutes by their usual role) and IDs."""
    usual = usual_roles()
    team = team.filter(pl.col("role") != "GK").with_columns(
        pl.struct("match_id", "player_id", "role").map_elements(
            lambda r: r["role"] if r["role"] in ROLE_UNITS else usual.get((r["match_id"], r["player_id"]), r["role"]),
            return_dtype=pl.String).alias("role"))
    return {key: (g.select("x", "y").to_numpy(), g["role"].to_list(), g["player_id"].to_numpy())
            for key, g in team.group_by(KEYS, maintain_order=True)}


def candidates(located: pl.DataFrame, sets: dict) -> pl.DataFrame:
    """Every encounter placed against its block by each definition, with its position on that definition's typical block."""
    rows, places = [], []
    for enc in located.iter_rows(named=True):
        key = tuple(enc[k] for k in KEYS)
        points, roles, ids = sets[key]
        others = ids != enc["player_id"]  # the block without the engaging defender
        points, roles = points[others], [r for r, keep in zip(roles, others) if keep]
        by = {"position": units_by_position(points[:, 0]), "role": units_by_role(roles)}
        outside = outside_outline(enc["defender_x"], enc["defender_y"], points)
        for candidate, (units, at, edge) in DEFINITIONS.items():
            p = place(enc["defender_x"], enc["defender_y"], points, by[units], at, edge)
            places.append(p)
            rows.append({**dict(zip(KEYS, key)), "candidate": candidate, "along": p.along, "across": p.across,
                         "line_gap_m": p.line_gap_m, "outside_m": outside,
                         "defence_line": p.lines[0], "midfield_line": p.lines[1], "front_line": p.lines[2],
                         "right_side": p.edges[0], "left_side": p.edges[1], "x": enc["defender_x"], "y": enc["defender_y"]})
    table = pl.DataFrame(rows)
    typical = {r["candidate"]: r for r in table.group_by("candidate").agg(
        pl.col("defence_line", "midfield_line", "front_line", "right_side", "left_side").median()).iter_rows(named=True)}
    moved = [scaled(r["x"], r["y"], p, np.array([typical[r["candidate"]][c] for c in ("defence_line", "midfield_line", "front_line")]),
                    (typical[r["candidate"]]["right_side"], typical[r["candidate"]]["left_side"])) for r, p in zip(rows, places)]
    return table.with_columns(scaled_x=pl.Series([m[0] for m in moved]), scaled_y=pl.Series([m[1] for m in moved]))


def compare(table: pl.DataFrame) -> None:
    print("Each definition's typical block, medians over encounters (m, defending goal at -52.5):")
    print(table.group_by("candidate").agg(pl.col("defence_line", "midfield_line", "front_line").median().round(1),
                                          (pl.col("left_side") - pl.col("right_side")).median().round(1).alias("width"))
          .sort("candidate"))
    print("\nShare of encounters in each zone along the pitch, and wide of the block (%):")
    print(table.group_by("candidate").agg(*[(100 * (pl.col("along") == i).mean()).round(1).alias(name) for i, name in enumerate(ALONG)],
                                          (100 * (pl.col("across") != 1).mean()).round(1).alias("wide"))
          .sort("candidate"))


def main() -> None:
    located = pl.read_parquet(OUT / "locations.parquet")
    sets = outfield_sets(pl.read_parquet(OUT / "defending_players.parquet"))
    unknown = {r for _, rs, _ in sets.values() for r in rs if r not in ROLE_UNITS}
    if unknown:
        raise ValueError(f"roles with no unit: {sorted(unknown)}")
    table = candidates(located, sets)
    table.write_parquet(OUT / "block_candidates.parquet")
    compare(table)
    print(f"\nwrote {OUT / 'block_candidates.parquet'}")


if __name__ == "__main__":
    main()
