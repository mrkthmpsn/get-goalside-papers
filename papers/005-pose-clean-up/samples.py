"""The samples the clean-up is judged on, read from `goalside`'s tables, for `pose-clean-up-ai.md`.

- **The general sample:** every outfield player with pose in random three-second windows
  of open play, each pose frame labelled from tracking (so a pose error cannot decide its
  label): *active* where the player's acceleration or turn rate is above its threshold,
  *ordinary* otherwise, `on_ball` where the player is in possession, and `close` where
  another detected player is within `CLOSE_M`.
- **Kicks:** footed passes and shots, the kicker's pose 15 frames either side of the
  possession's `frame_end`, and which foot kicked.
- **Engagement windows:** the defenders' pose around paper 003's engagements, from its
  stage 1 output, with its close engagements as a frame set.

Open play is every tracking frame inside a phase of play whose in-possession type is not
`set_play`. Measures that decide which frames to use come from tracking rather than pose.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

import numpy as np
import polars as pl

from goalside.skillcorner.clean import JOINT_INDEX, PlayerPose, player_poses
from goalside.skillcorner.constants import POSE_FPS, TRACKING_FPS
from goalside.skillcorner.dynamic_events import scan_dynamic_events
from goalside.skillcorner.event_types import EndType, EventType, PhaseType
from goalside.skillcorner.facing import facing_angle, to_facing_frame
from goalside.skillcorner.frames import pose_frame
from goalside.skillcorner.match import scan_match_players
from goalside.skillcorner.phases_of_play import scan_phases_of_play
from goalside.skillcorner.pose import scan_pose, scan_pose_frames
from goalside.skillcorner.skeleton import JOINTS

from comparison import FEET, Kick

Frame = TypeVar("Frame", pl.DataFrame, pl.LazyFrame)

MATCH_IDS = (1925299, 1996435)  # Match A and Match B, the two matches with full body pose
KEYS = ("match_id", "period", "player_id")
CLOSE_M = 1.0
ACTIVE_QUANTILE = 0.8  # active movement: above the 80th percentile of |acceleration| or turn rate
TURN_MIN_SPEED = 1.0  # below this speed (m/s) a player's heading is too unstable for a turn rate
LABELS = ("ordinary", "active", "on_ball", "close")

PAPER_003 = Path(__file__).resolve().parent.parent / "003-engagement-pose-checks" / "outputs"


def nearest_tracking_frame(frame):
    """The 10fps tracking frame nearest a 25fps pose frame, SkillCorner's `floor(0.4 × frame + 0.5)`.

    A pose frame's movement labels and tracking speed come from this frame.
    """
    return (4 * frame + 5) // 10


# --- tracking -------------------------------------------------------------------------


def tracking_speed(tracking: Frame) -> Frame:
    """Add each player's `speed` (m/s) from the detected positions one tracking frame either side."""
    keys = list(KEYS)

    def shifted(column: str, n: int) -> pl.Expr:
        return pl.col(column).shift(n).over(keys)

    valid = ((shifted("frame", -1) - shifted("frame", 1)) == 2) & pl.col("is_detected") \
        & shifted("is_detected", 1) & shifted("is_detected", -1)
    speed = ((shifted("x", -1) - shifted("x", 1)) ** 2 + (shifted("y", -1) - shifted("y", 1)) ** 2).sqrt() \
        * TRACKING_FPS / 2
    return tracking.sort(*keys, "frame").with_columns(speed=pl.when(valid).then(speed))


def speed_at_pose_frames(pose: PlayerPose, speeds: pl.DataFrame) -> np.ndarray:
    """Tracking speed at each frame of `pose`, from its nearest tracking frame, NaN where unknown."""
    frames = pl.DataFrame({"match_id": pose.match_id, "period": pose.period, "player_id": pose.player_id,
                           "frame": nearest_tracking_frame(pose.frames)})
    right = speeds.select(*(pl.col(k).cast(pl.Int64) for k in (*KEYS, "frame")), "speed")
    return (frames.with_columns(pl.all().cast(pl.Int64)).join(right, on=[*KEYS, "frame"], how="left",
                                                              maintain_order="left")
            ["speed"].fill_null(np.nan).to_numpy().astype(float))


def tracking_motion(tracking: Frame) -> Frame:
    """Add `speed` (m/s), `acceleration` (m/s²) and `turn_rate` (°/s) at each tracking frame.

    Velocity is the central difference over the detected frames either side. Acceleration
    is the change in speed, and turn rate the change in heading, between the frames either
    side, over the 0.2s between them. Turn rate is null where either side's speed is below
    `TURN_MIN_SPEED`, and every value is null where a neighbour is missing or extrapolated.
    """
    keys = list(KEYS)
    step = 2 / TRACKING_FPS

    def shifted(column: str, n: int) -> pl.Expr:
        return pl.col(column).shift(n).over(keys)

    valid = ((shifted("frame", -1) - shifted("frame", 1)) == 2) & pl.col("is_detected") \
        & shifted("is_detected", 1) & shifted("is_detected", -1)
    out = tracking.sort(*keys, "frame").with_columns(
        vx=pl.when(valid).then((shifted("x", -1) - shifted("x", 1)) / step),
        vy=pl.when(valid).then((shifted("y", -1) - shifted("y", 1)) / step),
    ).with_columns(speed=(pl.col("vx") ** 2 + pl.col("vy") ** 2).sqrt(), heading=pl.arctan2("vy", "vx"))
    turn = (shifted("heading", -1) - shifted("heading", 1) + np.pi) % (2 * np.pi) - np.pi
    steady = (shifted("speed", -1) >= TURN_MIN_SPEED) & (shifted("speed", 1) >= TURN_MIN_SPEED)
    gap_ok = (shifted("frame", -1) - shifted("frame", 1)) == 2
    return out.with_columns(
        acceleration=pl.when(gap_ok).then((shifted("speed", -1) - shifted("speed", 1)) / step),
        turn_rate=pl.when(gap_ok & steady).then(turn.abs().degrees() / step),
    ).drop("vx", "vy", "heading")


def nearest_player(tracking: pl.DataFrame) -> pl.DataFrame:
    """Add `nearest_m`, the distance to the nearest other detected player at the same frame.

    A player with an extrapolated position, or alone on screen, gets null.
    """
    detected = tracking.filter(pl.col("is_detected")).select("match_id", "period", "frame", "player_id", "x", "y")
    pairs = detected.join(detected, on=["match_id", "period", "frame"], suffix="_other").filter(
        pl.col("player_id") != pl.col("player_id_other"))
    nearest = pairs.group_by("match_id", "period", "frame", "player_id").agg(
        nearest_m=((pl.col("x") - pl.col("x_other")) ** 2 + (pl.col("y") - pl.col("y_other")) ** 2).sqrt().min())
    return tracking.join(nearest, on=["match_id", "period", "frame", "player_id"], how="left")


# --- the general sample ---------------------------------------------------------------


def open_play_frames(match_id: int) -> pl.DataFrame:
    """The tracking frames, as `period` and `frame`, inside a phase whose in-possession type is not a set play.

    Phases are matched on period as well as frame, because the last phase of each first
    period runs past the period's end into frame numbers of the second.
    """
    phases = scan_phases_of_play().filter(pl.col("match_id") == match_id).collect()
    kept = (phases.filter(pl.col("team_in_possession_phase_type").cast(pl.String) != PhaseType.SET_PLAY.label)
            .select(pl.col("period").cast(pl.Int32), "frame_start", "frame_end"))
    return (kept.select("period", frame=pl.int_ranges("frame_start", pl.col("frame_end") + 1, dtype=pl.Int32))
            .explode("frame").unique().sort("period", "frame"))


def sample_windows(match_id: int, count: int, seconds: float = 3.0, seed: int = 0) -> pl.DataFrame:
    """`count` windows of `seconds`, each wholly in open play and not overlapping, drawn with `seed`.

    Returns:
        One row per window: `match_id`, `period`, `window` (0 to count − 1), and its first
        and last pose frames, `pose_first` and `pose_last`, inclusive.
    """
    frames = open_play_frames(match_id)
    length = round(seconds * TRACKING_FPS)
    candidates = []
    for (period,), group in frames.group_by("period"):
        f = group["frame"].sort().to_numpy()
        for run in np.split(f, np.flatnonzero(np.diff(f) != 1) + 1):
            candidates += [(period, int(s)) for s in run[: max(0, len(run) - length + 1)]]
    generator = np.random.default_rng([seed, match_id])
    taken: dict[int, list[int]] = {}
    rows = []
    for i in generator.permutation(len(candidates)):
        period, start = candidates[i]
        if any(abs(start - s) < length for s in taken.get(period, [])):
            continue
        taken.setdefault(period, []).append(start)
        first = int(pose_frame(start))
        rows.append((match_id, period, first, first + round(seconds * POSE_FPS) - 1))
        if len(rows) == count:
            break
    out = pl.DataFrame(rows, orient="row", schema={"match_id": pl.Int64, "period": pl.Int32, "pose_first": pl.Int64,
                                                   "pose_last": pl.Int64})
    return out.sort("period", "pose_first").with_row_index("window").with_columns(pl.col("window").cast(pl.Int64))


def goalkeepers(match_id: int) -> set[int]:
    """Player IDs whose role in the match's lineup is goalkeeper (acronym `GK`)."""
    players = scan_match_players().filter((pl.col("match_id") == match_id)
                                          & (pl.col("player_role_acronym") == "GK")).collect()
    return set(players["id"].to_list())


@dataclass(frozen=True)
class WindowPose:
    """One outfield player's pose in one sampled window."""

    window: int
    pose: PlayerPose


def window_poses(windows: pl.DataFrame) -> list[WindowPose]:
    """Each outfield player's pose in each window, read one match and period at a time.

    A player's pose spans their first to last frame with pose in the window.
    """
    out = []
    for (match_id, period), group in windows.group_by("match_id", "period", maintain_order=True):
        frames = np.unique(np.concatenate([np.arange(a, b + 1)
                                           for a, b in group.select("pose_first", "pose_last").iter_rows()]))
        keepers = list(goalkeepers(match_id))
        rows = (scan_pose().filter((pl.col("match_id") == match_id) & (pl.col("period") == period)
                                   & pl.col("frame").is_in(pl.Series(frames).implode()))
                .filter(~pl.col("player_id").is_in(keepers)).collect())
        for window, first, last in group.select("window", "pose_first", "pose_last").iter_rows():
            sub = rows.filter(pl.col("frame").is_between(first, last))
            out += [WindowPose(window, pose) for pose in player_poses(sub)] if sub.height else []
    return out


def active_thresholds(motion: pl.DataFrame, quantile: float = ACTIVE_QUANTILE) -> tuple[float, float]:
    """The |acceleration| (m/s²) and turn rate (°/s) above which movement counts as active."""
    return float(motion["acceleration"].abs().quantile(quantile)), float(motion["turn_rate"].quantile(quantile))


def movement_labels(items: list[WindowPose], motion: pl.DataFrame,
                    thresholds: tuple[float, float]) -> list[dict[str, np.ndarray]]:
    """Per window pose, boolean masks over its rows: `all`, `ordinary`, `active`, `on_ball` and `close`.

    A pose frame takes the labels of its nearest tracking frame. `ordinary` and `active`
    leave out frames tracking cannot label, so they need not add up to `all`.

    Args:
        motion: `tracking_motion` output with `nearest_player`'s `nearest_m`.
        thresholds: from `active_thresholds`.
    """
    acceleration_limit, turn_limit = thresholds
    rows = pl.concat([pl.DataFrame({"i": i, "match_id": item.pose.match_id, "period": item.pose.period,
                                    "player_id": item.pose.player_id, "pose_frame": item.pose.frames})
                      for i, item in enumerate(items)]).with_columns(
        frame=nearest_tracking_frame(pl.col("pose_frame"))).with_columns(pl.all().cast(pl.Int64))
    labels = motion.select(*(pl.col(k).cast(pl.Int64) for k in (*KEYS, "frame")), "acceleration", "turn_rate",
                           "nearest_m")
    possession = scan_pose_frames().select(pl.col("match_id").cast(pl.Int64), pl.col("period").cast(pl.Int64),
                                           pl.col("frame").cast(pl.Int64).alias("pose_frame"),
                                           "possession_player_id").collect()
    known = pl.col("acceleration").is_not_null()
    active = (pl.col("acceleration").abs() > acceleration_limit) | (pl.col("turn_rate").fill_null(0) > turn_limit)
    labelled = (rows.join(labels, on=[*KEYS, "frame"], how="left")
                .join(possession, on=["match_id", "period", "pose_frame"], how="left")
                .sort("i", "pose_frame")
                .with_columns(active=(known & active).fill_null(False), ordinary=(known & ~active).fill_null(False),
                              on_ball=(pl.col("possession_player_id") == pl.col("player_id")).fill_null(False),
                              close=(pl.col("nearest_m") < CLOSE_M).fill_null(False)))
    return [{"all": np.ones(group.height, dtype=bool), **{k: group[k].to_numpy() for k in LABELS}}
            for _, group in labelled.group_by("i", maintain_order=True)]


def save_sample(items: list[WindowPose], labels: list[dict[str, np.ndarray]], path: Path) -> None:
    """Write a labelled sample to `path`, a `.npz` of stacked arrays, with its index as `<stem>.parquet` beside it."""
    np.savez_compressed(path, points=np.concatenate([i.pose.points for i in items]).astype(np.float32),
                        error=np.concatenate([i.pose.error for i in items]).astype(np.float32),
                        **{k: np.concatenate([label[k] for label in labels]) for k in LABELS})
    pl.DataFrame([(i.window, i.pose.match_id, i.pose.period, i.pose.player_id, i.pose.first_frame, len(i.pose.points))
                  for i in items], orient="row",
                 schema=["window", "match_id", "period", "player_id", "first_frame", "rows"]
                 ).write_parquet(path.with_suffix(".parquet"))


def load_sample(path: Path) -> tuple[list[WindowPose], list[dict[str, np.ndarray]]]:
    """Read a sample written by `save_sample`, as window poses and their label masks."""
    with np.load(path) as data:
        points, error = data["points"].astype(np.float64), data["error"].astype(np.float64)
        masks = {k: data[k] for k in LABELS}
    index = pl.read_parquet(path.with_suffix(".parquet"))
    items, labels, start = [], [], 0
    for window, match_id, period, player_id, first, count in index.iter_rows():
        rows = slice(start, start + count)
        items.append(WindowPose(window, PlayerPose(match_id, period, player_id, first, points[rows], error[rows])))
        labels.append({"all": np.ones(count, dtype=bool), **{k: v[rows] for k, v in masks.items()}})
        start += count
    return items, labels


# --- kicks ----------------------------------------------------------------------------

BALL_DIRECTION_FRAMES = 8  # pose frames after a pass over which the ball's direction is measured (0.32s)
SPEED_RATIO = 2.0  # the kicking foot must be at least this many times faster than the planted foot
FOOT_COLUMNS = {side: [JOINT_INDEX[j] for j in joints] for side, joints in FEET.items()}


def footed_possessions(end_type: EndType) -> pl.LazyFrame:
    """Match A's and Match B's player possessions ending in `end_type`, without headers, with the pose frame of `frame_end`."""
    return (scan_dynamic_events()
            .filter(pl.col("match_id").is_in(MATCH_IDS)
                    & (pl.col("event_type").cast(pl.String) == EventType.PLAYER_POSSESSION.label)
                    & (pl.col("end_type").cast(pl.String) == end_type.label)
                    & ~pl.col("is_header").fill_null(False))
            .with_columns(pl.col("match_id").cast(pl.Int32),
                          frame=pose_frame(pl.col("frame_end")).cast(pl.Int32)))


def pass_table() -> pl.DataFrame:
    """One row per footed pass in both matches, with the ball's heading over the 8 pose frames after it.

    Passes without a pose-frames ball position at both ends are dropped.
    """
    passes = footed_possessions(EndType.PASS).select(
        "match_id", "event_id", "period", "player_id", "frame_end", "frame", pl.col("pass_outcome").cast(pl.String),
        "pass_distance", "high_pass")
    ball = scan_pose_frames().select(pl.col("match_id").cast(pl.Int32), pl.col("period").cast(pl.Int32), "frame",
                                     pl.col("ball_data_x").alias("ball_x"), pl.col("ball_data_y").alias("ball_y"))
    later = ball.with_columns(pl.col("frame") - BALL_DIRECTION_FRAMES).rename(
        {"ball_x": "ball_x_later", "ball_y": "ball_y_later"})
    return (passes.join(ball, on=["match_id", "period", "frame"])
            .join(later, on=["match_id", "period", "frame"])
            .with_columns(ball_heading=pl.arctan2(pl.col("ball_y_later") - pl.col("ball_y"),
                                                  pl.col("ball_x_later") - pl.col("ball_x")))
            .drop("ball_x", "ball_y", "ball_x_later", "ball_y_later")
            .drop_nulls("ball_heading").sort("match_id", "frame").collect())


def shot_table() -> pl.DataFrame:
    """One row per footed shot in both matches."""
    return (footed_possessions(EndType.SHOT).select("match_id", "event_id", "period", "player_id", "frame_end", "frame")
            .sort("match_id", "frame").collect())


def kick_poses(kicks: pl.DataFrame, offsets: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """The kicker's joints at each kick's frame plus each offset, read one match and period at a time.

    Returns:
        Points shaped `(kicks, offsets, 29, 3)`, NaN where missing, and a mask shaped
        `(kicks, offsets)` that is true where all 29 joints are present.
    """
    points = np.full((kicks.height, len(offsets), len(JOINTS), 3), np.nan)
    targets = (kicks.with_row_index("row").select("row", "match_id", "period", "player_id", "frame")
               .join(pl.DataFrame({"offset": range(len(offsets)), "shift": offsets}), how="cross")
               .with_columns(pl.col("frame") + pl.col("shift")))
    for (match_id, period), group in targets.group_by(["match_id", "period"]):
        rows = (scan_pose().filter((pl.col("match_id") == match_id) & (pl.col("period") == period)
                                   & pl.col("frame").is_in(group["frame"].unique().implode()))
                .select("frame", "player_id", pl.col("joint").cast(pl.String), "x", "y", "z").collect()
                .join(group.select("row", "offset", "player_id", "frame"), on=["player_id", "frame"]))
        joint = rows["joint"].replace_strict(JOINT_INDEX, return_dtype=pl.Int32).to_numpy()
        points[rows["row"].to_numpy(), rows["offset"].to_numpy(), joint] = rows.select("x", "y", "z").to_numpy()
    return points, ~np.isnan(points).any(axis=(2, 3))


def classify_kicking_foot(windows: np.ndarray, mask: np.ndarray, at: int) -> pl.DataFrame:
    """Which foot made each kick: `"left"`, `"right"` or null when unclear.

    Each foot is the mean of its ankle, heel and toe joints. Two signals must agree:
    the kicking foot's mean horizontal speed from `at − 2` to `at + 2` is at least
    `SPEED_RATIO` times the other foot's, and in the facing frame at the kick it travels
    further forward than the other foot from `at − 3` to `at + 1`. Kicks missing any frame
    from `at − 3` to `at + 2` are unclassified.
    """
    feet = {side: windows[:, :, columns].mean(axis=2) for side, columns in FOOT_COLUMNS.items()}
    span = slice(at - 2, at + 3)
    speed = {side: np.linalg.norm(np.diff(foot[:, span, :2], axis=1), axis=2).mean(axis=1) * POSE_FPS
             for side, foot in feet.items()}
    anchor = windows[:, at]
    facing = to_facing_frame(windows, anchor[:, None, JOINT_INDEX["midHip"], :2], facing_angle(anchor)[:, None])
    forward = {side: facing[:, at + 1, columns, 0].mean(axis=1) - facing[:, at - 3, columns, 0].mean(axis=1)
               for side, columns in FOOT_COLUMNS.items()}
    faster = np.where(speed["right"] > speed["left"], "right", "left")
    kick_speed = np.maximum(speed["left"], speed["right"])
    plant_speed = np.minimum(speed["left"], speed["right"])
    kick_forward = np.where(faster == "right", forward["right"], forward["left"])
    plant_forward = np.where(faster == "right", forward["left"], forward["right"])
    complete = mask[:, at - 3: at + 3].all(axis=1)
    speed_ok = kick_speed >= SPEED_RATIO * plant_speed
    travel_ok = kick_forward > plant_forward
    classified = complete & speed_ok & travel_ok
    return pl.DataFrame({
        "kick_foot": pl.Series([str(f) if c else None for f, c in zip(faster, classified)], dtype=pl.String),
        "kick_speed": kick_speed, "plant_speed": plant_speed,
        "kick_forward": kick_forward, "plant_forward": plant_forward,
        "speed_signal": speed_ok & complete, "travel_signal": travel_ok & complete, "complete": complete,
    })


def kick_windows(kicks: pl.DataFrame, offsets: range = range(-15, 16)) -> tuple[list[Kick], pl.DataFrame]:
    """The kicks whose foot `classify_kicking_foot` finds at the kick frame, with the classified rows.

    The windows carry no error radii, so a method using the error-ratio check would drop
    joints on zigzag and jump alone here.
    """
    offsets = list(offsets)
    at = offsets.index(0)
    windows, mask = kick_poses(kicks, offsets)
    classified = (pl.concat([kicks, classify_kicking_foot(windows, mask, at)], how="horizontal")
                  .with_row_index("window").filter(pl.col("kick_foot").is_not_null()))
    out = [Kick(PlayerPose(m, p, player, frame + offsets[0], windows[i], np.full(windows[i].shape[:2], np.nan)), foot, at)
           for i, m, p, player, frame, foot in classified.select(
               "window", "match_id", "period", "player_id", "frame", "kick_foot").iter_rows()]
    return out, classified.drop("window")


# --- engagements ----------------------------------------------------------------------

ORDINARY = 25  # pose frames before an engagement's physical start that count as ordinary movement


def ordinary_frames() -> dict[tuple[int, int, int], set[int]]:
    """Ordinary-movement pose frames per (match, period, defender): the 25 before each paper 003 engagement's physical start."""
    engagements = pl.read_parquet(PAPER_003 / "engagements.parquet").filter("has_pose")
    out: dict[tuple[int, int, int], set[int]] = {}
    for match_id, period, player_id, start in engagements.select("match_id", "period", "player_id", "ps").iter_rows():
        out.setdefault((match_id, period, player_id), set()).update(range(start - ORDINARY, start))
    return out


def engagement_windows() -> tuple[list[PlayerPose], list[dict[str, np.ndarray]]]:
    """Each paper 003 engagement's defender pose and its frame sets.

    A window runs from 25 pose frames before the physical start to 24 after the end
    frame. Its `ordinary` set is the 25 frames before the physical start, and paper 003's
    close engagements also have a `close` set, from 25 frames before the start frame to 24
    after the end frame.
    """
    with np.load(PAPER_003 / "poses.npz") as data:
        points, error = data["P"].astype(np.float64), data["E"].astype(np.float64)
    index = pl.read_parquet(PAPER_003 / "pose_index.parquet").filter(pl.col("role") == "def")
    row_of = {(r, f): k for k, r, f in index.select("k", "row", "frame").iter_rows()}
    engagements = pl.read_parquet(PAPER_003 / "engagements.parquet").filter("has_pose")
    close = set(pl.read_parquet(PAPER_003 / "close_engagements.parquet")["row"].to_list())
    windows, sets = [], []
    for row in engagements.iter_rows(named=True):
        first = row["ps"] - ORDINARY
        frames = np.arange(first, row["e"] + 25)
        k = np.array([row_of.get((row["row"], f), -1) for f in frames])
        found = k >= 0
        windows.append(PlayerPose(row["match_id"], row["period"], row["player_id"], first,
                                  np.where(found[:, None, None], points[np.maximum(k, 0)], np.nan),
                                  np.where(found[:, None], error[np.maximum(k, 0)], np.nan)))
        frame_sets = {"ordinary": frames < row["ps"]}
        if row["row"] in close:
            frame_sets["close"] = (frames >= row["s"] - 25) & (frames <= row["e"] + 24)
        sets.append(frame_sets)
    return windows, sets
