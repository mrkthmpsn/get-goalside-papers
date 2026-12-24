"""Paper 006's encounters placed on the pitch, for paper 007.

Each kept encounter in paper 006's `phases.parquet` (one row per engagement and meeting) is
located at the end of its approach, the frame the defender's hips came within 2 m of the
carrier's. At that frame this module takes the defender's, the carrier's and the ball's positions,
and every tracked player of the defending team, all turned so that the defending team's own goal
is on the left, at x = -52.5 m.

Paper 006's phase times are seconds from the engagement's physical start, the pose frame of
`frame_physical_start` (or of `frame_start` where there is none), so a time `t` is pose frame
`start + 25 t`. Tracking positions come from the tracking frame that pose frame falls in.
"""

import os
from pathlib import Path

import polars as pl

from goalside.skillcorner.constants import POSE_FPS
from goalside.skillcorner.dynamic_events import scan_dynamic_events
from goalside.skillcorner.event_types import EventType
from goalside.skillcorner.frames import pose_frame, tracking_frame
from goalside.skillcorner.match import scan_match_players
from goalside.skillcorner.pose import scan_pose_frames
from goalside.skillcorner.tracking import scan_tracking

#: Paper 006's outputs: the folder beside this one in the papers repository, or `PAPER_006_OUTPUTS`.
PAPER_006 = Path(os.environ.get("PAPER_006_OUTPUTS",
                                Path(__file__).resolve().parents[1] / "006-engagement-phases" / "outputs"))
MATCH_IDS = (1925299, 1996435)
#: `attacking_side` for a team attacking towards negative x (`goalside` 0.2.0 has no vocabulary for it).
RIGHT_TO_LEFT = "right_to_left"
KEYS = ["match_id", "event_id", "spell"]


def encounters(path: Path = PAPER_006 / "phases.parquet") -> pl.DataFrame:
    """Paper 006's kept encounters, with the frames their approach ends at and the defending team.

    Returns:
        One row per kept encounter: paper 006's columns, then `period`, `team_id` (the
        defender's team), `carrier_id`, `attacking_side` (the defending team's),
        `pose_frame` and `tracking_frame` at the end of the approach.
    """
    phases = pl.read_parquet(path).filter("kept")
    rows = (scan_dynamic_events()
            .filter(pl.col("match_id").is_in(MATCH_IDS)
                    & (pl.col("event_type").cast(pl.String) == EventType.ON_BALL_ENGAGEMENT.label))
            .select(pl.col("match_id").cast(pl.Int64), "event_id", pl.col("period").cast(pl.Int64),
                    pl.col("team_id").cast(pl.Int64), pl.col("player_in_possession_id").cast(pl.Int64).alias("carrier_id"),
                    pl.col("attacking_side").cast(pl.String), "frame_start", "frame_physical_start")
            .collect())
    start = pose_frame(pl.coalesce("frame_physical_start", "frame_start")).cast(pl.Int64)
    at = (pl.col("approach_end") * POSE_FPS).round().cast(pl.Int64)
    return (phases.join(rows, on=["match_id", "event_id"], how="left", validate="m:1")
            .with_columns((start + at).alias("pose_frame"))
            .with_columns(tracking_frame(pl.col("pose_frame")).cast(pl.Int64).alias("tracking_frame"))
            .drop("frame_start", "frame_physical_start"))


def turned(x: pl.Expr, y: pl.Expr, side: pl.Expr) -> list[pl.Expr]:
    """`x` and `y` turned so the defending team's own goal is on the left, given its `attacking_side`.

    A team attacking right to left defends the goal at +x, so both coordinates are negated: a
    half turn, which keeps the players' left and right.
    """
    flip = pl.when(side == RIGHT_TO_LEFT).then(-1.0).otherwise(1.0)
    return [x * flip, y * flip]


def players(match_ids: tuple[int, ...] = MATCH_IDS) -> pl.DataFrame:
    """Every player's team and listed role per match, from `skillcorner.match_players`."""
    return (scan_match_players().filter(pl.col("match_id").is_in(match_ids))
            .select(pl.col("match_id").cast(pl.Int64), pl.col("id").cast(pl.Int64).alias("player_id"),
                    pl.col("team_id").cast(pl.Int64).alias("player_team_id"),
                    pl.col("player_role_acronym").cast(pl.String).alias("role"),
                    pl.col("player_role_position_group").cast(pl.String).alias("role_group"))
            .collect())


def tracking_at(frames: pl.DataFrame) -> pl.DataFrame:
    """Every tracked player at the (match_id, period, tracking_frame) rows of `frames`."""
    wanted = frames.select("match_id", "period", pl.col("tracking_frame").alias("frame")).unique()
    return (scan_tracking().filter(pl.col("match_id").is_in(wanted["match_id"].unique().to_list()))
            .select(pl.col("match_id").cast(pl.Int64), pl.col("period").cast(pl.Int64), pl.col("frame").cast(pl.Int64),
                    pl.col("player_id").cast(pl.Int64), "x", "y", "is_detected")
            .collect()
            .join(wanted, on=["match_id", "period", "frame"], how="semi"))


def locate(enc: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The encounters' positions at the end of the approach, and the defending team's players there.

    Returns:
        - one row per encounter: its keys, approach type and challenge flag, then the turned
          positions of the defender (`defender_x`, `defender_y`, `defender_detected`), the carrier
          (`carrier_x`, `carrier_y`, `carrier_detected`) and the ball (`ball_x`, `ball_y`, `ball_z`,
          `ball_detected`), and `defending_goalkeeper_x`, the defending goalkeeper's turned x, which
          should be negative;
        - one row per encounter and defending player tracked at that frame, outfield players and
          goalkeeper alike: turned `x`, `y`, `is_detected`, `role` and `role_group`.
    """
    track = tracking_at(enc).join(players(), on=["match_id", "player_id"], how="left")
    frame_keys = enc.select(*KEYS, "period", "tracking_frame", "team_id", "attacking_side")
    team = (frame_keys.join(track, left_on=["match_id", "period", "tracking_frame"],
                            right_on=["match_id", "period", "frame"])
            .filter(pl.col("player_team_id") == pl.col("team_id"))
            .with_columns(*(e.alias(c) for e, c in zip(turned(pl.col("x"), pl.col("y"), pl.col("attacking_side")), "xy")))
            .select(*KEYS, "player_id", "x", "y", "is_detected", "role", "role_group"))

    def person(id_column: str, prefix: str) -> pl.DataFrame:
        found = (enc.select(*KEYS, "period", "tracking_frame", "attacking_side", id_column)
                 .join(track.select("match_id", "period", "frame", "player_id", "x", "y", "is_detected"),
                       left_on=["match_id", "period", "tracking_frame", id_column],
                       right_on=["match_id", "period", "frame", "player_id"], how="left"))
        x, y = turned(pl.col("x"), pl.col("y"), pl.col("attacking_side"))
        return found.select(*KEYS, x.alias(f"{prefix}_x"), y.alias(f"{prefix}_y"),
                            pl.col("is_detected").alias(f"{prefix}_detected"))

    ball = (scan_pose_frames().filter(pl.col("match_id").is_in(enc["match_id"].unique().to_list()))
            .select(pl.col("match_id").cast(pl.Int64), pl.col("period").cast(pl.Int64), pl.col("frame").cast(pl.Int64),
                    "ball_data_x", "ball_data_y", "ball_data_z", "ball_data_is_detected")
            .collect())
    ball = (enc.select(*KEYS, "period", "pose_frame", "attacking_side")
            .join(ball, left_on=["match_id", "period", "pose_frame"], right_on=["match_id", "period", "frame"], how="left"))
    bx, by = turned(pl.col("ball_data_x"), pl.col("ball_data_y"), pl.col("attacking_side"))
    ball = ball.select(*KEYS, bx.alias("ball_x"), by.alias("ball_y"), pl.col("ball_data_z").alias("ball_z"),
                       pl.col("ball_data_is_detected").alias("ball_detected"))
    keeper = (team.filter(pl.col("role") == "GK").group_by(KEYS).agg(pl.col("x").first().alias("defending_goalkeeper_x")))
    located = (enc.select(*KEYS, "period", "pose_frame", "tracking_frame", "team_id", "player_id", "carrier_id",
                          "approach_type", "challenge", "challenge_type", "hold_type", "player_position", "group")
               .join(person("player_id", "defender"), on=KEYS, how="left")
               .join(person("carrier_id", "carrier"), on=KEYS, how="left")
               .join(ball, on=KEYS, how="left")
               .join(keeper, on=KEYS, how="left"))
    return located, team
