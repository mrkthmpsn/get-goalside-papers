"""Does shooting with the weaker foot change a shot's speed, placement or result, and does it overlap with speed?

Every comparison is weaker foot minus stronger foot, for shots with the foot. Shots by players with too few
passes to tell are kept with their own flag. Ranges come from drawing matches again with replacement.
Run with the number of draws for the model refits (200).
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.special import expit

import speed as sp
from footedness import FEET, classify, foot_table
from model import Model, Study, auc, log_losses, unseen_predictions
from shots import OUTCOMES, OUTPUTS, YARD, curve, goal_angle, goal_distance, height_band, is_modelled, read

MINIMUM_PASSES = 50
KEEPER_ENDS = {"Saved", "Saved to Post", "Saved Off Target"}
ON_TARGET = {"Goal", "Saved", "Saved to Post"}
S = None


def flags(kinds):
    """Weaker foot, unknown; stronger foot is the baseline."""
    return np.stack([kinds == "weaker", kinds == "unknown"], 1).astype(float)


def situation(distance, angle, first_time, free_kick, technique, gender):
    return (
        [1] + curve(distance, [6, 11, 16.5, 25]) + curve(angle, [15, 25, 40])
        + [first_time, free_kick] + [technique == t for t in sp.TECHNIQUES] + [gender == "female"]
    )


def foot_shots(table):
    """Every shot with the foot that wasn't blocked or deflected."""
    out = []
    for r in read("shots.jsonl.gz"):
        if not is_modelled(r) or r["body_part"] not in FEET or r["deflected"] or r["outcome"] == "Blocked":
            continue
        r["kind"] = classify(r["player_id"], r["body_part"], table, MINIMUM_PASSES)
        r["base"] = situation(goal_distance(r["x"], r["y"]), goal_angle(r["x"], r["y"]), r["first_time"],
                              r["type"] == "Free Kick", r["technique"], r["gender"])
        out.append(r)
    return out


def ranges(matches, statistic, draws=1000, seed=11):
    """The statistic with every match counted once, and its middle 95% over draws of matches."""
    unique, index = np.unique(matches, return_inverse=True)
    rng = np.random.default_rng(seed)
    n = len(unique)
    values = [statistic(np.bincount(rng.integers(n, size=n), minlength=n)[index].astype(float)) for _ in range(draws)]
    return statistic(np.ones(len(matches))), *np.percentile(values, [2.5, 97.5])


def least_squares(X, y, column):
    def statistic(w):
        XtW = X.T * w
        return np.linalg.lstsq(XtW @ X, XtW @ y, rcond=None)[0][column]
    return statistic


def logistic(X, y, column):
    """Average change in the chance, in points, from switching one column on."""
    scale = np.abs(X).max(0)
    scale[scale == 0] = 1
    Z = X / scale
    start = np.zeros(Z.shape[1])

    def statistic(w):
        nonlocal start
        b = start.copy()
        for _ in range(30):
            p = expit(Z @ b)
            step = np.linalg.solve((Z.T * (w * p * (1 - p))) @ Z + 1e-4 * np.eye(len(b)), Z.T @ (w * (y - p)) - 1e-4 * b)
            b += step
            if np.abs(step).max() < 1e-6:
                break
        start = b
        rest = Z @ b - Z[:, column] * b[column]
        return 100 * np.average(expit(rest + b[column] / scale[column]) - expit(rest), weights=w)
    return statistic


def show(label, result, unit="", digits=1):
    value, low, high = result
    print(f"  {label}: {value:+.{digits}f}{unit} ({low:+.{digits}f} to {high:+.{digits}f})", flush=True)
    return [float(x) for x in result]


def speed_step(shots):
    X, y, matches, kinds = [], [], [], []
    for r in shots:
        if not r["duration"] or len(r["end"] or []) < 3 or r["outcome"] == "Wayward":
            continue
        v = np.hypot(r["end"][0] - r["x"], r["end"][1] - r["y"]) * YARD / r["duration"]
        if not sp.SLOWEST <= v <= sp.FASTEST:
            continue
        band = height_band(r["end"][2] * YARD)
        X.append(r["base"] + [r["outcome"] in KEEPER_ENDS] + [band == b for b in range(1, 5)])
        y.append(np.log(v)), matches.append(r["match_id"]), kinds.append(r["kind"])
    X, y, kinds = np.array(X, float), np.array(y), np.array(kinds)
    X = np.hstack([X, flags(kinds)])
    print(f"\n1. Speed: {len(y):,} shots; median m/s " + ", ".join(f"{k} {np.median(np.exp(y[kinds == k])):.1f}" for k in ("stronger", "weaker", "unknown")))
    percent = lambda r: [100 * np.expm1(x) for x in r]
    raw = np.hstack([np.ones((len(y), 1)), flags(kinds)])
    return {
        "raw": show("raw", percent(ranges(matches, least_squares(raw, y, 1))), "%"),
        "like for like": show("like for like", percent(ranges(matches, least_squares(X, y, X.shape[1] - 2))), "%"),
    }


def placement_step(shots, s, kinds):
    out = {}
    X = np.hstack([np.array([r["base"] for r in shots], float), flags(np.array([r["kind"] for r in shots]))])
    target = np.array([r["outcome"] in ON_TARGET for r in shots], float)
    matches = [r["match_id"] for r in shots]
    share = {k: 100 * target[[r["kind"] == k for r in shots]].mean() for k in ("stronger", "weaker", "unknown")}
    print(f"\n2. Placement: {len(shots):,} shots not blocked or deflected; on target " + ", ".join(f"{k} {v:.1f}%" for k, v in share.items()))
    out["on target"] = show("on target, like for like", ranges(matches, logistic(X, target, X.shape[1] - 2), 500), " points")
    i = np.isin(kinds, ("stronger", "weaker", "unknown")) & ~s["deflected"]
    rows = [r for r, keep in zip(s.rows, i) if keep]
    base = np.array([situation(*(r[k] for k in ("distance", "angle", "first_time", "free_kick", "technique", "gender"))) for r in rows], float)
    X = np.hstack([base, flags(kinds[i])])
    print(f"  shots on target: {len(rows):,}")
    for key, label in (("reach", "reach"), ("inside_post", "distance inside the post")):
        y = np.array([r[key] for r in rows])
        print(f"  {label}: mean stronger {y[kinds[i] == 'stronger'].mean():.2f}m, weaker {y[kinds[i] == 'weaker'].mean():.2f}m")
        out[label] = show(f"{label}, like for like", ranges(s.matches[i], least_squares(X, y, X.shape[1] - 2)), "m", 2)
    return out


def setup():
    global S
    S = Study()
    table = foot_table()
    kinds = np.array([classify(r["player_id"], r["body_part"], table, MINIMUM_PASSES) for r in S.rows])
    S.kinds, S.foot = kinds, kinds != "not a foot"
    S.raws = {"neither": S.X, "footedness": np.hstack([S.X, flags(kinds)]), "speed": S.XS, "both": np.hstack([S.XS, flags(kinds)])}
    S.unique, S.row_match = np.unique(S.matches, return_inverse=True)
    S.start = {}


def weaker_effect(w):
    """Change in each result, in points, from setting every foot shot to the weaker foot instead of the stronger."""
    out = []
    for k in ("footedness", "both"):
        raw = S.raws[k]
        m = Model(raw, S.y, weights=w, start=S.start.get(k))
        S.start.setdefault(k, m)
        where = [raw.shape[1] - 2, raw.shape[1] - 1]
        foot = raw[S.foot]
        predicted = []
        for value in ([1, 0], [0, 0]):
            foot = foot.copy()
            foot[:, where] = value
            predicted.append(100 * np.average(m.predict(foot), axis=0, weights=w[S.foot]))
        out.append(predicted[0] - predicted[1])
    return np.array(out)


def start_worker():
    setup()
    weaker_effect(np.ones(len(S.y)))


def draw(seed):
    n = len(S.unique)
    return weaker_effect(np.bincount(np.random.default_rng(seed).integers(n, size=n), minlength=n)[S.row_match].astype(float))


def model_step(draws):
    print("\n3. The model. Results by foot, % (shots)\n| Foot | " + " | ".join(OUTCOMES) + " |")
    for k in ("stronger", "weaker", "unknown", "not a foot"):
        i = S.kinds == k
        print(f"| {k} ({i.sum():,}) | " + " | ".join(f"{100 * np.mean(S.y[i] == j):.1f}" for j in range(5)) + " |")
    P = {k: unseen_predictions(raw, S.y, S.folds) for k, raw in S.raws.items()}
    loss = {k: log_losses(p, S.y) for k, p in P.items()}
    print("\n| Model | Log loss | Foot shots only | " + " | ".join(f"AUC {o}" for o in OUTCOMES) + " |")
    for k, p in P.items():
        print(f"| {k} | {loss[k].mean():.5f} | {loss[k][S.foot].mean():.5f} | " + " | ".join(f"{auc(p[:, j], S.y == j):.4f}" for j in range(5)) + " |")
    print("\nDrop in log loss (above 0, the addition helps)")
    out = {}
    for label, a, b in (("footedness, without speed", "neither", "footedness"), ("footedness, with speed", "speed", "both"),
                        ("speed, without footedness", "neither", "speed"), ("speed, with footedness", "footedness", "both")):
        change = loss[a] - loss[b]
        out[label] = show(label, ranges(S.matches, lambda w: np.average(change, weights=w), 2000), "", 5)
    full = weaker_effect(np.ones(len(S.y)))
    with ProcessPoolExecutor(6, initializer=start_worker) as pool:
        results = np.array(list(pool.map(draw, range(draws))))
    low, high = np.percentile(results, [2.5, 97.5], axis=0)
    for i, version in enumerate(("without speed", "with speed")):
        print(f"\nWeaker minus stronger foot, points, {version}")
        out[f"results {version}"] = {o: show(o, (full[i, j], low[i, j], high[i, j])) for j, o in enumerate(OUTCOMES)}
    return out


def main(draws):
    setup()
    shots = foot_shots(foot_table())
    summary = dict(speed=speed_step(shots), placement=placement_step(shots, S, S.kinds), model=model_step(draws))
    (OUTPUTS / "footedness.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
