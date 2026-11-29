"""The phase rules for `engagement-phases-ai.md`: approach, hold, and challenge in each on-ball engagement.

Each on-ball engagement is read over a window around SkillCorner's record of it, from
`goalside`'s tables: the defender's and the carrier's pose, cleaned with `goalside`'s
`WORKING_METHOD`, the ball from `skillcorner.pose_frames`, tracking for the distance between
the players where pose is missing, and the Dynamic Events data for the carrier's possession.
`possession_phases` applies the rules to each meeting of the two players in the carrier's
possession, and `engagement_categories` categorises each encounter's approach, hold, and
challenge. Appendix A of the paper describes the rules, and Table A.1 lists the thresholds
defined here.

The bone lengths the clean-up fits come from paper 005's `bone_lengths.parquet`
(`papers/005-pose-clean-up/bone-lengths.py`).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from os import PathLike
from pathlib import Path

import numpy as np
import polars as pl

from goalside.skillcorner.clean import WORKING_METHOD, CleanMethod, PlayerPose, clean_pose, player_poses
from goalside.skillcorner.clean.bones import BONE_NAMES
from goalside.skillcorner.constants import POSE_FPS, TRACKING_FPS
from goalside.skillcorner.dynamic_events import scan_dynamic_events
from goalside.skillcorner.event_types import EndType, EventType, PassOutcome, StartType
from goalside.skillcorner.facing import JOINT_INDEX as J
from goalside.skillcorner.facing import facing_angle, mirror, to_facing_frame
from goalside.skillcorner.frames import pose_frame, tracking_frame
from goalside.skillcorner.pose import scan_pose, scan_pose_frames
from goalside.skillcorner.skeleton import JOINTS
from goalside.skillcorner.tracking import scan_tracking

DataDir = str | PathLike[str] | None

#: SkillCorner's two matches with full body pose: Match A and Match B.
MATCH_IDS = (1925299, 1996435)
BEFORE, AFTER = 25, 24  # pose frames loaded before the physical start and after the end frame
CLOSE_M = 1.5  # close engagements: SkillCorner's interplayer_distance_min below this (MT, 2026-11-16)
# Phase rules, drafted from MT's marks (2026-11-17, revised 2026-11-19)
CHALLENGE_M = 2.0  # the engagement starts when the players' hips come within this
CLOSING_M_S = 0.3  # the approach is the run of closing faster than this before the engagement
REACH_M = 0.35  # a challenge: the defender's nearest leg point reaches this close to the carrier's feet (MT, 2026-11-19)
LEG_FAR_M = 1.0  # the challenge runs while the leg closes from beyond this to its closest and back out past it
BALL_NEAR_M = 5.0  # the approach starts only once the ball is within this of the carrier (MT, 2026-11-17)
APPROACH_WINDOW_S = 3.0  # an approach is categorised over at most its last 3 s (MT, 2026-11-29)
BALL_HOLD_M = 2.5  # the hold starts only once the ball is within this of the carrier: 97% of frames in a player possession have the pose ball within 2.5 m of the player's midHip, median 1.0 m (MT, 2026-11-29)
AERIAL_M = 1.2  # the ball above this at the leg's closest approach: an aerial ball, not a challenge on the ground
DEFENDER_HAD_BALL_S = 1.0  # a defender's own possession ending this soon before the engagement starts: roles swapped
AFTER_POSSESSION_S = 0.3  # a challenge ends at most this long after the carrier's possession ends (MT's marks, 2026-11-19)
CHALLENGE_BALL_M = 1.2  # a challenge's leg must come this close to the ball (MT, 2026-11-19)
KEPT_JOIN_S = 1.0  # a keep_possession touch this soon after the carrier's own possession joins it (MT, 2026-11-20)
SPELL_GAP_S = 0.5  # spells of the hips within CHALLENGE_M less than this apart are one engagement (MT, 2026-11-20)
#: Each player's usual bone lengths from every source, written by paper 005's `bone-lengths.py`.
BONE_LENGTHS = Path(__file__).parents[1] / "005-pose-clean-up" / "outputs" / "bone_lengths.parquet"
FEET = {side: [J[f"{side}{j}"] for j in ("Ankle", "Heel", "BigToe", "SmallToe")] for side in "lr"}
#: Every joint of both legs from the knee down.
LEG_POINTS = [J[f"{side}{j}"] for side in "lr" for j in ("Knee", "Ankle", "Heel", "BigToe", "SmallToe")]
LEG_BONES = (("lHip-lKnee", "lKnee-lAnkle"), ("rHip-rKnee", "rKnee-rAnkle"))
#: The measures `challenge_measures` returns, in order.
MEASURES = ("hip_height", "foot_reach", "stance_width", "trunk_lean_deg")
COLUMNS = (
    "event_id", "match_id", "period", "player_id", "player_in_possession_id", "event_subtype", "end_type",
    "associated_player_possession_end_type", "interplayer_distance_min", "frame_start", "frame_end",
    "frame_physical_start", "beaten_by_possession", "associated_player_possession_frame_start",
    "associated_player_possession_frame_end",
)


def engagement_table(data_dir: DataDir = None, before: int = BEFORE, after: int = AFTER) -> pl.DataFrame:
    """Every on-ball engagement, with its window and physical start and end as pose frames.

    The carrier's linked possession is joined to the one before it where SkillCorner split
    them (see `join_kept_possessions`), and `pass_played` is when a teammate's pass that
    starts it was played (see `passes_to_carrier`).

    Returns:
        One row per engagement: the `COLUMNS` of the dynamic events, with `player_id`
        the defender and `player_in_possession_id` the carrier, plus `start`, `on` and
        `end` (pose frames of the physical start, `frame_start` and `frame_end`),
        `first` and `last` (the window, `before` and `after` frames beyond, inclusive),
        `possession_joined`, and `pass_played` (a pose frame, or null).
    """
    events = (scan_dynamic_events(data_dir)
              .filter(pl.col("match_id").is_in(MATCH_IDS)
                      & (pl.col("event_type").cast(pl.String) == EventType.ON_BALL_ENGAGEMENT.label))
              .select(*COLUMNS).collect())
    possessions = (scan_dynamic_events(data_dir)
                   .filter(pl.col("match_id").is_in(MATCH_IDS)
                           & (pl.col("event_type").cast(pl.String) == EventType.PLAYER_POSSESSION.label))
                   .select("match_id", "period", "player_id", "team_id", "frame_start", "frame_end",
                           pl.col("start_type").cast(pl.String), pl.col("end_type").cast(pl.String)).collect())
    return with_windows(passes_to_carrier(join_kept_possessions(events, possessions), possessions), before, after)


def passes_to_carrier(events: pl.DataFrame, possessions: pl.DataFrame) -> pl.DataFrame:
    """Add `pass_played_frame`: when the teammate's pass that starts each engagement's linked possession was played.

    Set where the carrier's linked possession starts with `pass_reception` and the possession
    before it, by anyone, was a teammate's and ended in a pass; it is that possession's
    `frame_end`, in tracking frames, and null otherwise. While the pass is on its way the
    ball is coming to the carrier from their own team, so the engagement may start then
    (MT, 2026-11-20); a recovery, a throw-in or the carrier's own kept possession has no such pass.

    Args:
        events: engagements carrying `match_id`, `period`, `player_in_possession_id` and
            `associated_player_possession_frame_start`, in tracking frames.
        possessions: every player possession: `match_id`, `period`, `player_id`, `team_id`,
            `frame_start`, `frame_end`, and `start_type` and `end_type` as strings.
    """
    own = possessions.with_columns(*(pl.col(c).cast(pl.Int64) for c in
                                     ("match_id", "period", "player_id", "team_id", "frame_start", "frame_end")))
    linked = (events.with_row_index("_row")
              .with_columns(_match=pl.col("match_id").cast(pl.Int64), _period=pl.col("period").cast(pl.Int64),
                            _carrier=pl.col("player_in_possession_id").cast(pl.Int64),
                            _link=pl.col("associated_player_possession_frame_start").cast(pl.Int64))
              .join(own.select("match_id", "period", "player_id", "frame_start", _team="team_id", _start_type="start_type"),
                    left_on=["_match", "_period", "_carrier", "_link"],
                    right_on=["match_id", "period", "player_id", "frame_start"], how="left"))
    # the possession before the carrier's, by anyone: the latest to end before the carrier's starts
    previous = own.select("match_id", "period", _by="player_id", _by_team="team_id", _prev_end="frame_end",
                          _prev_end_type="end_type")
    found = (linked.with_columns(_before=pl.col("_link") - 1).sort("_before")
             .join_asof(previous.sort("_prev_end"), left_on="_before", right_on="_prev_end",
                        by_left=["_match", "_period"], by_right=["match_id", "period"], strategy="backward",
                        check_sortedness=False)
             .sort("_row"))
    teammate_pass = ((pl.col("_start_type") == StartType.PASS_RECEPTION.label) & (pl.col("_by") != pl.col("_carrier"))
                     & (pl.col("_by_team") == pl.col("_team")) & (pl.col("_prev_end_type") == EndType.PASS.label))
    return (found.with_columns(pass_played_frame=pl.when(teammate_pass.fill_null(False)).then(pl.col("_prev_end")))
            .select(*events.columns, "pass_played_frame"))


def join_kept_possessions(events: pl.DataFrame, possessions: pl.DataFrame, gap_s: float = KEPT_JOIN_S) -> pl.DataFrame:
    """Start each engagement's linked possession at the carrier's previous one where SkillCorner split them.

    SkillCorner starts a new possession, with start type `keep_possession`, when the ball comes
    back to a carrier straight after their own pass or shot. Where the linked possession is one
    of these and the carrier's previous possession ended less than `gap_s` before it, the two
    are one spell on the ball: `associated_player_possession_frame_start` becomes the previous
    possession's start and `possession_joined` is true (MT, 2026-11-20, from 9_916 of match
    1996435, linked to a one-frame touch 0.4 s after a 3.1 s possession).

    Args:
        events: engagements carrying `match_id`, `period`, `player_in_possession_id` and the
            `associated_player_possession_frame_*` columns, in tracking frames.
        possessions: every player possession: `match_id`, `period`, `player_id`,
            `frame_start`, `frame_end` and `start_type` as a string.
    """
    keys = {"match_id": pl.Int64, "period": pl.Int64, "player_id": pl.Int64, "frame_start": pl.Int64, "frame_end": pl.Int64}
    own = possessions.with_columns(*(pl.col(c).cast(t) for c, t in keys.items()))
    linked = (events.with_row_index("_row")
              .with_columns(_match=pl.col("match_id").cast(pl.Int64), _period=pl.col("period").cast(pl.Int64),
                            _carrier=pl.col("player_in_possession_id").cast(pl.Int64),
                            _link=pl.col("associated_player_possession_frame_start").cast(pl.Int64))
              .join(own.select("match_id", "period", "player_id", "frame_start", "start_type"),
                    left_on=["_match", "_period", "_carrier", "_link"],
                    right_on=["match_id", "period", "player_id", "frame_start"], how="left", suffix="_linked"))
    previous = own.select("match_id", "period", "player_id", _prev_start="frame_start", _prev_end="frame_end")
    joined = (linked.with_columns(_before=pl.col("_link") - 1).sort("_before")
              .join_asof(previous.sort("_prev_end"), left_on="_before", right_on="_prev_end",
                         by_left=["_match", "_period", "_carrier"], by_right=["match_id", "period", "player_id"],
                         strategy="backward", suffix="_previous", check_sortedness=False)
              .sort("_row"))
    join = ((pl.col("start_type") == StartType.KEEP_POSSESSION.label) & pl.col("_prev_end").is_not_null()
            & ((pl.col("_link") - pl.col("_prev_end")) < gap_s * TRACKING_FPS)).fill_null(False)
    start = events.schema["associated_player_possession_frame_start"]
    return (joined.with_columns(possession_joined=join,
                                associated_player_possession_frame_start=pl.when(join).then(pl.col("_prev_start"))
                                .otherwise(pl.col("_link")).cast(start))
            .select(*events.columns, "possession_joined"))


def with_windows(events: pl.DataFrame, before: int = BEFORE, after: int = AFTER) -> pl.DataFrame:
    """Add `start`, `on`, `end`, `first` and `last` pose frames to rows carrying `frame_start`,
    `frame_end` and `frame_physical_start`."""
    physical = pl.coalesce("frame_physical_start", "frame_start")
    extra = []
    if "associated_player_possession_frame_start" in events.columns:
        extra = [pose_frame(pl.col("associated_player_possession_frame_start")).cast(pl.Int64).alias("reception"),
                 pose_frame(pl.col("associated_player_possession_frame_end")).cast(pl.Int64).alias("possession_end")]
    if "pass_played_frame" in events.columns:
        extra.append(pose_frame(pl.col("pass_played_frame")).cast(pl.Int64).alias("pass_played"))
    return (events.with_columns(start=pose_frame(physical).cast(pl.Int64), on=pose_frame(pl.col("frame_start")).cast(pl.Int64),
                                end=pose_frame(pl.col("frame_end")).cast(pl.Int64), *extra)
            .with_columns(first=pl.col("start") - before, last=pl.col("end") + after)
            .sort("match_id", "period", "start"))


def possession_ends(data_dir: DataDir = None) -> pl.DataFrame:
    """Every player possession's end: `match_id`, `period`, `player_id` and `end`, its `frame_end` as a pose frame."""
    return (scan_dynamic_events(data_dir)
            .filter(pl.col("match_id").is_in(MATCH_IDS)
                    & (pl.col("event_type").cast(pl.String) == EventType.PLAYER_POSSESSION.label))
            .select(pl.col("match_id").cast(pl.Int64), pl.col("period").cast(pl.Int64), pl.col("player_id").cast(pl.Int64),
                    end=pose_frame(pl.col("frame_end")).cast(pl.Int64))
            .collect())


#: The six approach types, from where the defender is relative to the carrier's running direction and the angle
#: between the two players' running directions, each a median over the approach (MT, 2026-11-20).
APPROACH_TYPES = ("chasing from behind", "alongside", "cutting across from the side", "backing off in front",
                  "stepping in from the front", "head-on")
MIN_RUNNING_M_S = 1.0  # below this a player has no running direction


def running_velocity(xy: np.ndarray, fps: float = POSE_FPS, span: int = 9) -> np.ndarray:
    """Per frame, the x-y velocity (m/s) of a point from central differences, averaged over `span` frames; NaN where it is missing."""
    v = np.gradient(xy, axis=0) * fps
    kernel = np.ones(span) / span
    out = np.stack([np.convolve(np.nan_to_num(v[:, i]), kernel, mode="same") for i in range(2)], axis=1)
    out[np.isnan(xy).any(axis=1)] = np.nan
    return out


def signed_angle(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Per row, the angle from 2D vector `a` to `b` in degrees, anticlockwise positive, in (-180, 180]."""
    return np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], np.sum(a * b, axis=1)))


def approach_angles(defender_hips: np.ndarray, carrier_hips: np.ndarray, frames: np.ndarray,
                    fps: float = POSE_FPS) -> dict:
    """The approach's two angles, as medians over the frames given, and how the first and last thirds compare.

    - `bearing_deg`: where the defender is from the carrier's running direction, 0 straight ahead of the
      carrier and 180 behind, over frames where the carrier runs at `MIN_RUNNING_M_S` or more;
    - `crossing_deg`: the angle between the two players' running directions, 180 running at each other
      and 0 the same way, over frames where both do;
    - `side`: "left" or "right" of the carrier's running direction;
    - `changes`: whether the first and last thirds of the approach fall in different `approach_type`s.

    Args:
        defender_hips, carrier_hips: x-y per frame, (frames, 2), NaN where missing.
        frames: the approach's rows, a boolean mask or indices.
    """
    vd, vc = running_velocity(defender_hips, fps), running_velocity(carrier_hips, fps)
    runs_c = np.linalg.norm(vc, axis=1) >= MIN_RUNNING_M_S
    runs_both = runs_c & (np.linalg.norm(vd, axis=1) >= MIN_RUNNING_M_S)
    with np.errstate(invalid="ignore"):
        bearing = np.where(runs_c, signed_angle(vc, defender_hips - carrier_hips), np.nan)[frames]
        crossing = np.where(runs_both, np.abs(signed_angle(vc, vd)), np.nan)[frames]

    def median(x):
        return float(np.nanmedian(x)) if (~np.isnan(x)).any() else None

    third = max(1, len(bearing) // 3)
    first = approach_type(median(np.abs(bearing[:third])), median(crossing[:third]))
    last = approach_type(median(np.abs(bearing[-third:])), median(crossing[-third:]))
    signed = median(bearing)
    return {"bearing_deg": median(np.abs(bearing)), "crossing_deg": median(crossing),
            "side": None if signed is None else ("left" if signed > 0 else "right"),
            "changes": first is not None and last is not None and first != last, "first": first, "last": last}


def approach_type(bearing_deg: float | None, crossing_deg: float | None) -> str | None:
    """One of `APPROACH_TYPES`, or None when either angle is unknown.

    The defender is in front under 60 degrees of bearing, beside from 60 to 120 and behind beyond; the
    players run the same way under 60 degrees of crossing, across from 60 to 120 and head-on beyond. From
    behind is always chasing, and from the side running head-on counts as cutting across.
    """
    if bearing_deg is None or crossing_deg is None:
        return None
    if bearing_deg >= 120:
        return "chasing from behind"
    if bearing_deg >= 60:
        return "alongside" if crossing_deg < 60 else "cutting across from the side"
    if crossing_deg < 60:
        return "backing off in front"
    return "stepping in from the front" if crossing_deg < 120 else "head-on"


#: The hold, the phase between the approach and the challenge, by how long the defender stays within CHALLENGE_M before
#: the challenge (MT, 2026-11-20; named the hold 2026-11-23, so that "engagement" means only the whole on-ball engagement).
HOLD_TYPES = ("straight in", "short hold", "long hold")
#: The challenge by the defender's body angle to the carrier at the leg's closest point (MT, 2026-11-20).
CHALLENGE_TYPES = ("squared up", "side-on", "turned away")
LOW_HIPS = 0.85  # hip height, over the leg length, below which a challenge is marked low


def hold_type(hold_s: float | None) -> str | None:
    """One of `HOLD_TYPES`: a hold under 0.2s before the challenge is straight in, under 1s a short hold."""
    if hold_s is None:
        return None
    return "straight in" if hold_s < 0.2 else "short hold" if hold_s < 1.0 else "long hold"


def challenge_type(body_angle_deg: float | None) -> str | None:
    """One of `CHALLENGE_TYPES`, from the defender's body angle to the carrier: under 45 degrees squared up, to 135 side-on."""
    if body_angle_deg is None:
        return None
    return "squared up" if body_angle_deg < 45 else "side-on" if body_angle_deg <= 135 else "turned away"


def challenge_body(defender: np.ndarray, carrier: np.ndarray, at: int, leg: float) -> dict:
    """The defender's body at row `at`, the leg's closest point to the carrier's feet.

    Returns:
        `body_angle_deg` (0 squared up to the carrier, 90 side-on, 180 turned away, from `challenge_frame`),
        `hip_height` (from `challenge_measures`), `low` (hip height under `LOW_HIPS`), and `leg`: "near"
        when the reaching leg is on the carrier's side of the defender, "across" when it reaches across the body.
    """
    _, _, carrier_on_left, body = challenge_frame(defender, carrier, at)
    hip_height = challenge_measures(defender, at, leg)["hip_height"]
    gaps = np.linalg.norm(defender[at, LEG_POINTS][:, None] - carrier[at, FEET["l"] + FEET["r"]][None], axis=2)
    reaching = LEG_POINTS[int(np.nanargmin(np.where(np.isnan(gaps), np.inf, gaps)) // gaps.shape[1])]
    reaching_left = JOINTS[reaching].startswith("l")
    return {"body_angle_deg": body, "hip_height": hip_height, "low": hip_height < LOW_HIPS,
            "leg": "near" if reaching_left == carrier_on_left else "across"}


#: A challenge's outcome, in the order they are listed (MT, 2026-11-20: go with these for the moment).
OUTCOMES = ("won by the defender", "won by the defender's team", "disrupted", "foul", "carrier passed: completed",
            "carrier passed: not completed", "carrier shot", "carrier lost it, no regain credited",
            "carrier kept it, met again", "other")


def challenge_outcome(engagement_end: str | None, possession_end: str | None, pass_outcome: str | None,
                      last_spell: bool = True) -> str:
    """One of `OUTCOMES`, from the engagement's `end_type` and the carrier's linked possession.

    An engagement followed by another in the same possession (see `engagement_spells`) ended with
    the carrier still on the ball, as "carrier kept it, met again". Otherwise the engagement's
    own outcome comes first; where it has none, how the carrier's possession ended (and, for a
    pass, whether it was completed) decides.

    Args:
        engagement_end: the on-ball engagement's `end_type`, or None.
        possession_end: the linked player possession's end type (`associated_player_possession_end_type`).
        pass_outcome: that possession's `pass_outcome`, for a possession ending in a pass.
        last_spell: False for an engagement that another follows in the same possession.
    """
    if not last_spell:
        return "carrier kept it, met again"
    by_engagement = {EndType.DIRECT_REGAIN.label: "won by the defender",
                     EndType.INDIRECT_REGAIN.label: "won by the defender's team",
                     EndType.DIRECT_DISRUPTION.label: "disrupted", EndType.INDIRECT_DISRUPTION.label: "disrupted",
                     EndType.FOUL_COMMITTED.label: "foul"}
    if engagement_end in by_engagement:
        return by_engagement[engagement_end]
    if possession_end == EndType.PASS.label:
        return "carrier passed: completed" if pass_outcome == PassOutcome.SUCCESSFUL.label else "carrier passed: not completed"
    by_possession = {EndType.FOUL_SUFFERED.label: "foul", EndType.SHOT.label: "carrier shot",
                     EndType.POSSESSION_LOSS.label: "carrier lost it, no regain credited"}
    return by_possession.get(possession_end, "other")


def close_engagements(table: pl.DataFrame, max_m: float = CLOSE_M) -> pl.DataFrame:
    """Engagements whose `interplayer_distance_min` is below `max_m`, whatever their outcome."""
    return table.filter(pl.col("interplayer_distance_min") < max_m)


def load_bone_lengths(path: Path = BONE_LENGTHS, source: str = "all") -> dict[tuple[int, int], np.ndarray]:
    """Each player's usual bone lengths from one source of paper 005's table, per (match_id, player_id), in `BONE_NAMES` order.

    Raises:
        FileNotFoundError: if the table has not been built, naming the script that builds it.
    """
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} is missing; it is built by `uv run python papers/005-pose-clean-up/bone-lengths.py`")
    out = {}
    for (match_id, player_id), group in pl.read_parquet(path).filter(pl.col("source") == source).group_by("match_id", "player_id"):
        by_bone = dict(zip(group["bone"], group["length_m"]))
        out[(int(match_id), int(player_id))] = np.array([by_bone[b] if by_bone[b] is not None else np.nan for b in BONE_NAMES])
    return out


@dataclass(frozen=True)
class EngagementPose:
    """One engagement's cleaned pose and ball, every array row being pose frame `first_frame + i`.

    Attributes:
        start, end: rows of the physical start and of `frame_end`.
        defender, carrier: cleaned `PlayerPose`s spanning the window, NaN where missing;
            `carrier` is None when the engagement names no carrier.
        ball: (frames, 3), NaN where the frames table has no ball.
    """

    event_id: str
    first_frame: int
    start: int
    end: int
    defender: PlayerPose
    carrier: PlayerPose | None
    ball: np.ndarray


def aligned(poses: list[PlayerPose], match_id: int, period: int, player_id: int, first: int, n: int) -> PlayerPose:
    """One player's pose placed on rows `first` to `first + n - 1`, NaN where they have no pose."""
    points = np.full((n, len(JOINTS), 3), np.nan)
    error = np.full((n, len(JOINTS)), np.nan)
    for p in poses:
        lo, hi = max(p.first_frame, first), min(p.first_frame + len(p.points), first + n)
        if lo < hi:
            points[lo - first:hi - first] = p.points[lo - p.first_frame:hi - p.first_frame]
            error[lo - first:hi - first] = p.error[lo - p.first_frame:hi - p.first_frame]
    return PlayerPose(match_id, period, player_id, first, points, error)


def engagement_pose(table: pl.DataFrame, method: CleanMethod = WORKING_METHOD,
                    lengths: dict[tuple[int, int], np.ndarray] | None = None,
                    data_dir: DataDir = None) -> tuple[list[EngagementPose], pl.DataFrame]:
    """Load and clean the defender's and the carrier's pose, and the ball, for each engagement.

    Each window is read on its own, which filters the pose table to one or two row
    groups, so no period's pose is ever held whole.

    Args:
        table: rows from `engagement_table`.
        lengths: usual bone lengths per (match_id, player_id); from `load_bone_lengths`
            when the method fits bone lengths and none are given.

    Returns:
        The engagements that could be cleaned, and a table of those that could not,
        with `match_id`, `event_id` and `reason`. Event IDs repeat across matches, so
        an engagement is identified by both.
    """
    if method.fit_bones and lengths is None:
        lengths = load_bone_lengths()
    out, skipped = [], []
    for row in table.iter_rows(named=True):
        match_id, period, first, last = row["match_id"], row["period"], row["first"], row["last"]
        defender_id, carrier_id = row["player_id"], row["player_in_possession_id"]
        players = [p for p in (defender_id, carrier_id) if p is not None]
        if method.fit_bones and any((match_id, p) not in lengths for p in players):
            skipped.append((match_id, row["event_id"], "no bone lengths"))
            continue
        df = (scan_pose(data_dir).filter((pl.col("match_id") == match_id) & (pl.col("period") == period)
                                     & pl.col("frame").is_between(first, last) & pl.col("player_id").is_in(players))
              .collect())
        n = last - first + 1

        def cleaned(player_id: int) -> PlayerPose:
            raw = aligned(player_poses(df.filter(pl.col("player_id") == player_id)), match_id, period, player_id, first, n)
            return clean_pose(raw, method, lengths[(match_id, player_id)] if method.fit_bones else None)

        ball = np.full((n, 3), np.nan)
        frames = (scan_pose_frames(data_dir).filter((pl.col("match_id") == match_id) & (pl.col("period") == period)
                                                    & pl.col("frame").is_between(first, last))
                  .select("frame", "ball_data_x", "ball_data_y", "ball_data_z").drop_nulls().collect())
        ball[frames["frame"].to_numpy() - first] = frames.select("ball_data_x", "ball_data_y", "ball_data_z").to_numpy()
        out.append(EngagementPose(row["event_id"], first, row["start"] - first, row["end"] - first,
                                  cleaned(defender_id), cleaned(carrier_id) if carrier_id is not None else None, ball))
    return out, pl.DataFrame(skipped, schema={"match_id": pl.Int64, "event_id": pl.String, "reason": pl.String}, orient="row")


def hips_distance(defender: np.ndarray, carrier: np.ndarray) -> np.ndarray:
    """Per frame, the x–y distance between the two players' `midHip` (m)."""
    return np.linalg.norm(defender[:, J["midHip"], :2] - carrier[:, J["midHip"], :2], axis=1)


def foot_ball_distance(defender: np.ndarray, ball: np.ndarray) -> np.ndarray:
    """Per frame, the 3D distance from the defender's nearer foot point to the ball (m)."""
    feet = np.stack([defender[:, joints].mean(axis=1) for joints in FEET.values()], axis=1)
    with np.errstate(invalid="ignore"):
        return np.fmin(*np.linalg.norm(feet - ball[:, None], axis=2).T)


def anchor(distance: np.ndarray, start: int, end: int) -> int | None:
    """The row from `start` to `end` with the smallest distance, or None where none is known."""
    segment = distance[start:end + 1]
    if np.isnan(segment).all():
        return None
    return start + int(np.nanargmin(segment))


def drop_reason(defender: np.ndarray, carrier: np.ndarray | None, at: int | None,
                before: int = 6, after: int = 3) -> str | None:
    """Why an engagement cannot be used at anchor `at`, or None if it can.

    It needs the defender's complete pose from `before` rows before the anchor to
    `after` rows after, and the carrier's complete pose at the anchor.
    """
    if at is None:
        return "no anchor"
    if at - before < 0 or at + after >= len(defender):
        return "window edge"
    if np.isnan(defender[at - before:at + after + 1]).any():
        return "defender pose incomplete"
    if carrier is None or np.isnan(carrier[at]).any():
        return "carrier pose incomplete"
    return None


def challenge_frame(defender: np.ndarray, carrier: np.ndarray, at: int) -> tuple[np.ndarray, np.ndarray, bool, float]:
    """Put both players in the defender's facing frame at row `at`, with the carrier on the defender's right.

    The defender's `midHip` at `at` is the origin and their hips' facing direction is
    +x; every row gets the same transform, so movement is kept. Where the carrier's
    `midHip` at `at` is on the defender's left (+y), both players are mirrored.

    Returns:
        The defender's and carrier's poses, whether they were mirrored, and the angle
        between the defender's facing and the line to the carrier's `midHip` at `at`,
        in degrees: 0 when squared up to the carrier, 90 side-on, 180 facing away.
    """
    angle = facing_angle(defender[at])
    origin = defender[at, J["midHip"], :2]
    d, c = to_facing_frame(defender, origin, angle), to_facing_frame(carrier, origin, angle)
    mirrored = bool(c[at, J["midHip"], 1] > 0)
    if mirrored:
        d, c = mirror(d), mirror(c)
    x, y = c[at, J["midHip"], :2]
    return d, c, mirrored, float(np.degrees(np.arctan2(-y, x)))


def leg_length(lengths: np.ndarray) -> float:
    """A player's usual leg length, thigh plus shin, as the mean of the two sides (m).

    Args:
        lengths: usual bone lengths in SkillCorner's tree order, as `load_bone_lengths` gives them.
    """
    names = BONE_NAMES
    return float(np.mean([lengths[names.index(thigh)] + lengths[names.index(shin)] for thigh, shin in LEG_BONES]))


def challenge_measures(defender: np.ndarray, at: int, leg: float, span: int = 1) -> dict[str, float]:
    """The defender's posture around row `at`, each measure the median over rows `at - span` to `at + span`.

    - `hip_height`: `midHip` z above the lowest foot joint, over the leg length; about
      1 standing, lower when crouching, lunging or sliding.
    - `foot_reach`: the farther foot point's horizontal distance from `midHip`, over the
      leg length.
    - `stance_width`: the horizontal distance between the two foot points, over the leg length.
    - `trunk_lean_deg`: the angle of the line from `midHip` to `neck` from vertical.

    None depends on which way the player faces, so they need no facing frame. z is
    relative to each player's centroid, which suits measures within one pose.

    Args:
        leg: the player's usual leg length (m), from `leg_length`.
    """
    rows = defender[at - span:at + span + 1]
    hip = rows[:, J["midHip"]]
    feet = np.stack([rows[:, joints].mean(axis=1) for joints in FEET.values()], axis=1)
    lowest = rows[:, FEET["l"] + FEET["r"], 2].min(axis=1)
    trunk = rows[:, J["neck"]] - hip
    per_row = {
        "hip_height": (hip[:, 2] - lowest) / leg,
        "foot_reach": np.linalg.norm(feet[:, :, :2] - hip[:, None, :2], axis=2).max(axis=1) / leg,
        "stance_width": np.linalg.norm(feet[:, 0, :2] - feet[:, 1, :2], axis=1) / leg,
        "trunk_lean_deg": np.degrees(np.arctan2(np.linalg.norm(trunk[:, :2], axis=1), trunk[:, 2])),
    }
    return {name: float(np.median(per_row[name])) for name in MEASURES}


def rolling_median(values: np.ndarray, span: int = 1) -> np.ndarray:
    """The median over each frame and `span` frames either side; NaN where any of them is NaN or out of range."""
    out = np.full(len(values), np.nan)
    for t in range(span, len(values) - span):
        window = values[t - span:t + span + 1]
        if not np.isnan(window).any():
            out[t] = np.median(window)
    return out


# --- phases: approach, engagement and challenge ---------------------------------------


def closing_speed(distance: np.ndarray, fps: float) -> np.ndarray:
    """How fast a distance between two players falls, from the samples either side (m/s).

    Positive while the players close, negative while they separate, NaN at the ends and
    wherever a neighbour is missing.
    """
    out = np.full(len(distance), np.nan)
    out[1:-1] = -(distance[2:] - distance[:-2]) * fps / 2
    return out


def nearest_leg_distance(defender: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Per frame, the 3D distance from the defender's nearest leg point to the nearest target (m).

    Args:
        defender: (frames, joints, 3).
        targets: (frames, points, 3), such as the ball as one point or the carrier's foot joints.

    Leg points are the knees, ankles, heels and toes (`LEG_POINTS`); a missing joint or
    target is skipped, and a frame with none is NaN.
    """
    legs = defender[:, LEG_POINTS]
    gaps = np.linalg.norm(legs[:, :, None] - targets[:, None], axis=3)
    with np.errstate(invalid="ignore"):
        all_missing = np.isnan(gaps).all(axis=(1, 2))
        out = np.where(all_missing, np.nan, np.nanmin(np.where(np.isnan(gaps), np.inf, gaps), axis=(1, 2)))
    return out


def tracking_distance(tracking: pl.DataFrame, defender_id: int, carrier_id: int, first: int, last: int) -> pl.DataFrame:
    """The distance between two players at each tracking frame from `first` to `last`, and its closing speed.

    Args:
        tracking: rows of the `tracking` table with `player_id`, `frame`, `x`, `y` and
            `is_detected`, covering the frames.

    Returns:
        One row per tracking frame: `frame`, `distance_m` (null where either player has no
        position), `closing_m_s`, and `detected` (both positions detected rather than extrapolated).
    """
    frames = pl.DataFrame({"frame": np.arange(first, last + 1)}).with_columns(pl.col("frame").cast(pl.Int64))

    def player(pid: int, tag: str) -> pl.DataFrame:
        return (tracking.filter(pl.col("player_id") == pid)
                .select(pl.col("frame").cast(pl.Int64), pl.col("x").alias(f"x_{tag}"), pl.col("y").alias(f"y_{tag}"),
                        pl.col("is_detected").alias(f"det_{tag}")))

    both = frames.join(player(defender_id, "d"), on="frame", how="left").join(player(carrier_id, "c"), on="frame", how="left")
    distance = both.select(((pl.col("x_d") - pl.col("x_c")) ** 2 + (pl.col("y_d") - pl.col("y_c")) ** 2).sqrt()
                           ).to_series().to_numpy().astype(float)
    return pl.DataFrame({
        "frame": both["frame"], "distance_m": distance,
        "closing_m_s": closing_speed(distance, TRACKING_FPS),
        "detected": (both["det_d"] & both["det_c"]).fill_null(False),
    }).with_columns(pl.col("distance_m", "closing_m_s").fill_nan(None))


def engagement_timeline(e: EngagementPose, tracking: pl.DataFrame, leg: float) -> pl.DataFrame:
    """Per pose frame of an engagement's window, what the phases are read from.

    - `distance_m` and `closing_m_s`: between the two players, from tracking, each pose
      frame taking the tracking frame it falls in (`goalside`'s `tracking_frame`), with `detected` from both positions;
    - `pose_distance_m`: the x-y distance between the two players' `midHip`, from pose,
      which holds where tracking has extrapolated a player off the camera's view;
    - `leg_to_ball_m` and `leg_to_carrier_feet_m`: from the defender's nearest leg point
      to the ball, and to the carrier's nearest foot joint (`nearest_leg_distance`);
    - `ball_to_carrier_m` and `ball_to_defender_m`: the ball's x-y distance from each
      player's `midHip`; `ball_height_m`: the ball's z;
    - `hip_height`: `midHip` z above the lowest foot joint, over the leg length.

    Args:
        tracking: the `tracking` table's rows for the engagement's period and players.
        leg: the defender's usual leg length (m), from `leg_length`.
    """
    frames = np.arange(e.first_frame, e.first_frame + len(e.defender.points))
    track = tracking_distance(tracking, e.defender.player_id, e.carrier.player_id,
                              int(tracking_frame(frames[0])), int(tracking_frame(frames[-1])))
    d = e.defender.points
    lowest = d[:, FEET["l"] + FEET["r"], 2].min(axis=1)
    return (pl.DataFrame({
        "frame": frames, "t_s": (frames - (e.first_frame + e.start)) / POSE_FPS,
        "tracking_frame": tracking_frame(frames).astype(np.int64),
        "pose_distance_m": hips_distance(d, e.carrier.points),
        "leg_to_ball_m": nearest_leg_distance(d, e.ball[:, None]),
        "leg_to_carrier_feet_m": nearest_leg_distance(d, e.carrier.points[:, FEET["l"] + FEET["r"]]),
        "ball_to_carrier_m": np.linalg.norm(e.ball[:, :2] - e.carrier.points[:, J["midHip"], :2], axis=1),
        "ball_to_defender_m": np.linalg.norm(e.ball[:, :2] - d[:, J["midHip"], :2], axis=1),
        "ball_height_m": e.ball[:, 2],
        "hip_height": (d[:, J["midHip"], 2] - lowest) / leg,
    }).with_columns(pl.col("pose_distance_m", "leg_to_ball_m", "leg_to_carrier_feet_m", "ball_to_carrier_m", "ball_to_defender_m", "ball_height_m",
                           "hip_height").fill_nan(None))
            .join(track.rename({"frame": "tracking_frame"}), on="tracking_frame", how="left")
            .sort("frame"))


def combined_distance(timeline: pl.DataFrame, span: int = 2) -> np.ndarray:
    """Per pose frame, the distance between the players that the phase rules read.

    The pose `midHip` distance, averaged over `span` frames either side, where both
    players have pose on all of them; otherwise tracking's distance where both positions
    are detected; NaN where neither is known. Extrapolated tracking positions can be
    metres out, so they are never used.
    """
    pose = timeline["pose_distance_m"].fill_null(np.nan).to_numpy().astype(float)
    smoothed = np.full(len(pose), np.nan)
    for t in range(span, len(pose) - span):
        window = pose[t - span:t + span + 1]
        if not np.isnan(window).any():
            smoothed[t] = window.mean()
    tracked = np.where(timeline["detected"].fill_null(False).to_numpy(),
                       timeline["distance_m"].fill_null(np.nan).to_numpy().astype(float), np.nan)
    return np.where(np.isnan(smoothed), tracked, smoothed)


def engagement_spells(t: np.ndarray, distance: np.ndarray, possession: tuple[float, float] | None = None,
                      gap_s: float = SPELL_GAP_S, ball_to_carrier: np.ndarray | None = None) -> list[tuple[int, int]]:
    """The separate meetings of two players in a window, as (first, last) frame indices.

    A meeting is a spell of `distance` under `CHALLENGE_M`, with spells merged when the next
    starts less than `gap_s` after the last one ends, or when no frame between them is over
    `CHALLENGE_M` (missing distances do not part the players). With `possession`, only the
    meetings overlapping the carrier's possession and starting before it ends are kept, so a
    meeting that starts as the possession ends, with no hold, is not one. With `ball_to_carrier`
    as well, a meeting is kept only if, from the possession's start and before its end, it has
    a frame with the ball not more than `BALL_HOLD_M` from the carrier (a missing ball counts
    as near), where `phase_bounds` starts the hold (MT, 2026-11-25).
    """
    with np.errstate(invalid="ignore"):
        below = np.flatnonzero(distance < CHALLENGE_M)
    out: list[tuple[int, int]] = []
    for spell in np.split(below, np.flatnonzero(np.diff(below) != 1) + 1) if len(below) else []:
        a, b = int(spell[0]), int(spell[-1])
        if out:
            with np.errstate(invalid="ignore"):
                apart = (distance[out[-1][1] + 1:a] > CHALLENGE_M).any()
            if t[a] - t[out[-1][1]] < gap_s or not apart:
                out[-1] = (out[-1][0], b)
                continue
        out.append((a, b))
    if possession is not None:
        out = [(a, b) for a, b in out if t[b] >= possession[0] and t[a] < possession[1]]
        if ball_to_carrier is not None:
            first = int(np.searchsorted(t, possession[0]))
            near = []
            for a, b in out:
                with np.errstate(invalid="ignore"):
                    ok = np.flatnonzero(~(ball_to_carrier[max(a, first):b + 1] > BALL_HOLD_M)) + max(a, first)
                if len(ok) and t[ok[0]] < possession[1]:
                    near.append((a, b))
            out = near
    return out


def phase_bounds(t: np.ndarray, distance: np.ndarray, leg_to_feet: np.ndarray, ball_to_carrier: np.ndarray, *,
                 possession: tuple[float, float] | None = None, defender_possession_ends: Sequence[float] = (),
                 pass_played: float | None = None, leg_to_ball: np.ndarray | None = None,
                 ball_height: np.ndarray | None = None, spell: int = 0,
                 leg_far_m: float = LEG_FAR_M, reach_m: float = REACH_M,
                 challenge_ball_m: float = CHALLENGE_BALL_M, fps: float = POSE_FPS) -> dict:
    """The approach, engagement and challenge of one engagement by the phase rules, in the times of `t`.

    A carrier's possession can hold several engagements with the same defender, one per
    meeting from `engagement_spells`; `spell` picks which, and the result's `spells` says how
    many there are, so a caller asks for each in turn.

    Tenth draft (MT, 2026-11-29, from MT's marks and review notes):
    - **hold:** starts when `distance` falls under `CHALLENGE_M`, at the start of the
      meeting (the first meeting no earlier than the carrier's possession starts, or than a
      teammate's pass to the carrier is played, given `pass_played`), and, with
      `possession`, no earlier than the ball is within `BALL_HOLD_M` of the carrier, and runs to the
      challenge, or to the engagement's end without one. An
      engagement followed by another ends when `distance` is next over `CHALLENGE_M`; the
      last ends at the carrier's possession end when that falls in the window, and otherwise
      when `distance` is next over `CHALLENGE_M` after its meeting (the last frame, with
      `challenge_censored`, if neither);
    - **the carrier has the ball:** `no_possession` is set, with no phases, if no spell
      within `CHALLENGE_M` overlaps the carrier's possession, or one of the defender's own
      possessions ended between `DEFENDER_HAD_BALL_S` before the approach (or the
      hold, without one) and the engagement's end;
    - **approach:** ends where the hold starts, and starts at the latest of the end of
      the last frame not closing faster than `CLOSING_M_S`, the end of the last frame with
      the ball more than `BALL_NEAR_M` from the carrier, and the end of the previous
      engagement; `approach_start` is None if those leave none, and `approach_censored` is
      set if nothing stopped it within the window;
    - **challenge:** the last time the defender's leg closes on the carrier's feet from
      beyond `leg_far_m` to within `reach_m`, starting before the carrier's possession
      ends, in which the leg also comes within `challenge_ball_m` of the ball. It starts at
      the frame after the leg was last beyond `leg_far_m` and ends at the earlier of the leg
      next beyond it and `AFTER_POSSESSION_S` after the possession end. The engagement ends
      with it. A leg that closes in without reaching `reach_m` is not a challenge, and
      without one the hold runs to the engagement's end;
    - **a leg already in when the carrier gets the ball:** a closing that starts before the
      hold (the hips within `CHALLENGE_M` before it may start) and is still within
      `leg_far_m` when it starts counts, reaching `reach_m` from the hold start on, and
      its challenge starts with the hold. If the defender's leg is nearer the ball
      than the carrier's hips are when the leg goes in, at or before the carrier's
      possession starts, it is a contest for a loose ball and is passed over;
    - **aerial ball:** if the ball is above `AERIAL_M` at the leg's closest approach (in the
      challenge, or in the hold when there is none), `aerial` is set with no phases;
    - **too small to count:** in a possession with several meetings, one with no challenge in
      which the defender's leg never comes within `leg_far_m` of the carrier's feet is not an
      engagement, and `not_close` is set with no phases (MT, 2026-11-20).

    Args:
        t: seconds per frame; distance: from `combined_distance`; leg_to_feet: the
            defender's nearest leg point to the carrier's nearest foot; ball_to_carrier: the
            ball's distance from the carrier's hips.
        possession: the carrier's linked possession as (start, end) in the times of `t`.
        pass_played: when the teammate's pass that the carrier's possession starts by
            receiving was played, in the times of `t`; the engagement may start from then
            (MT, 2026-11-20). None when the possession does not start with a teammate's pass.
        defender_possession_ends: the end times of the defender's own possessions.
        leg_to_ball: the defender's nearest leg point to the ball; without it the ball check
            is skipped, as it is for a challenge with no ball in any of its frames.
        ball_height: the ball's z; without it the aerial check is skipped.
        spell: which of the possession's engagements, counting from 0.
        leg_far_m, reach_m, challenge_ball_m: the challenge's thresholds, for testing how much
            the result depends on them.

    Returns:
        A dict with `approach_start`, `approach_end` (the hold start), `challenge_start`,
        `challenge_end` (None without a challenge), `engagement_end`, `closest_leg_m`, the
        flags `challenge`, `no_possession`, `aerial`, `not_close`, `approach_censored` and
        `challenge_censored`, and `spell` and `spells`.
    """
    times = ("approach_start", "approach_end", "challenge_start", "challenge_end", "engagement_end")
    out = dict.fromkeys((*times, "closest_leg_m"))
    out.update(approach_censored=False, challenge_censored=False, challenge=False, no_possession=False, aerial=False,
               not_close=False)
    spells = engagement_spells(t, distance)
    possession_end, received = None, -1
    if possession is not None and spells:
        # an earlier meeting, before the carrier's possession or the pass to the carrier, is passed over
        possession_start, possession_end = possession
        earliest = possession_start if pass_played is None else min(pass_played, possession_start)
        received = int(np.searchsorted(t, possession_start))
        spells = engagement_spells(t, distance, (earliest, possession_end), ball_to_carrier=ball_to_carrier)
        if not spells:
            out.update(no_possession=True, spell=spell, spells=0)
            return out
    out.update(spell=spell, spells=len(spells))
    if spell >= len(spells):
        return out
    s0, s1 = spells[spell]
    e0 = s0
    if possession is not None and spell == 0:
        # the engagement starts no earlier than the carrier's possession or the pass to the carrier, even when the
        # players are already close
        e0 = max(e0, min(int(np.searchsorted(t, earliest)), s1))
    if possession is not None:
        # and no earlier than the ball is within BALL_HOLD_M of the carrier (MT, 2026-11-25; 2.5 m from 2026-11-29)
        with np.errstate(invalid="ignore"):
            near = np.flatnonzero(~(ball_to_carrier[e0:s1 + 1] > BALL_HOLD_M))
        e0 += int(near[0]) if len(near) else 0
    with np.errstate(invalid="ignore"):
        apart = np.flatnonzero(distance[s1 + 1:] > CHALLENGE_M)
    e1 = s1 + 1 + int(apart[0]) if len(apart) else len(t) - 1
    censored = not len(apart)
    last = e1  # the last frame a challenge may reach
    if possession is not None and spell == len(spells) - 1 and possession_end <= t[-1]:
        e1, censored = min(int(np.searchsorted(t, possession_end)), len(t) - 1), False
        last = min(int(np.searchsorted(t, possession_end + AFTER_POSSESSION_S)), len(t) - 1)

    closing = closing_speed(distance, fps)
    if not np.isnan(distance[0]):
        closing[0] = closing[1]  # the window's edge is not a stop
    previous = 0 if spell == 0 else spells[spell - 1][1] + 1  # the approach starts no earlier than the last meeting ends
    with np.errstate(invalid="ignore"):
        stopped = np.flatnonzero(~(closing[previous:e0] > CLOSING_M_S)) + previous
        ball_far = np.flatnonzero(ball_to_carrier[previous:e0] > BALL_NEAR_M) + previous
    a0 = max(int(stopped[-1]) + 1 if len(stopped) else previous, int(ball_far[-1]) + 1 if len(ball_far) else previous)
    # the defender's own possession ending at any point from just before the approach to the engagement's end: roles swapped
    run_up = t[min(a0, e0)] - DEFENDER_HAD_BALL_S
    if any(run_up <= end < t[e1] for end in defender_possession_ends):
        out["no_possession"] = True
        return out
    out.update(approach_end=float(t[e0]), engagement_end=float(t[e1]), challenge_censored=censored)
    if a0 < e0:
        out.update(approach_start=float(t[a0]), approach_censored=spell == 0 and not len(stopped) and not len(ball_far))

    # the leg is followed from the first hips spell's start, so a closing already under way at the engagement start is
    # seen; `leg` and the indices into it count from s0, and `e` is the engagement start within them
    leg = leg_to_feet[s0:last + 1]
    e = e0 - s0
    engagement_leg = leg[e:e1 - s0 + 1]
    if np.isnan(engagement_leg).all():
        return out
    closest = e + int(np.nanargmin(engagement_leg))
    with np.errstate(invalid="ignore"):
        near = np.flatnonzero(leg <= reach_m)
        far = np.flatnonzero(leg > leg_far_m)
    # each closing starts on the frame after the leg was last beyond leg_far_m; the latest one that passes is taken
    starts = sorted({int(far[j]) + 1 for j in np.searchsorted(far, near) - 1 if j >= 0})
    for start in reversed(starts):
        if possession_end is not None and t[s0 + start] >= possession_end:
            continue
        with np.errstate(invalid="ignore"):
            far_after = np.flatnonzero(leg[start:] > leg_far_m)
        end = start + int(far_after[0]) if len(far_after) else len(leg) - 1
        if start < e:
            if end <= e:  # the leg was back beyond leg_far_m by the time the carrier had the ball
                continue
            with np.errstate(invalid="ignore"):
                if not (leg[e:end + 1] <= reach_m).any():  # reaching the feet only before the carrier had the ball
                    continue
        if s0 + start <= received and leg_to_ball is not None and leg_to_ball[s0 + start] < ball_to_carrier[s0 + start]:
            continue  # the leg went in nearer the ball than the carrier was: a loose ball
        first = max(start, e)
        if leg_to_ball is not None:
            ball = leg_to_ball[s0 + first:s0 + end + 1]
            if not np.isnan(ball).all() and np.nanmin(ball) > challenge_ball_m:
                continue
        closest = first + int(np.nanargmin(leg[first:end + 1]))
        out.update(challenge=True, challenge_start=float(t[s0 + first]), challenge_end=float(t[s0 + end]),
                   engagement_end=float(t[s0 + end]))
        break
    out["closest_leg_m"] = float(leg[closest])
    if ball_height is not None and ball_height[s0 + closest] > AERIAL_M:
        out.update(dict.fromkeys(times), challenge=False, aerial=True)
    elif len(spells) > 1 and not out["challenge"] and not leg[closest] <= leg_far_m:
        out.update(dict.fromkeys(times), not_close=True)
    return out


def engagement_tracking(row: dict, data_dir: DataDir = None) -> pl.DataFrame:
    """The defender's and the carrier's tracking over an engagement's window, one tracking frame beyond each end."""
    return (scan_tracking(data_dir).filter(
        (pl.col("match_id") == row["match_id"]) & (pl.col("period") == row["period"])
        & pl.col("frame").is_between(int(tracking_frame(row["first"])) - 1, int(tracking_frame(row["last"])) + 1)
        & pl.col("player_id").is_in([row["player_id"], row["player_in_possession_id"]])).collect())


def phase_inputs(row: dict, timeline: pl.DataFrame, own_possession_ends: pl.DataFrame) -> tuple[tuple, dict]:
    """The arguments `phase_bounds` takes for one engagement, in seconds from SkillCorner's physical start.

    Args:
        row: the engagement's row from `engagement_table`.
        timeline: its `engagement_timeline`.
        own_possession_ends: `possession_ends()`, from which the defender's own are taken.

    Returns:
        `phase_bounds`'s positional arguments and its keyword arguments other than `spell` and
        the thresholds.
    """
    fps = POSE_FPS

    def series(name: str) -> np.ndarray:
        return timeline[name].fill_null(np.nan).to_numpy().astype(float)

    possession = (None if row["reception"] is None or row["possession_end"] is None else
                  ((row["reception"] - row["start"]) / fps, (row["possession_end"] - row["start"]) / fps))
    defender_ends = ((own_possession_ends.filter(
        (pl.col("match_id") == row["match_id"]) & (pl.col("period") == row["period"])
        & (pl.col("player_id") == row["player_id"]) & pl.col("end").is_between(row["first"], row["last"]))["end"]
        - row["start"]) / fps).to_list()
    pass_played = None if row.get("pass_played") is None else (row["pass_played"] - row["start"]) / fps
    args = (timeline["t_s"].to_numpy(), combined_distance(timeline), series("leg_to_carrier_feet_m"),
            series("ball_to_carrier_m"))
    kwargs = {"possession": possession, "pass_played": pass_played, "defender_possession_ends": defender_ends,
              "leg_to_ball": series("leg_to_ball_m"), "ball_height": series("ball_height_m")}
    return args, kwargs


def possession_phases(args: tuple, kwargs: dict) -> list[dict]:
    """`phase_bounds` for every engagement in one carrier's possession, one per meeting (see `engagement_spells`)."""
    first = phase_bounds(*args, **kwargs)
    return [first] + [phase_bounds(*args, **kwargs, spell=k) for k in range(1, first["spells"])]


def engagement_categories(bounds: dict, timeline: pl.DataFrame, e: EngagementPose, leg: float) -> dict:
    """One kept engagement's approach type and angles, hold type, and, with a challenge, challenge type and body.

    The approach's angles are taken over the rules' approach, or its last `APPROACH_WINDOW_S`
    when it is longer, and are None, with no approach
    type, for an engagement without one; the hold type from the hold's length, from its start to the challenge,
    or to the engagement's end without one; the challenge's body at the leg's closest point
    to the carrier's feet.

    Args:
        bounds: one of `phase_bounds`'s results, with an engagement (`approach_end` set).
        timeline: the engagement's `engagement_timeline`.
        e: its pose.
        leg: the defender's `leg_length`.
    """
    t = timeline["t_s"].to_numpy()
    if bounds["approach_start"] is None:  # no approach, so no approach category (MT, 2026-11-25)
        angles = {"bearing_deg": None, "crossing_deg": None, "side": None, "changes": False, "first": None, "last": None}
    else:
        start = max(bounds["approach_start"], bounds["approach_end"] - APPROACH_WINDOW_S)
        angles = approach_angles(e.defender.points[:, J["midHip"], :2], e.carrier.points[:, J["midHip"], :2],
                                 (t >= start) & (t <= bounds["approach_end"]))
    body = dict.fromkeys(("body_angle_deg", "hip_height", "low", "leg"))
    if bounds["challenge"]:
        window = (t >= bounds["challenge_start"]) & (t <= bounds["challenge_end"])
        leg_gap = np.where(window, timeline["leg_to_carrier_feet_m"].fill_null(np.nan).to_numpy().astype(float), np.nan)
        body = challenge_body(e.defender.points, e.carrier.points, int(np.nanargmin(leg_gap)), leg)
    hold_s = (bounds["challenge_start"] if bounds["challenge"] else bounds["engagement_end"]) - bounds["approach_end"]
    return {"approach_type": approach_type(angles["bearing_deg"], angles["crossing_deg"]),
            "bearing_deg": angles["bearing_deg"], "crossing_deg": angles["crossing_deg"], "side": angles["side"],
            "approach_changes": angles["changes"], "approach_first": angles["first"], "approach_last": angles["last"],
            "hold_type": hold_type(hold_s), "hold_s": hold_s,
            "challenge_type": challenge_type(body["body_angle_deg"]) if bounds["challenge"] else None, **body}
