"""Analysis script 2: every encounter placed against its block, by four definitions of the block.

Each encounter is placed against its defending team's block, built from the outfield players other than the
engaging defender, so that the defender can be outside it. The four definitions are:

- "simple", the paper's, `goalside.block`'s default: the defensive and front lines each halfway between the two
  players at that end, the midpoint between them, and each side halfway between the two widest players on that side;
- "outermost", also `goalside.block`'s: the lines at the deepest and furthest forward players, the midpoint between
  them, and the sides at the widest players, which is the usual measure of a team's length and width;
- "groups by listed role": the nine split into defence, midfield, and attack by the roles in the team sheet,
  the lines at each unit's deepest player, and the sides at the widest players;
- "groups by position": the same, with the groups from where the players are standing (`block.group_block`).

Needs script 1's outputs. Writes `outputs/block_candidates.parquet`: one row per encounter and definition, with
the zone, the distance to the nearest line, the distance outside the outline, the lines, the sides, and the
position scaled onto that definition's typical block (its median lines and sides). Prints each definition's
typical block and how many encounters it puts in each zone.

    GOALSIDE_DATA_DIR=<data> uv run python block-definitions.py
"""

from pathlib import Path

import numpy as np
import polars as pl

from goalside.block import Block, distance_outside, scaled, team_block, zone

from block import ALONG, ROLE_UNITS, group_block, line_gap, units_by_position, units_by_role
from locations import KEYS

OUT = Path(__file__).parent / "outputs"
#: The block's three lines and two sides, as written to the table.
BLOCK_COLUMNS = ("defence_line", "midfield_line", "front_line", "right_side", "left_side")


def outfield_sets(team: pl.DataFrame) -> dict[tuple, tuple[np.ndarray, list[str], np.ndarray]]:
    """Per encounter, the outfield players' (x, y), listed roles, and IDs.

    The roles are `skillcorner.match_players`' `player_role_acronym`. A substitute who came on is
    listed with the role they played, so no tracked player is listed as `SUB`.
    """
    team = team.filter(pl.col("role") != "GK")
    return {key: (g.select("x", "y").to_numpy(), g["role"].to_list(), g["player_id"].to_numpy())
            for key, g in team.group_by(KEYS, maintain_order=True)}


def candidates(located: pl.DataFrame, sets: dict) -> pl.DataFrame:
    """Every encounter placed against its block by each definition, with its position on that definition's typical block."""
    rows, blocks = [], []
    for enc in located.iter_rows(named=True):
        key = tuple(enc[k] for k in KEYS)
        points, roles, ids = sets[key]
        others = ids != enc["player_id"]  # the block without the engaging defender
        points, roles = points[others], [r for r, keep in zip(roles, others) if keep]
        x, y = enc["defender_x"], enc["defender_y"]
        outside = distance_outside(x, y, points)
        for candidate, block in {"simple": team_block(points, "simple"),
                                 "outermost": team_block(points, "outermost"),
                                 "groups by listed role": group_block(points, units_by_role(roles)),
                                 "groups by position": group_block(points, units_by_position(points[:, 0]))}.items():
            z = zone(x, y, block)
            blocks.append(block)
            rows.append({**dict(zip(KEYS, key)), "candidate": candidate, "along": z.along, "across": z.across,
                         "line_gap_m": line_gap(x, block), "outside_m": outside,
                         **dict(zip(BLOCK_COLUMNS, (*block.lines, *block.sides))), "x": x, "y": y})
    table = pl.DataFrame(rows)
    typical = {r["candidate"]: Block(*(r[c] for c in BLOCK_COLUMNS))
               for r in table.group_by("candidate").agg(pl.col(BLOCK_COLUMNS).median()).iter_rows(named=True)}
    moved = [scaled(r["x"], r["y"], block, typical[r["candidate"]]) for r, block in zip(rows, blocks)]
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
