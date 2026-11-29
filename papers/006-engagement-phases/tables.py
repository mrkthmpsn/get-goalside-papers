"""Analysis script 2 of 7: every table and test in the paper, from `phases.py`'s output.

For `engagement-phases-ai.md`. Reads `outputs/phases.parquet` (one row per on-ball engagement
and meeting), the Dynamic Events data for each encounter's ending, and
`skillcorner.match_players` for minutes played. Prints every table as markdown and writes
each as a CSV to `outputs/tables/` beside this file, the 63 comparisons between position
groups among them.

    uv run python papers/006-engagement-phases/tables.py
"""

from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import false_discovery_control, fisher_exact

from encounters import APPROACH_TYPES, CHALLENGE_TYPES, HOLD_TYPES, OUTCOMES, challenge_outcome, engagement_table
from goalside.skillcorner.dynamic_events import scan_dynamic_events
from goalside.skillcorner.match import scan_match_players

HERE = Path(__file__).parent
PHASES = HERE / "outputs" / "phases.parquet"
OUT = HERE / "outputs" / "tables"
MATCHES = (1925299, 1996435)
GROUPS = {"LCB": "centre-back", "RCB": "centre-back", "CB": "centre-back",
          "LB": "full-back", "RB": "full-back", "LWB": "full-back", "RWB": "full-back"}
ORDER = ("centre-back", "full-back", "everyone else")
NO_TYPE = "too slow to type"
NO_APPROACH = "no approach"  # an engagement without an approach has no approach category (MT, 2026-11-25)


def verdict(df: pl.DataFrame) -> pl.DataFrame:
    """Add `verdict`: what the phase rules made of each row, one of six, in the order the rules apply them."""
    return df.with_columns(verdict=pl.when(pl.col("kept")).then(pl.lit("kept"))
                           .when((pl.col("spells") == 0) & ~pl.col("no_possession")).then(pl.lit("hips never within 2 m"))
                           .when(pl.col("spells") == 0).then(pl.lit("no meeting during the carrier's possession"))
                           .when(pl.col("no_possession")).then(pl.lit("defender had the ball just before"))
                           .when(pl.col("aerial")).then(pl.lit("aerial ball"))
                           .when(pl.col("not_close")).then(pl.lit("split meeting too small"))
                           .otherwise(pl.lit("other")))


def outcomes(df: pl.DataFrame) -> pl.DataFrame:
    """Add `outcome` (`engagements.challenge_outcome`) from each engagement's and its linked possession's end."""
    events = scan_dynamic_events().select(pl.col("match_id").cast(pl.Int64), "event_id", pl.col("event_type").cast(pl.String),
                                          "associated_player_possession_event_id",
                                          pl.col("associated_player_possession_end_type").cast(pl.String).alias("possession_end"),
                                          pl.col("end_type").cast(pl.String), pl.col("pass_outcome").cast(pl.String)).collect()
    passes = events.filter(pl.col("event_type") == "player_possession").select(
        "match_id", pl.col("event_id").alias("associated_player_possession_event_id"), "pass_outcome")
    linked = (events.filter(pl.col("event_type") == "on_ball_engagement")
              .select("match_id", "event_id", "associated_player_possession_event_id", "end_type", "possession_end")
              .join(passes, on=["match_id", "associated_player_possession_event_id"], how="left"))
    df = df.join(linked.select("match_id", "event_id", "end_type", "possession_end", "pass_outcome"),
                 on=["match_id", "event_id"], how="left")
    return df.with_columns(outcome=pl.struct("end_type", "possession_end", "pass_outcome", "spell", "spells").map_elements(
        lambda r: challenge_outcome(r["end_type"], r["possession_end"], r["pass_outcome"], r["spell"] == r["spells"] - 1),
        return_dtype=pl.String))


def minutes_played() -> pl.DataFrame:
    """Minutes played per player and position group, from `skillcorner.match_players`."""
    players = (scan_match_players().filter(pl.col("match_id").is_in(MATCHES))
               .select(pl.col("match_id").cast(pl.Int64), pl.col("id").cast(pl.Int64).alias("player_id"),
                       pl.col("player_role_acronym").cast(pl.String).alias("role"),
                       pl.col("playing_time_total_minutes_played").cast(pl.Float64).fill_null(0.0).alias("minutes"))
               .collect())
    return players.with_columns(group=pl.col("role").replace_strict(GROUPS, default="everyone else"))


def counts(df: pl.DataFrame, column: str, order: tuple, by: str, levels: tuple) -> pl.DataFrame:
    """Counts of each value of `column` (null as `NO_TYPE`) in each level of `by`, with the share of the level."""
    df = df.with_columns(pl.col(column).fill_null(NO_TYPE))
    values = [*order, NO_TYPE] if df[column].eq(NO_TYPE).any() else list(order)
    n = dict(df.group_by(by).len().iter_rows())
    rows = []
    for value in values:
        c = dict(df.filter(pl.col(column) == value).group_by(by).len().iter_rows())
        rows.append({column: value, **{f"{lv} n": c.get(lv, 0) for lv in levels},
                     **{f"{lv} %": round(100 * c.get(lv, 0) / n[lv], 1) if n.get(lv) else None for lv in levels}})
    return pl.DataFrame(rows)


def fisher(name: str, df: pl.DataFrame, condition: pl.Expr, inside: pl.Expr) -> dict:
    """Fisher's exact test (two-sided) of `condition` between the rows matching `inside` and the rest."""
    a, b = df.filter(inside), df.filter(~inside)
    table = [[a.filter(condition).height, a.filter(~condition).height], [b.filter(condition).height, b.filter(~condition).height]]
    return {"test": name, "in": f"{table[0][0]} of {a.height}", "rest": f"{table[1][0]} of {b.height}",
            "p_raw": float(fisher_exact(table)[1])}


def comparisons(kept: pl.DataFrame) -> pl.DataFrame:
    """Fisher's exact test of every position group against the other two, on every share in the paper's tables.

    The family (MT, 2026-11-29: run the tests on every variation rather than on differences
    picked from the tables): for each group, the share of encounters with a challenge, the
    share in each approach category (with no approach as one), the share with a challenge
    after each approach category, and, over challenges, the share in each hold and challenge
    category. p-values are two-sided, with Benjamini-Hochberg and Holm corrections over the
    whole family.
    """
    challenges = kept.filter("challenge")
    rows = []
    for g in ORDER:
        inside = pl.col("group") == g
        cases = [("challenge rate", "any encounter", kept, pl.col("challenge"))]
        for t in (*APPROACH_TYPES, NO_APPROACH):
            cases.append(("approach share", t, kept, pl.col("approach_type") == t))
            cases.append(("challenge rate after approach", t, kept.filter(pl.col("approach_type") == t), pl.col("challenge")))
        cases += [("hold before a challenge", h, challenges, pl.col("hold_type") == h) for h in HOLD_TYPES]
        cases += [("challenge category", c, challenges, pl.col("challenge_type") == c) for c in CHALLENGE_TYPES]
        for family, what, part, condition in cases:
            row = fisher(what, part, condition, inside)
            rows.append({"family": family, "group": g, **row})
    out = pl.DataFrame(rows)
    p = out["p_raw"].to_numpy()
    order = np.argsort(p)
    holm = np.minimum(1, np.maximum.accumulate(p[order] * (len(p) - np.arange(len(p)))))
    return (out.with_columns(p_bh=pl.Series(false_discovery_control(p, method="bh")).round(3),
                             p_holm=pl.Series(holm[np.argsort(order)]).round(3), p=pl.col("p_raw").round(3))
            .drop("p_raw").sort("p"))


def show(name: str, table: pl.DataFrame) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    table.write_csv(OUT / f"{name}.csv")
    print(f"\n### {name} (n rows = {table.height})")
    with pl.Config(tbl_formatting="MARKDOWN", tbl_hide_column_data_types=True, tbl_hide_dataframe_shape=True,
                   tbl_rows=-1, tbl_cols=-1, tbl_width_chars=400, fmt_str_lengths=60):
        print(table)


def main() -> None:
    phases = outcomes(verdict(pl.read_parquet(PHASES).with_columns(pl.col("match_id").cast(pl.Int64))))
    matches = tuple(str(m) for m in MATCHES)
    phases = phases.with_columns(match=pl.col("match_id").cast(pl.String))
    phases = phases.with_columns(approach_type=pl.when(pl.col("kept") & pl.col("approach_start").is_null())
                                 .then(pl.lit(NO_APPROACH)).otherwise("approach_type"))
    kept = phases.filter("kept")
    challenges = kept.filter("challenge")
    print(f"{phases.select(pl.struct('match_id', 'event_id').n_unique()).item()} engagements, {phases.height} rows "
          f"(possessions split into meetings: {phases.filter(pl.col('spells') > 1).select(pl.struct('match_id', 'event_id').n_unique()).item()})")

    # 4.1 what the rules keep, per match
    order = ("hips never within 2 m", "no meeting during the carrier's possession", "defender had the ball just before",
             "aerial ball", "split meeting too small", "kept")
    show("verdicts", counts(phases, "verdict", order, "match", matches))
    show("verdicts_close", counts(phases.filter("close"), "verdict", order, "match", matches))
    show("challenges_per_match", kept.group_by("match").agg(kept=pl.len(), challenges=pl.col("challenge").sum(),
                                                            close_kept=pl.col("close").sum(),
                                                            close_challenges=(pl.col("close") & pl.col("challenge")).sum())
         .sort("match"))

    # 4.3 how long the phases last, kept engagements
    durations = kept.with_columns(approach_s=pl.col("approach_end") - pl.col("approach_start"),
                                  challenge_s=pl.col("challenge_end") - pl.col("challenge_start"))
    rows = []
    for name, part, col in (("approach, kept engagements with one", durations, "approach_s"),
                            ("hold before a challenge", durations.filter("challenge"), "hold_s"),
                            ("hold without a challenge", durations.filter(~pl.col("challenge")), "hold_s"),
                            ("challenge", durations.filter("challenge"), "challenge_s")):
        x = part[col].drop_nulls().to_numpy()
        rows.append({"phase": name, "n": len(x), **{f"p{q}": round(float(np.percentile(x, q)), 2) for q in (10, 50, 90)}})
    show("durations_s", pl.DataFrame(rows))
    received = (engagement_table(before=125, after=50)
                .select(pl.col("match_id").cast(pl.Int64), "event_id", reception_s=(pl.col("reception") - pl.col("start")) / 25))
    with_start = kept.filter(pl.col("approach_start").is_not_null()).join(received, on=["match_id", "event_id"])
    show("reception_and_approach", with_start.group_by(
        when=pl.when(pl.col("reception_s") <= pl.col("approach_start")).then(pl.lit("before the approach"))
        .when(pl.col("reception_s") <= pl.col("approach_end")).then(pl.lit("during the approach"))
        .otherwise(pl.lit("after the approach"))).agg(pl.len(), challenges=pl.col("challenge").sum()).sort("when"))
    show("holds_of_1s_or_more", kept.group_by("challenge").agg(n=pl.len(), long=(pl.col("hold_s") >= 1).sum()).sort("challenge"))
    show("approach_without_start", kept.group_by(pl.col("approach_start").is_null().alias("no approach start"))
         .agg(pl.len(), challenges=pl.col("challenge").sum()))

    # 4.4 how often each type occurs, and how often it leads to a challenge (pooled over both matches)
    with_challenge = kept.with_columns(c=pl.when("challenge").then(pl.lit("challenge")).otherwise(pl.lit("none")))
    show("approach_types", counts(with_challenge, "approach_type", (*APPROACH_TYPES, NO_APPROACH), "c", ("challenge", "none"))
         .with_columns(**{"all n": pl.col("challenge n") + pl.col("none n")})
         .with_columns(**{"all %": (100 * pl.col("all n") / kept.height).round(1),
                          "challenged %": (100 * pl.col("challenge n") / pl.col("all n")).round(1)}))
    show("approach_types_per_match", counts(kept, "approach_type", (*APPROACH_TYPES, NO_APPROACH), "match", matches))
    show("approach_changes", kept.filter(pl.col("bearing_deg").is_not_null() & pl.col("crossing_deg").is_not_null())
         .group_by("approach_changes").len())
    thirds = kept.filter(pl.col("approach_first").is_not_null() & pl.col("approach_last").is_not_null())
    show("approach_thirds", thirds.filter(pl.col("approach_first") != pl.col("approach_last"))
         .group_by("approach_first", "approach_last").len().sort("len", descending=True)
         .with_columns(of=pl.lit(thirds.height)))
    last = kept.filter(pl.col("approach_last").is_not_null() & pl.col("approach_type").is_in(APPROACH_TYPES))
    show("last_third_agreement", last.group_by("approach_type").agg(n=pl.len(), same=(pl.col("approach_last") == pl.col("approach_type")).sum())
         .sort("approach_type").vstack(last.select(approach_type=pl.lit("all"), n=pl.len().cast(pl.UInt32),
                                                     same=(pl.col("approach_last") == pl.col("approach_type")).sum().cast(pl.UInt32))))
    show("approach_start_gap", kept.filter(pl.col("start_gap_m").is_not_null()).group_by("approach_type")
         .agg(n=pl.len(), median_m=pl.col("start_gap_m").median().round(2)).sort("median_m"))
    show("no_approach_reasons", kept.filter(pl.col("approach_start").is_null()).group_by("no_approach_reason")
         .agg(n=pl.len(), challenges=pl.col("challenge").sum()).sort("n", descending=True))
    show("hold_types", counts(with_challenge, "hold_type", HOLD_TYPES, "c", ("challenge", "none")))
    show("challenge_types", counts(challenges, "challenge_type", CHALLENGE_TYPES, "match", matches))
    show("challenge_tags", challenges.group_by("challenge_type").agg(n=pl.len(), low=pl.col("low").sum(),
                                                                     across=(pl.col("leg") == "across").sum(),
                                                                     body_angle_median=pl.col("body_angle_deg").median().round(0))
         .sort("challenge_type"))
    rows = []
    for col in ("bearing_deg", "crossing_deg", "body_angle_deg"):
        part = challenges if col == "body_angle_deg" else kept
        x = part[col].drop_nulls().to_numpy()
        rows.append({"angle": col, "n": len(x), **{f"p{q}": round(float(np.percentile(x, q)), 0) for q in (10, 25, 50, 75, 90)}})
    show("angle_spread", pl.DataFrame(rows))

    # 4.5 outcomes
    show("outcomes", counts(with_challenge, "outcome", OUTCOMES, "c", ("challenge", "none")))

    # 4.6 position groups
    minutes = minutes_played()
    roles = kept.join(minutes.select("match_id", "player_id", "role"), on=["match_id", "player_id"], how="left")
    mismatched = roles.filter(pl.col("role") != pl.col("player_position")).height
    group_minutes = dict(minutes.filter(pl.col("role") != "GK").group_by("group").agg(pl.col("minutes").sum()).iter_rows())
    goalkeepers = phases.filter(pl.col("player_position") == "GK")
    print(f"\nKept engagements whose Dynamic Events position differs from match.json's role: {mismatched}; "
          f"goalkeepers' rows {goalkeepers.height}, kept {goalkeepers.filter('kept').height}; "
          f"goalkeepers' minutes {minutes.filter(pl.col('role') == 'GK')['minutes'].sum():.0f}")
    show("groups", pl.DataFrame([{
        "group": g, "minutes": round(group_minutes[g]),
        "players": minutes.filter((pl.col("group") == g) & (pl.col("role") != "GK") & (pl.col("minutes") > 0)).height,
        "kept": (k := kept.filter(pl.col("group") == g)).height, "defenders": k["player_id"].n_unique(),
        "challenges": k.filter("challenge").height,
        "minutes per kept": round(group_minutes[g] / k.height, 1),
        "minutes per challenge": round(group_minutes[g] / k.filter("challenge").height, 1),
        "challenged %": round(100 * k.filter("challenge").height / k.height, 1),
        "busiest defender's kept": int(k.group_by("player_id").len()["len"].max()),
        "busiest defender's challenges": int(k.filter("challenge").group_by("player_id").len()["len"].max()),
    } for g in ORDER]))
    rows = []
    for t in (*APPROACH_TYPES, NO_APPROACH, None):
        row = {"approach_type": t or NO_TYPE}
        for g in ORDER:
            part = kept.filter((pl.col("group") == g) & (pl.col("approach_type") == t if t else pl.col("approach_type").is_null()))
            n_g = kept.filter(pl.col("group") == g).height
            c = part.filter("challenge").height
            row |= {f"{g} share %": round(100 * part.height / n_g, 0), f"{g} challenged %": round(100 * c / part.height, 0)
                    if part.height else None, f"{g} challenged": f"{c} of {part.height}",
                    f"{g} minutes per": round(group_minutes[g] / part.height) if part.height else None}
        rows.append(row)
    show("groups_approach", pl.DataFrame(rows))
    with_group = with_challenge.with_columns(gc=pl.concat_str("group", pl.lit(": "), "c"))
    levels = tuple(f"{g}: {c}" for g in ORDER for c in ("challenge", "none"))
    show("groups_hold", counts(with_group, "hold_type", HOLD_TYPES, "gc", levels))
    show("groups_challenge", counts(challenges, "challenge_type", CHALLENGE_TYPES, "group", ORDER))
    show("groups_outcome", counts(challenges, "outcome", OUTCOMES, "group", ORDER))
    show("groups_hold_s", with_challenge.group_by("group", "c").agg(n=pl.len(), median=pl.col("hold_s").median().round(2),
                                                                      p90=pl.col("hold_s").quantile(0.9).round(2))
         .sort("group", "c"))

    show("comparisons", comparisons(kept))


if __name__ == "__main__":
    main()
