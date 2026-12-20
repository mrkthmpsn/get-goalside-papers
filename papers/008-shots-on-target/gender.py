"""Women's and men's football: held shots and shot speed, before and after speed is in the model.

Ranges come from refitting on matches drawn again with replacement. Run with the number of draws (200).
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import speed as sp
from model import HELD, Model, Study
from shots import OUTCOMES, OUTPUTS, YARD, curve, goal_angle, goal_distance, height_band, is_modelled, read

BANDS = [(0, 11), (11, 16.5), (16.5, 25), (25, 99)]
KEEPER_ENDS = {"Saved", "Saved to Post", "Saved Off Target"}
S = None


class Speeds:
    """Log speed of every shot timed to the keeper or the goal line, with the shot's other features."""

    def __init__(self):
        X, log_speed, matches, competition = [], [], [], []
        for r in read("shots.jsonl.gz"):
            if not is_modelled(r) or r["deflected"] or not r["duration"] or len(r["end"] or []) < 3:
                continue
            if r["outcome"] not in {"Goal", "Off T", "Post"} | KEEPER_ENDS:
                continue
            v = np.hypot(r["end"][0] - r["x"], r["end"][1] - r["y"]) * YARD / r["duration"]
            if not sp.SLOWEST <= v <= sp.FASTEST:
                continue
            band = height_band(r["end"][2] * YARD)
            X.append(
                [1] + curve(goal_distance(r["x"], r["y"]), [6, 11, 16.5, 25]) + curve(goal_angle(r["x"], r["y"]), [15, 25])
                + [r["body_part"] == "Head", r["body_part"] == "Other", r["first_time"], r["type"] == "Free Kick"]
                + [r["outcome"] in KEEPER_ENDS] + [band == b for b in range(1, 5)]
                + [r["technique"] == t for t in sp.TECHNIQUES] + [r["gender"] == "female"]
            )
            log_speed.append(np.log(v))
            matches.append(r["match_id"])
            competition.append(label(r["competition"], r["season"]))
        self.X, self.log_speed = np.array(X, float), np.array(log_speed)
        self.matches, self.competition = np.array(matches), np.array(competition)

    def raw_gap(self, w):
        women = self.X[:, -1] == 1
        a, b = (np.average(self.log_speed[i], weights=w[i]) for i in (women, ~women))
        return 100 * np.expm1(a - b)

    def gap(self, w):
        root = np.sqrt(w)
        return 100 * np.expm1(np.linalg.lstsq(self.X * root[:, None], self.log_speed * root, rcond=None)[0][-1])


def label(competition, season):
    """The Premier League covers two seasons twelve years apart, so it is split."""
    return f"{competition} {season}" if competition == "Premier League" else competition


def setup():
    global S
    S = Study()
    S.distance = S["distance"]
    S.speeds = Speeds()
    S.unique = np.unique(np.concatenate([S.matches, S.speeds.matches]))
    S.row_match = np.searchsorted(S.unique, S.matches)
    S.speed_match = np.searchsorted(S.unique, S.speeds.matches)
    saves = S.y != 0
    S.sets = {
        "all shots": (np.ones(len(S.y), bool), 5),
        "saves only": (saves, 4),
        "all shots, 25m+": (S.distance >= 25, 5),
        "saves only, 16.5m+": (saves & (S.distance >= 16.5), 4),
    }
    S.fits = {}


def delay(w):
    """Extra seconds on held shots, from whether they look slower the shorter the flight (saves only)."""
    v, typical = S.speed["speed"], S.speed["typical"]
    i = (S.y != 0) & sp.plausible(v)
    held, inverse = (S.y[i] == HELD).astype(float), (typical / S.speed["metres"])[i]
    X = np.column_stack([np.ones(i.sum()), S.X[i], inverse, held, held * inverse])
    root = np.sqrt(w[i])
    return -np.linalg.lstsq(X * root[:, None], np.log(v / typical)[i] * root, rcond=None)[0][-1]


def estimates(w, speed_w):
    """Every women-minus-men gap, with each match counted as many times as it was drawn."""
    out = {}
    held = S.y == HELD
    for name, (i, classes) in S.sets.items():
        y = S.y[i] - (5 - classes)
        h = HELD - (5 - classes)
        women = S.women[i]
        out[f"{name}: raw held"] = 100 * (np.average(held[i][women], weights=w[i][women]) - np.average(held[i][~women], weights=w[i][~women]))
        for version, raw in (("no speed", S.X), ("with speed", S.XS)):
            m = Model(raw[i], y, classes, w[i], S.fits.get((name, version)))
            S.fits.setdefault((name, version), m)
            gaps = m.average(raw[i], S.female, 1) - m.average(raw[i], S.female, 0)
            out[f"{name}: held, {version}"] = gaps[h]
            if classes == 5 and name == "all shots":
                for j, o in enumerate(OUTCOMES):
                    if j != HELD:
                        out[f"{name}: {o}, {version}"] = gaps[j]
        out[f"{name}: change in held from speed"] = out[f"{name}: held, with speed"] - out[f"{name}: held, no speed"]
    out["delay on held shots (s)"] = delay(w)
    out["speed, raw (%)"] = S.speeds.raw_gap(speed_w)
    out["speed, like for like (%)"] = S.speeds.gap(speed_w)
    return out


def draw(seed):
    count = np.bincount(np.random.default_rng(seed).integers(len(S.unique), size=len(S.unique)), minlength=len(S.unique)).astype(float)
    return estimates(count[S.row_match], count[S.speed_match])


def start_worker():
    setup()
    estimates(np.ones(len(S.y)), np.ones(len(S.speeds.log_speed)))  # starting points for the refits


def levels():
    print("Held share with every shot set to each gender")
    for version, raw in (("no speed", S.X), ("with speed", S.XS)):
        m = Model(raw, S.y)
        print(f"  {version}: women {m.average(raw, S.female, 1)[HELD]:.1f}, men {m.average(raw, S.female, 0)[HELD]:.1f}")


def by_distance():
    print("\nHeld gap by distance: raw / no speed / with speed")
    for low, high in BANDS:
        i = (S.distance >= low) & (S.distance < high)
        held, women = S.y[i] == HELD, S.women[i]
        gaps = [S.gap(Model(raw[i], S.y[i]), raw[i]) for raw in (S.X, S.XS)]
        print(f"  {low}-{high}m (n {i.sum():,}): {100 * (held[women].mean() - held[~women].mean()):+.1f} / {gaps[0]:+.1f} / {gaps[1]:+.1f}", flush=True)


def tipping_point():
    """Take time off held shots, as if they had been timed too long, and refit."""
    print("\nHeld gap, and held share at 12 / 16 / 20 / 25m/s, if held shots are timed too long by:")
    for d in (0, 0.02, 0.04, 0.06, 0.08, 0.1):
        time = S.speed["time"].copy()
        time[S.y == HELD] = np.maximum(time[S.y == HELD] - d, 0.03)
        raw = S.with_speed(sp.prepare(S.rows, time))
        m, far = Model(raw, S.y), S.distance >= 25
        held = [m.average(raw, S.speed_columns(), sp.fixed(v))[HELD] for v in (12, 16, 20, 25)]
        print(f"  {d:.2f}s: {S.gap(m, raw):+.1f}; from 25m {S.gap(Model(raw[far], S.y[far]), raw[far]):+.1f}; " + " / ".join(f"{h:.0f}" for h in held), flush=True)


def by_competition():
    """The same models with the competition in place of gender."""
    shot_label = np.array([label(r["competition"], r["season"]) for r in S.rows])
    gender = {l: r["gender"] for l, r in zip(shot_label, S.rows)}
    order = sorted(gender, key=lambda c: (gender[c], c))
    base = "Premier League 2015/2016"
    others = [c for c in order if c != base]
    dummies = lambda labels: np.stack([labels == c for c in others], 1).astype(float)
    held = {c: [] for c in order}
    for raw in (S.X, S.XS):
        D = np.hstack([np.delete(raw, S.female, 1), dummies(shot_label)])
        m, where = Model(D, S.y), slice(D.shape[1] - len(others), D.shape[1])
        for c in order:
            held[c].append(m.average(D, where, np.array([c == o for o in others], float))[HELD])
    X = np.hstack([S.speeds.X[:, :-1], dummies(S.speeds.competition)])
    b = np.linalg.lstsq(X, S.speeds.log_speed, rcond=None)[0][-len(others):]
    pace = dict(zip(others, 100 * np.expm1(b))) | {base: 0}
    print("\n| Competition | Gender | Shots on target | Held, no speed | Held, with speed | Shot speed against Premier League 2015/16 |")
    for c in order:
        print(f"| {c} | {gender[c]} | {(shot_label == c).sum():,} | {held[c][0]:.0f}% | {held[c][1]:.0f}% | {pace[c]:+.0f}% |")


def main(draws):
    setup()
    full = estimates(np.ones(len(S.y)), np.ones(len(S.speeds.log_speed)))
    levels()
    by_distance()
    tipping_point()
    by_competition()
    with ProcessPoolExecutor(6, initializer=start_worker) as pool:
        results = list(pool.map(draw, range(draws)))
    print(f"\nWomen minus men, with the middle 95% of {draws} draws of matches")
    summary = {}
    for key, value in full.items():
        low, high = np.percentile([r[key] for r in results], [2.5, 97.5])
        summary[key] = [value, low, high]
        digits = 3 if key.startswith("delay") else 1
        print(f"  {key}: {value:+.{digits}f} ({low:+.{digits}f} to {high:+.{digits}f})")
    (OUTPUTS / "gender.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
