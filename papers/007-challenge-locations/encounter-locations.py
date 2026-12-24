"""Analysis script 1: locate paper 006's encounters at the end of their approach.

Writes to `outputs/` beside this file:

- `locations.parquet`: one row per kept encounter, with the defender's, the carrier's and the
  ball's turned positions at the end of the approach (`locations.locate`);
- `defending_players.parquet`: every tracked player of the defending team at that frame.

and prints the checks on them: positions found, the defending goalkeeper on the left, the
defender's distance from the carrier and from the ball, and how many defending outfield
players were tracked and detected.

    GOALSIDE_DATA_DIR=<data> PAPER_006_OUTPUTS=<papers>/papers/006-engagement-phases/outputs \\
        uv run python encounter-locations.py
"""

from pathlib import Path

import numpy as np
import polars as pl

from locations import encounters, locate

OUT = Path(__file__).parent / "outputs"


def share(mask: pl.Series) -> str:
    return f"{int(mask.sum()):,} of {len(mask):,} ({100 * mask.mean():.1f}%)"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    enc = encounters()
    located, team = locate(enc)
    located.write_parquet(OUT / "locations.parquet")
    team.write_parquet(OUT / "defending_players.parquet")

    print(f"{located.height:,} kept encounters, {int(located['challenge'].sum()):,} with a challenge")
    for who in ("defender", "carrier", "ball"):
        print(f"  {who} position found: {share(located[f'{who}_x'].is_not_null())}")
    print(f"  defender detected: {share(located['defender_detected'].fill_null(False))}; "
          f"ball detected: {share(located['ball_detected'].fill_null(False))}")
    keeper = located["defending_goalkeeper_x"].drop_nulls()
    print(f"  defending goalkeeper on the left (x < 0): {share(keeper < 0)}")
    with_xy = located.drop_nulls(["defender_x", "carrier_x"])
    gap = np.hypot(with_xy["defender_x"] - with_xy["carrier_x"], with_xy["defender_y"] - with_xy["carrier_y"])
    print(f"  defender to carrier (m): median {np.median(gap):.2f}, 90th pct {np.quantile(gap, 0.9):.2f}")
    with_ball = located.drop_nulls(["defender_x", "ball_x"])
    to_ball = np.hypot(with_ball["defender_x"] - with_ball["ball_x"], with_ball["defender_y"] - with_ball["ball_y"])
    print(f"  defender to ball (m): median {np.median(to_ball):.2f}, 90th pct {np.quantile(to_ball, 0.9):.2f}, "
          f"over 2 m {share(pl.Series(to_ball > 2))}")
    outfield = team.filter(pl.col("role") != "GK").group_by("match_id", "event_id", "spell").agg(
        pl.len().alias("players"), pl.col("is_detected").sum().alias("detected"))
    print("  defending outfield players tracked per encounter:",
          dict(sorted(outfield["players"].value_counts().iter_rows())))
    print(f"  of them detected, median {outfield['detected'].median():.0f}, "
          f"10th pct {outfield['detected'].quantile(0.1):.0f}")


if __name__ == "__main__":
    main()
