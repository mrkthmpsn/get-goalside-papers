"""Measures and tables for comparing pose clean-up methods, for `pose-clean-up-ai.md`.

The clean-up itself is `goalside.skillcorner.clean`: `CleanMethod`, `clean_pose` and the
steps it runs. This module holds what only the paper needs to judge it:

- the measures (limb and knee-or-elbow angle zigzag, bones against their usual length,
  how far each body part moved, and the kicking foot's peak speed);
- `method_grid` and `method_table`, a grid of `CleanMethod` variants and their settings;
- `glitch_threshold_table`, each glitch check's 99th percentile per body part;
- the comparison tables, each one row per method, frame set, measure and statistic.

The data has no ground truth, so no single measure says which method is right, and the
tables are read together.
"""

import itertools
import warnings
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields, replace

import numpy as np
import polars as pl

from goalside.skillcorner.clean import (
    BONE_NAMES, JOINT_INDEX, BoneSource, CleanMethod, GlitchThresholds, JointStatus, PlayerPose, bone_lengths,
    clean_pose, glitch_measures, select_bone_frames, usual_error,
)
from goalside.skillcorner.constants import POSE_FPS
from goalside.skillcorner.skeleton import BODY_PARTS, JOINTS, PARTS, ROOT

# --- the body the measures look at ----------------------------------------------------

LIMBS = (("Hip", "Knee"), ("Knee", "Ankle"), ("Shoulder", "Elbow"), ("Elbow", "Wrist"))
#: The joints the limb zigzag examines, each taken relative to `midHip`.
LIMB_JOINTS = tuple(f"{side}{joint}" for side in "lr" for joint in ("Knee", "Ankle", "Elbow", "Wrist", "BigToe", "Heel"))
#: (proximal, joint, distal) triples whose angle at the middle joint the angle zigzag examines: knees and elbows.
LIMB_ANGLES = tuple(tuple(f"{side}{joint}" for joint in triple) for side in "lr"
                    for triple in (("Hip", "Knee", "Ankle"), ("Shoulder", "Elbow", "Wrist")))
#: The bones of the four limb segments on each side.
LIMB_BONES = tuple((f"{side}{a}", f"{side}{b}") for side in "lr" for a, b in LIMBS)
#: (left, right) pairs of `LIMB_BONES`.
LIMB_PAIRS = tuple(((f"l{a}", f"l{b}"), (f"r{a}", f"r{b}")) for a, b in LIMBS)
#: The joints averaged into each foot.
FEET = {side: tuple(f"{side[0]}{joint}" for joint in ("Ankle", "Heel", "BigToe", "SmallToe")) for side in ("left", "right")}
#: The columns of each body part, in `JOINTS` order.
PART_COLUMNS = {part: [i for i, joint in enumerate(JOINTS) if BODY_PARTS[joint] == part] for part in PARTS}


def bone_position(bone: tuple[str, str]) -> int:
    """A tree bone's position in `TREE` order."""
    return BONE_NAMES.index(f"{bone[0]}-{bone[1]}")


LIMB_BONE_POSITIONS = [bone_position(bone) for bone in LIMB_BONES]

# --- measures -------------------------------------------------------------------------


def joint_angles(points: np.ndarray) -> np.ndarray:
    """The knee and elbow angles in degrees, (frames, 4); 180° is a straight limb."""
    out = []
    for a, b, c in LIMB_ANGLES:
        u = points[:, JOINT_INDEX[a]] - points[:, JOINT_INDEX[b]]
        v = points[:, JOINT_INDEX[c]] - points[:, JOINT_INDEX[b]]
        cosine = np.sum(u * v, axis=1) / (np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1))
        out.append(np.degrees(np.arccos(np.clip(cosine, -1, 1))))
    return np.stack(out, axis=1)


def limb_zigzag(points: np.ndarray) -> np.ndarray:
    """Per frame, the largest second difference of a limb joint's position relative to `midHip` (m).

    NaN on the first and last frame and wherever a neighbour is missing.
    """
    relative = points[:, [JOINT_INDEX[j] for j in LIMB_JOINTS]] - points[:, [JOINT_INDEX[ROOT]]]
    out = np.full(len(points), np.nan)
    with np.errstate(invalid="ignore"):
        out[1:-1] = np.linalg.norm(relative[2:] - 2 * relative[1:-1] + relative[:-2], axis=2).max(axis=1)
    return out


def angle_zigzag(points: np.ndarray) -> np.ndarray:
    """Per frame, the largest second difference of a knee or elbow angle (degrees)."""
    angles = joint_angles(points)
    out = np.full(len(points), np.nan)
    with np.errstate(invalid="ignore"):
        out[1:-1] = np.abs(angles[2:] - 2 * angles[1:-1] + angles[:-2]).max(axis=1)
    return out


def bone_off_usual(points: np.ndarray, usual: np.ndarray, bones: Sequence[tuple[str, str]] | None = None) -> np.ndarray:
    """Per frame, the largest relative difference of a bone from its usual length.

    Args:
        usual: usual lengths in `TREE` order.
        bones: the tree bones to examine; `LIMB_BONES` by default.
    """
    positions = [bone_position(b) for b in bones] if bones is not None else LIMB_BONE_POSITIONS
    lengths = bone_lengths(points)[:, positions]
    with np.errstate(invalid="ignore"):
        return np.abs(lengths / usual[positions] - 1).max(axis=1)


def moved_by_part(raw: np.ndarray, cleaned: np.ndarray) -> dict[str, np.ndarray]:
    """Per frame, the median distance (cm) each body part's joints moved from their raw positions."""
    moved = np.linalg.norm(cleaned - raw, axis=2) * 100
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # frames with the part missing
        for part, columns in PART_COLUMNS.items():
            out[part] = np.nanmedian(moved[:, columns], axis=1)
    return out


def peak_foot_speed(points: np.ndarray, side: str, at: int, span: int = 3) -> float:
    """The peak horizontal speed (m/s) of a foot from `at - span` to `at + span`.

    The foot is the mean of its ankle, heel and toes, as `samples.classify_kicking_foot`
    takes it, and speed is the frame-to-frame displacement times the pose frame rate.
    """
    foot = points[:, [JOINT_INDEX[j] for j in FEET[side]], :2].mean(axis=1)
    window = foot[at - span: at + span + 1]
    return float(np.nanmax(np.linalg.norm(np.diff(window, axis=0), axis=1)) * POSE_FPS)


def relative_spread(lengths: np.ndarray) -> np.ndarray:
    """Per bone, the interquartile range of its per-frame lengths over their median."""
    q1, q2, q3 = np.nanpercentile(lengths, [25, 50, 75], axis=0)
    return (q3 - q1) / q2


def left_right_difference(usual: np.ndarray) -> np.ndarray:
    """For each left/right pair of limb bones, |left − right| over their mean."""
    pairs = [(bone_position(left), bone_position(right)) for left, right in LIMB_PAIRS]
    return np.array([abs(usual[l] - usual[r]) / ((usual[l] + usual[r]) / 2) for l, r in pairs])


# --- method grids ---------------------------------------------------------------------


def effective(method: CleanMethod) -> CleanMethod:
    """`method` with every setting that has no effect reset to its default.

    The polynomial order does nothing without smoothing, thresholds nothing without
    dropping, gap limits and fill kind nothing without filling, and the bone source
    nothing without the bone-length fit.
    """
    default = CleanMethod()
    changes = {}
    if method.window is None:
        changes["order"] = default.order
    if not method.drop_glitches:
        changes["thresholds"] = default.thresholds
    if not method.fill:
        changes |= {"max_gap": default.max_gap, "fill_kind": default.fill_kind}
    if not method.fit_bones:
        changes |= {"bone_source": default.bone_source, "fit_order": default.fit_order}
    return replace(method, **changes, name="")


def method_grid(**axes: list) -> list[CleanMethod]:
    """Every combination of the `CleanMethod` settings given as lists, once each.

    `method_grid(window=[None, 5, 7, 9, 11])` gives raw pose and four smoothing windows.
    Settings not given keep their defaults, invalid combinations are skipped with a
    warning, and combinations differing only in a setting with no effect are kept once.
    """
    allowed = {f.name for f in fields(CleanMethod)} - {"name"}
    unknown = set(axes) - allowed
    if unknown:
        raise ValueError(f"not CleanMethod settings: {sorted(unknown)}")
    out, seen, invalid = [], set(), 0
    for values in itertools.product(*axes.values()):
        try:
            method = effective(CleanMethod(**dict(zip(axes, values))))
        except ValueError:
            invalid += 1
            continue
        if method.name not in seen:
            seen.add(method.name)
            out.append(method)
    if invalid:
        warnings.warn(f"method_grid skipped {invalid} invalid combination(s)", stacklevel=2)
    return out


#: What has to exist before a bone source gives lengths, by source name prefix.
SOURCE_NEEDS = {"first": "pose, as read", "random": "pose, whole match", "all": "pose, whole match",
                "speed": "tracking speed, whole match", "ordinary": "ordinary-movement frames, whole match"}


def source_needs(source: BoneSource) -> str:
    """What has to exist before `source` gives lengths; marked sources are named for their marking."""
    for prefix, needs in SOURCE_NEEDS.items():
        if source.name.startswith(prefix):
            return needs
    return "marked frames, whole match"


def method_table(methods: list[CleanMethod]) -> pl.DataFrame:
    """One row per method: its `method` name and every setting as a column, null where it has no effect."""
    rows = []
    for m in methods:
        row = {"method": m.name, "window": m.window, "order": m.order if m.window is not None else None,
               "drop_collapsed": m.drop_collapsed, "drop_glitches": m.drop_glitches, "fill": m.fill,
               "fill_kind": m.fill_kind if m.fill else None, "fit_bones": m.fit_bones,
               "fit_order": m.fit_order if m.fit_bones else None}
        for name, values in asdict(m.thresholds).items():
            row[f"{name}.on"] = (values is not None) if m.drop_glitches else None
            row |= {f"{name}.{part}": (float(v) if m.drop_glitches else None) for part, v in (values or {}).items()}
        row |= {f"max_gap.{part}": (v if m.fill else None) for part, v in m.max_gap.items()}
        source = m.bone_source
        row |= {f"bone_source_{k}": (v if m.fit_bones else None) for k, v in
                {"name": source.name, "kind": source.kind, "needs": source_needs(source),
                 "seconds": float(source.seconds) if source.kind in ("first", "random") else None,
                 "seed": source.seed if source.kind == "random" else None,
                 "statistic": source.statistic}.items()}
        rows.append(row)
    return pl.DataFrame(rows, infer_schema_length=None)


# --- glitch thresholds ----------------------------------------------------------------


def player_errors(poses: list[PlayerPose], masks: list[np.ndarray]) -> dict[tuple[int, int], np.ndarray]:
    """Each player's usual `p90_mae_cm` per joint, over the frames selected from each of their poses."""
    by_player: dict[tuple[int, int], list[np.ndarray]] = {}
    for pose, mask in zip(poses, masks):
        by_player.setdefault((pose.match_id, pose.player_id), []).append(pose.error[mask])
    return {key: usual_error(np.concatenate(errors)) for key, errors in by_player.items()}


def glitch_threshold_table(poses: list[PlayerPose], frames: list[np.ndarray], quantile: float = 0.99) -> pl.DataFrame:
    """Each glitch check's `quantile` per body part, over the frames selected from each pose.

    The error ratio divides by each player's median error radius per joint, over every
    selected frame of that player's poses.

    Returns:
        One row per check and body part: `check`, `part`, `value`, and `n`, the joint-frames behind it.
    """
    errors = player_errors(poses, frames)
    values: dict[str, list[np.ndarray]] = {check: [] for check in GlitchThresholds.CHECKS}
    for pose, mask in zip(poses, frames):
        measures = glitch_measures(pose.points, pose.error, errors[(pose.match_id, pose.player_id)])
        for check in GlitchThresholds.CHECKS:
            values[check].append(measures[check][mask])
    rows = []
    for check in GlitchThresholds.CHECKS:
        stacked = np.concatenate(values[check])
        for part, columns in PART_COLUMNS.items():
            x = stacked[:, columns].ravel()
            x = x[~np.isnan(x)]
            if len(x):
                rows.append({"check": check, "part": part, "value": float(np.quantile(x, quantile)), "n": len(x)})
    return pl.DataFrame(rows, schema={"check": pl.String, "part": pl.String, "value": pl.Float64, "n": pl.Int64})


# --- comparison tables ----------------------------------------------------------------

#: Bone lengths by (bone source name, match_id, player_id), in `TREE` order.
Lengths = dict[tuple[str, int, int], np.ndarray]

#: The columns of every comparison table.
SCHEMA = {"method": pl.String, "set": pl.String, "measure": pl.String, "statistic": pl.String, "value": pl.Float64}

QUANTILES = (0.5, 0.9, 0.99)


@dataclass(frozen=True)
class Kick:
    """A kick to measure: the kicker's pose around it, which foot kicked, and the row of the kick."""

    pose: PlayerPose
    side: str
    at: int


def summarise(method: str, set_name: str | None, measure: str, values: np.ndarray,
              quantiles: Sequence[float] = QUANTILES) -> list[dict]:
    """Rows for the quantiles and count of `values`, ignoring NaN."""
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    rows = [{"method": method, "set": set_name, "measure": measure, "statistic": f"p{round(q * 100)}",
             "value": float(np.quantile(v, q)) if len(v) else None} for q in quantiles]
    return rows + [{"method": method, "set": set_name, "measure": measure, "statistic": "n", "value": float(len(v))}]


def table(rows: list[dict]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=SCHEMA)


def lengths_for(method: CleanMethod, pose: PlayerPose, lengths: Lengths | None) -> tuple[np.ndarray | None, bool]:
    """The bone lengths `method` fits this player to, and whether it can run at all."""
    if not method.fit_bones:
        return None, True
    found = (lengths or {}).get((method.bone_source.name, pose.match_id, pose.player_id))
    return found, found is not None and not np.isnan(found).any()


def skipped_row(method: str, set_name: str | None, count: int) -> dict:
    return {"method": method, "set": set_name, "measure": "skipped, no bone lengths", "statistic": "count",
            "value": float(count)}


def bone_source_table(poses: list[PlayerPose], sources: list[BoneSource],
                      marks: dict[str, dict[tuple[int, int, int], np.ndarray]] | None = None) -> pl.DataFrame:
    """Every player's usual bone lengths from each source, one row per player, source and bone.

    Args:
        poses: whole matches' poses, any number of players.
        sources: the bone sources to compare.
        marks: for `"marked"` sources, a boolean per frame keyed by the source's label and
            then (match_id, period, player_id); a pose with no entry has no marked frames.

    Returns:
        `match_id`, `player_id`, `source`, `kind`, `needs`, `bone`, `length_m`, `spread`
        (the interquartile range of the per-frame lengths over their median), `frames`,
        and `periods`: the relative difference between the lengths from each of the
        player's first two periods, for sources that span the match (null otherwise).
    """
    by_player: dict[tuple[int, int], list[PlayerPose]] = {}
    for pose in sorted(poses, key=lambda p: (p.match_id, p.player_id, p.period, p.first_frame)):
        by_player.setdefault((pose.match_id, pose.player_id), []).append(pose)
    empty = np.full(len(BONE_NAMES), np.nan)
    rows = []
    for (match_id, player_id), group in by_player.items():
        for source in sources:
            marked = None
            if source.kind == "marked":
                by_key = (marks or {}).get(source.label, {})
                marked = [by_key.get((p.match_id, p.period, p.player_id), np.zeros(len(p.points), dtype=bool))
                          for p in group]
            masks = select_bone_frames(source, group, marked)
            per_pose = [bone_lengths(p.points[m]) for p, m in zip(group, masks)]
            lengths = np.concatenate(per_pose)
            count = len(lengths)
            statistic = np.median if source.statistic == "median" else np.mean
            usual = statistic(lengths, axis=0) if count else empty
            spread = relative_spread(lengths) if count >= 4 else empty
            periods = empty
            if source.kind in ("all", "marked") and len(per_pose) >= 2 and all(len(x) for x in per_pose[:2]):
                periods = np.abs(statistic(per_pose[0], axis=0) / statistic(per_pose[1], axis=0) - 1)
            rows += [{"match_id": match_id, "player_id": player_id, "source": source.name, "kind": source.kind,
                      "needs": source_needs(source), "bone": bone, "length_m": float(u), "spread": float(s),
                      "frames": count, "periods": None if np.isnan(d) else float(d)}
                     for bone, u, s, d in zip(BONE_NAMES, usual, spread, periods)]
    return pl.DataFrame(rows, schema={"match_id": pl.Int64, "player_id": pl.Int64, "source": pl.String, "kind": pl.String,
                                      "needs": pl.String, "bone": pl.String, "length_m": pl.Float64,
                                      "spread": pl.Float64, "frames": pl.Int64, "periods": pl.Float64}).with_columns(
        pl.col("length_m", "spread").fill_nan(None))


def bone_source_summary(bones: pl.DataFrame, reference: str = "all") -> pl.DataFrame:
    """One row per player and source from `bone_source_table`, over the limb bones.

    Returns:
        `match_id`, `player_id`, `source`, `kind`, `needs`, `frames`, and the medians over
        limb bones of `spread`, `periods` and `vs_reference` (the relative difference from
        the `reference` source's length), with `left_right`, the mean relative difference
        between the left and right bone of each limb pair.
    """
    limb_names = [BONE_NAMES[i] for i in LIMB_BONE_POSITIONS]
    ref = bones.filter(pl.col("source") == reference).select("match_id", "player_id", "bone",
                                                             pl.col("length_m").alias("ref"))
    limbs = (bones.filter(pl.col("bone").is_in(limb_names))
             .join(ref, on=["match_id", "player_id", "bone"], how="left")
             .with_columns(vs_reference=(pl.col("length_m") / pl.col("ref") - 1).abs()))
    summary = limbs.group_by("match_id", "player_id", "source", "kind", "needs", maintain_order=True).agg(
        pl.col("frames").first(), pl.col("spread").median(), pl.col("periods").median(),
        pl.col("vs_reference").median())
    left_right = []
    for (match_id, player_id, source), group in bones.group_by("match_id", "player_id", "source", maintain_order=True):
        by_bone = dict(zip(group["bone"], group["length_m"]))
        usual = np.array([by_bone[b] if by_bone[b] is not None else np.nan for b in BONE_NAMES])
        left_right.append((match_id, player_id, source, float(np.mean(left_right_difference(usual)))))
    left_right = pl.DataFrame(left_right, orient="row", schema={"match_id": pl.Int64, "player_id": pl.Int64,
                                                                "source": pl.String, "left_right": pl.Float64}
                              ).with_columns(pl.col("left_right").fill_nan(None))
    return summary.join(left_right, on=["match_id", "player_id", "source"], how="left")


def lengths_lookup(bones: pl.DataFrame) -> Lengths:
    """`bone_source_table` output as the `Lengths` the comparison tables take."""
    out = {}
    for (source, match_id, player_id), group in bones.group_by("source", "match_id", "player_id"):
        by_bone = dict(zip(group["bone"], group["length_m"]))
        out[(source, match_id, player_id)] = np.array(
            [by_bone[b] if by_bone[b] is not None else np.nan for b in BONE_NAMES])
    return out


def consistency_table(methods: list[CleanMethod], windows: list[PlayerPose], frame_sets: list[dict[str, np.ndarray]],
                      lengths: Lengths | None = None,
                      reference_lengths: dict[tuple[int, int], np.ndarray] | None = None,
                      bone_sets: dict[str, list[tuple[str, str]]] | None = None) -> pl.DataFrame:
    """Consistency and movement of each method's cleaned pose, on each frame set.

    Measures, each with its quantiles and count: `limb_zigzag_m`, `angle_zigzag_deg`,
    `bone_off.<set>` for each bone set (when `reference_lengths` are given),
    `moved_cm.<part>`, and `status.<label>` (statistic `share`), the share of joints
    present in the raw or cleaned pose with each `JointStatus`.

    Bone consistency is measured on the pose before a final bone-length fit: for a
    method that fits bones after smoothing, on the same method with the fit turned off,
    since that fit makes every length match by construction. A method that fits before
    smoothing is measured on its final pose, whose lengths smoothing has moved again.

    Args:
        windows: the poses to clean, one per player and stretch of frames.
        frame_sets: for each window, its named frame sets as boolean masks over its rows.
        lengths: bone lengths for methods that fit them.
        reference_lengths: bone lengths by (match_id, player_id) that bone consistency is
            measured against, the same for every method.
        bone_sets: named sets of tree bones, each scored separately; one set, `"limbs"`,
            of `LIMB_BONES` by default.
    """
    rows = []
    for method in methods:
        buckets: dict[str, dict[str, list]] = {}
        skipped = 0
        for pose, sets in zip(windows, frame_sets):
            own, ok = lengths_for(method, pose, lengths)
            if not ok:
                skipped += 1
                continue
            cleaned = clean_pose(pose, method, lengths=own)
            values = {"limb_zigzag_m": limb_zigzag(cleaned.points), "angle_zigzag_deg": angle_zigzag(cleaned.points)}
            reference = (reference_lengths or {}).get((pose.match_id, pose.player_id))
            if reference is not None:
                final_fit = method.fit_bones and method.fit_order == "after"
                unfitted = clean_pose(pose, replace(method, fit_bones=False)).points if final_fit else cleaned.points
                for set_name, bones in (bone_sets or {"limbs": None}).items():
                    values[f"bone_off.{set_name}"] = bone_off_usual(unfitted, reference, bones)
            values |= {f"moved_cm.{part}": v for part, v in moved_by_part(pose.points, cleaned.points).items()}
            seen = cleaned.status != JointStatus.MISSING.id
            for name, mask in sets.items():
                bucket = buckets.setdefault(name, {})
                for measure, v in values.items():
                    bucket.setdefault(measure, []).append(v[mask])
                bucket.setdefault("_status", []).append(cleaned.status[mask][seen[mask]])
        for name, bucket in buckets.items():
            for measure, parts in bucket.items():
                if measure != "_status":
                    rows += summarise(method.name, name, measure, np.concatenate(parts))
            status = np.concatenate(bucket["_status"])
            rows += [{"method": method.name, "set": name, "measure": f"status.{s.label}", "statistic": "share",
                      "value": float(np.mean(status == s.id)) if len(status) else None}
                     for s in JointStatus if s is not JointStatus.MISSING]
        if skipped:
            rows.append(skipped_row(method.name, None, skipped))
    return table(rows)


def kick_speed_table(methods: list[CleanMethod], kicks: list[Kick], lengths: Lengths | None = None,
                     set_name: str = "kicks", above: float | None = None, below: float | None = None) -> pl.DataFrame:
    """The kicking foot's peak speed under each method, against a ceiling or a floor.

    The peak is the foot's fastest frame-to-frame horizontal speed within three frames of
    the kick (`peak_foot_speed`).

    Args:
        above: a ceiling (m/s); the share of kicks faster than it is reported as
            `kick_share_above.<above>`.
        below: a floor (m/s); the share of kicks slower than it is reported as
            `kick_share_below.<below>`.

    Returns:
        Measure `kick_peak_m_s`, with the 10th, 50th and 90th percentile and count, and
        the shares, with statistic `share`.
    """
    rows = []
    for method in methods:
        peaks, skipped = [], 0
        for kick in kicks:
            own, ok = lengths_for(method, kick.pose, lengths)
            if not ok:
                skipped += 1
                continue
            peaks.append(peak_foot_speed(clean_pose(kick.pose, method, lengths=own).points, kick.side, kick.at))
        peaks = np.array(peaks, dtype=float)
        rows += summarise(method.name, set_name, "kick_peak_m_s", peaks, (0.1, 0.5, 0.9))
        valid = peaks[~np.isnan(peaks)]
        for name, bound, outside in (("above", above, np.greater), ("below", below, np.less)):
            if bound is not None:
                rows.append({"method": method.name, "set": set_name, "measure": f"kick_share_{name}.{bound:g}",
                             "statistic": "share", "value": float(np.mean(outside(valid, bound))) if len(valid) else None})
        if skipped:
            rows.append(skipped_row(method.name, set_name, skipped))
    return table(rows)


def gap_fill_table(windows: list[PlayerPose], stretches: list[tuple[int, int, int]], gap_lengths: Sequence[int],
                   kinds: Sequence[str], method: CleanMethod, lengths: Lengths | None = None,
                   context: int = 10) -> pl.DataFrame:
    """How far a gap of each length moves the cleaned pose, filled each way.

    For each stretch, gap length and fill kind, that many consecutive frames are deleted
    (every joint) from the middle of the stretch. The stretch, with `context` frames
    either side, is then cleaned by `method` with filling on and the gap limit at least
    the gap length. Each filled joint is compared with the same method's output on the
    intact stretch, so the error is what the gap does to the output.

    Args:
        stretches: (window index, first row, last row exclusive) of clean frames.
        kinds: fill kinds, `"linear"` and/or `"cubic"`.
        method: the clean-up being tested, normally without dropping.

    Returns:
        `method` is the fill kind, `set` the gap length, and measures `fill_error_cm.<part>`
        carry the median, 90th percentile and count.
    """
    longest = max(gap_lengths)
    errors: dict[tuple[str, int], list[np.ndarray]] = {}
    for w, start, stop in stretches:
        pose = windows[w]
        own, ok = lengths_for(method, pose, lengths)
        if not ok:
            continue
        lo, hi = max(0, start - context), min(len(pose.points), stop + context)
        cut = replace(pose, first_frame=pose.first_frame + lo, points=pose.points[lo:hi], error=pose.error[lo:hi],
                      status=None)
        centre = (start + stop) // 2 - lo
        for kind in kinds:
            filling = replace(method, fill=True, fill_kind=kind, name=f"fill-{kind}",
                              max_gap=dict.fromkeys(PARTS, max(longest, *method.max_gap.values())))
            reference = clean_pose(cut, filling, lengths=own).points
            for gap in gap_lengths:
                rows = np.arange(centre - gap // 2, centre - gap // 2 + gap)
                points = cut.points.copy()
                points[rows] = np.nan
                filled = clean_pose(replace(cut, points=points, status=None), filling, lengths=own).points
                errors.setdefault((kind, gap), []).append(np.linalg.norm(filled[rows] - reference[rows], axis=2) * 100)
    out = []
    for (kind, gap), e in errors.items():
        stacked = np.concatenate(e)
        for part, columns in PART_COLUMNS.items():
            out += summarise(f"fill-{kind}", str(gap), f"fill_error_cm.{part}", stacked[:, columns].ravel(), (0.5, 0.9))
    return table(out)


def noise_floor_table(windows: list[PlayerPose], frames: list[np.ndarray], method: CleanMethod,
                      lengths: Lengths | None = None, set_name: str = "noise floor") -> pl.DataFrame:
    """How far measured joints sit from `method`'s cleaned path, per body part: the data's own jitter.

    Returns:
        Measures `noise_cm.<part>`, with the median, 90th percentile and count.
    """
    distances = []
    for pose, mask in zip(windows, frames):
        own, ok = lengths_for(method, pose, lengths)
        if not ok or not mask.any():
            continue
        cleaned = clean_pose(pose, method, lengths=own).points
        distances.append(np.linalg.norm(cleaned[mask] - pose.points[mask], axis=2) * 100)
    stacked = np.concatenate(distances)
    rows = []
    for part, columns in PART_COLUMNS.items():
        rows += summarise(method.name, set_name, f"noise_cm.{part}", stacked[:, columns].ravel(), (0.5, 0.9))
    return table(rows)
