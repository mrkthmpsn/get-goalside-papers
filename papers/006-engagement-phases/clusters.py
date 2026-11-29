"""Analysis script 7 of 7: clustering defenders' poses at a single frame of each close on-ball engagement (Appendix B).

For `engagement-phases-ai.md`. Needs paper 005's `bone-lengths.py`.

Each close on-ball engagement (SkillCorner's `interplayer_distance_min` under 1.5 m, any
outcome) is anchored twice, between its physical start and `frame_end`: where the two
players' hips are closest (the hips anchor), and where the defender's nearer foot point is
closest to the ball (the foot anchor). At each anchor the defender's cleaned pose is put in
their facing frame, mirrored so that the carrier is on their right, and clustered on:

- the 12 comparison points (`comparison_points`) over frames −3 to +2 around the anchor;
- the angle between the defender's facing and the line to the carrier, from 0° to 180°.

The two distances are each divided by their median and added with equal weight, and a run
on the pose alone shows how much the angle changes the clusters. k-medoids runs for k = 2
to 8, each k scored by its silhouette. A second clustering, at the hips anchor, replaces
the pose with four measures (`encounters.challenge_measures`: hip height, foot reach,
stance width, and trunk lean), standardised by their median and interquartile range,
alongside the angle. Each cluster is described by its median angle and by how far its
poses depart from the player's usual pose (largest limb zigzag and bone-length error), so
that clusters of poor pose data stand out.

Prints the silhouettes and cluster descriptions Appendix B reports, and writes
`clusters_<anchor>.parquet` and `clusters_measures.parquet` to `outputs/` beside this file.

    uv run python papers/006-engagement-phases/clusters.py
"""

import time
from pathlib import Path

import numpy as np
import polars as pl

from encounters import (
    MEASURES,
    WORKING_METHOD,
    anchor,
    challenge_frame,
    challenge_measures,
    close_engagements,
    drop_reason,
    engagement_pose,
    engagement_table,
    foot_ball_distance,
    hips_distance,
    leg_length,
    load_bone_lengths,
)
from goalside.skillcorner.clean.bones import BONE_NAMES, bone_lengths
from goalside.skillcorner.facing import JOINT_INDEX as J
from goalside.skillcorner.skeleton import ROOT

OUT = Path(__file__).parent / "outputs"
BEFORE, AFTER = 6, 3  # rows kept around the anchor
CLUSTERED = slice(BEFORE - 3, BEFORE + 3)  # rows −3 to +2 within the kept window
K_RANGE = range(2, 9)
ANCHORS = ("hips", "foot")
#: Torso, pelvis and legs as single joints, and each foot as the mean of its heel and toes: the 12 comparison points.
BODY_POINTS = ("neck", "lShoulder", "rShoulder", "midHip", "lHip", "rHip", "lKnee", "rKnee", "lAnkle", "rAnkle")
FOOT_POINTS = {"lFoot": ("lHeel", "lBigToe", "lSmallToe"), "rFoot": ("rHeel", "rBigToe", "rSmallToe")}
#: The joints the limb zigzag examines, relative to `midHip`, and the limb bones the bone error examines.
LIMB_JOINTS = tuple(f"{side}{joint}" for side in "lr" for joint in ("Knee", "Ankle", "Elbow", "Wrist", "BigToe", "Heel"))
LIMB_BONES = tuple(f"{side}{a}-{side}{b}" for side in "lr" for a, b in
                   (("Hip", "Knee"), ("Knee", "Ankle"), ("Shoulder", "Elbow"), ("Elbow", "Wrist")))


def comparison_points(points: np.ndarray) -> np.ndarray:
    """Poses shaped `(..., 29, 3)` reduced to the 12 comparison points, `(..., 12, 3)`."""
    body = points[..., [J[j] for j in BODY_POINTS], :]
    feet = [points[..., [J[j] for j in joints], :].mean(axis=-2) for joints in FOOT_POINTS.values()]
    return np.concatenate([body, np.stack(feet, axis=-2)], axis=-2)


def pairwise_distance(windows: np.ndarray) -> np.ndarray:
    """The mean Euclidean distance over points and frames between every pair of windows, `(n, n)` in metres."""
    flat = windows.reshape(len(windows), -1, 3)
    return np.stack([np.linalg.norm(flat - flat[i], axis=2).mean(axis=1) for i in range(len(flat))])


def k_medoids(distance: np.ndarray, k: int, max_iter: int = 100) -> tuple[np.ndarray, np.ndarray]:
    """k-medoids on a distance matrix, deterministic: the medoids' indices and a label per item.

    Starts from the most central item and adds, one at a time, the item farthest from the
    medoids so far, then alternates assigning items to their nearest medoid and moving each
    medoid to the member with the smallest summed distance to its cluster, until nothing changes.
    """
    medoids = [int(np.argmin(distance.sum(axis=1)))]
    while len(medoids) < k:
        medoids.append(int(np.argmax(distance[:, medoids].min(axis=1))))
    for _ in range(max_iter):
        labels = np.argmin(distance[:, medoids], axis=1)
        updated = []
        for c in range(k):
            members = np.flatnonzero(labels == c)
            updated.append(int(members[np.argmin(distance[np.ix_(members, members)].sum(axis=1))]))
        if updated == medoids:
            break
        medoids = updated
    return np.array(medoids), np.argmin(distance[:, medoids], axis=1)


def silhouette(distance: np.ndarray, labels: np.ndarray) -> float:
    """The mean silhouette, from −1 to 1: how much nearer items are to their own cluster than the next."""
    clusters = np.unique(labels)
    scores = np.zeros(len(labels))
    for i, label in enumerate(labels):
        own = labels == label
        if own.sum() == 1:
            continue
        a = distance[i, own].sum() / (own.sum() - 1)
        b = min(distance[i, labels == other].mean() for other in clusters if other != label)
        scores[i] = (b - a) / max(a, b)
    return float(scores.mean())


def scaled(distance: np.ndarray) -> np.ndarray:
    """A distance matrix divided by the median of its off-diagonal entries."""
    return distance / np.median(distance[~np.eye(len(distance), dtype=bool)])


def labels_for(distance: np.ndarray) -> dict[int, tuple[np.ndarray, np.ndarray, float]]:
    """k-medoids and its silhouette for each k in `K_RANGE`."""
    out = {}
    for k in K_RANGE:
        medoids, labels = k_medoids(distance, k)
        out[k] = (medoids, labels, silhouette(distance, labels))
    return out


def limb_zigzag(points: np.ndarray) -> np.ndarray:
    """Per frame, the largest second difference of a limb joint's position relative to `midHip` (m)."""
    relative = points[:, [J[j] for j in LIMB_JOINTS]] - points[:, [J[ROOT]]]
    out = np.full(len(points), np.nan)
    with np.errstate(invalid="ignore"):
        out[1:-1] = np.linalg.norm(relative[2:] - 2 * relative[1:-1] + relative[:-2], axis=2).max(axis=1)
    return out


def bone_off_usual(points: np.ndarray, usual: np.ndarray) -> np.ndarray:
    """Per frame, the largest relative difference of a limb bone from the player's usual length."""
    positions = [BONE_NAMES.index(b) for b in LIMB_BONES]
    with np.errstate(invalid="ignore"):
        return np.abs(bone_lengths(points)[:, positions] / usual[positions] - 1).max(axis=1)


def describe(rows: pl.DataFrame) -> pl.DataFrame:
    """A cluster's size, median angle, and median pose errors."""
    return rows.select(on_ball_engagements=pl.len(), median_angle_deg=pl.col("angle_deg").median().round(0),
                       median_zigzag_cm=pl.col("zigzag_cm").median().round(1),
                       median_worst_bone_pct=pl.col("worst_bone_pct").median().round(1))


def main() -> None:
    t0 = time.time()
    table = close_engagements(engagement_table())
    lengths = load_bone_lengths()
    poses, skipped = engagement_pose(table, WORKING_METHOD, lengths)
    print(f"{table.height} close on-ball engagements; {len(poses)} loaded and cleaned, {skipped.height} skipped")

    windows, anchors = {a: {} for a in ANCHORS}, []
    for e in poses:
        d = e.defender.points
        c = e.carrier.points if e.carrier is not None else None
        hips = hips_distance(d, c) if c is not None else np.full(len(d), np.nan)
        foot = foot_ball_distance(d, e.ball)
        at = {"hips": anchor(hips, e.start, e.end), "foot": anchor(foot, e.start, e.end)}
        key = (e.defender.match_id, e.event_id)
        anchors.append({"match_id": key[0], "event_id": e.event_id, "hips_at": at["hips"], "foot_at": at["foot"]})
        usual = lengths[(e.defender.match_id, e.defender.player_id)]
        for name in ANCHORS:
            if drop_reason(d, c, at[name], BEFORE, AFTER) is not None:
                continue
            i = at[name]
            rows = slice(i - BEFORE, i + AFTER + 1)
            dw, _, _, angle = challenge_frame(d[rows], c[rows], BEFORE)
            windows[name][key] = {
                "defender": dw, "angle_deg": angle, "foot_ball_m": float(foot[i]),
                "zigzag_cm": float(np.nanmax(limb_zigzag(d)[rows][CLUSTERED]) * 100),
                "worst_bone_pct": float(np.nanmax(bone_off_usual(d, usual)[rows][CLUSTERED]) * 100),
                **challenge_measures(d, i, leg_length(usual)),
            }
    anchors = pl.DataFrame(anchors)
    both = anchors.drop_nulls(["hips_at", "foot_at"])
    print(f"The two anchors are the same frame in {(both['hips_at'] == both['foot_at']).mean():.0%} of the "
          f"{both.height} on-ball engagements with both")
    foot_ball = np.array([w["foot_ball_m"] for w in windows["foot"].values()])
    print(f"Defender's nearer foot to the ball at the foot anchor: median {np.median(foot_ball):.2f} m")

    OUT.mkdir(parents=True, exist_ok=True)
    for name in ANCHORS:
        ids = list(windows[name])
        w = [windows[name][i] for i in ids]
        pose_d = pairwise_distance(np.stack([comparison_points(x["defender"][CLUSTERED]) for x in w]))
        angle = np.array([x["angle_deg"] for x in w])
        runs = {"pose and angle": labels_for(scaled(pose_d) + scaled(np.abs(angle[:, None] - angle[None]))),
                "pose alone": labels_for(pose_d)}
        rows = pl.DataFrame({"match_id": [m for m, _ in ids], "event_id": [e for _, e in ids],
                             **{c: [x[c] for x in w] for c in ("angle_deg", "zigzag_cm", "worst_bone_pct")}})
        print(f"\n{name} anchor: {len(ids)} usable on-ball engagements")
        for run, res in runs.items():
            best = max(res, key=lambda k: res[k][2])
            print(f"  {run}: silhouette by k { {k: round(s, 2) for k, (_, _, s) in res.items()} }, best k = {best}")
            rows = rows.with_columns(**{f"{run.replace(' ', '_')}_k{k}": pl.Series(res[k][1]) for k in K_RANGE})
            for c in range(best):
                print(f"    cluster {c + 1} of {best}:", describe(rows.filter(pl.col(f"{run.replace(' ', '_')}_k{best}") == c)).row(0, named=True))
        rows.write_parquet(OUT / f"clusters_{name}.parquet")

    ids = list(windows["hips"])
    w = [windows["hips"][i] for i in ids]
    features = (*MEASURES, "angle_deg")
    X = np.array([[x[f] for f in features] for x in w])
    Z = (X - np.median(X, axis=0)) / np.subtract(*np.percentile(X, [75, 25], axis=0))
    res = labels_for(np.linalg.norm(Z[:, None] - Z[None], axis=2))
    best = max(res, key=lambda k: res[k][2])
    rows = pl.DataFrame({"match_id": [m for m, _ in ids], "event_id": [e for _, e in ids],
                         **{f: [x[f] for x in w] for f in (*features, "zigzag_cm", "worst_bone_pct")}}
                        ).with_columns(**{f"k{k}": pl.Series(res[k][1]) for k in K_RANGE})
    rows.write_parquet(OUT / "clusters_measures.parquet")
    print(f"\nmeasures at the hips anchor: silhouette by k { {k: round(s, 2) for k, (_, _, s) in res.items()} }, best k = {best}")
    for k in (best, 6):
        for c in range(k):
            members = rows.filter(pl.col(f"k{k}") == c)
            print(f"  k = {k}, cluster {c + 1}:", describe(members).row(0, named=True),
                  {f"median_{f}": round(members[f].median(), 2) for f in MEASURES})
    print(f"Done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
