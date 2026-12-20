"""Do keepers' figures against expected carry over from one season to another?

Uses keepers with at least 30 (or 60) shots on target in each of two back-to-back seasons, and compares each season with
the next. Also finds how strongly they would match if every keeper's level never changed.
"""

import csv
import pickle

import numpy as np

from keepers import results
from model import OUTCOMES, Study
from shots import OUTPUTS

DRAWS = 2000


def back_to_back(years):
    """The positions of each season and the one that started a year later."""
    return [(a, b) for a, x in enumerate(years) for b, y in enumerate(years) if y == x + 1]


def correlation(groups, links):
    pairs = [p for g, link in zip(groups, links) for a, b in link for p in ((g[a], g[b]), (g[b], g[a]))]
    return np.corrcoef(np.array(pairs).T)[0, 1]


def main():
    s = Study()
    with open(OUTPUTS / "predictions.pkl", "rb") as f:
        P = pickle.load(f)["P"]["with speed"]
    season = np.array([f"{r['keeper_id']}|{r['competition']}|{r['season']}" for r in s.rows])
    started = {k: min(r["date"] for r, name in zip(s.rows, season) if name == k) for k in np.unique(season)}
    rng = np.random.default_rng(5)
    for minimum in (30, 60):
        for outcome, sign in (("held", 1), ("goal", -1)):
            j = OUTCOMES.index(outcome)
            spread = results(s, P, outcome, sign)[1][1]
            by = {}
            for k in np.unique(season):
                i = season == k
                n = i.sum()
                if n >= minimum:
                    figure = sign * 100 * ((s.y[i] == j) - P[i, j]).mean()
                    by.setdefault(k.split("|")[0], []).append((figure, 100 * np.sqrt((P[i, j] * (1 - P[i, j])).sum()) / n, started[k], k))
            by = [sorted(v, key=lambda x: x[2]) for v in by.values()]
            links = [back_to_back([int(x[3].split("|")[2][:4]) for x in v]) for v in by]
            by, links = [v for v, link in zip(by, links) if link], [link for link in links if link]
            figures = [[x[0] for x in v] for v in by]
            if minimum == 30 and outcome == "held":
                with open(OUTPUTS / "season_pairs.csv", "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["earlier_season", "later_season", "earlier", "later"])
                    w.writerows((a[3], b[3], a[0], b[0]) for v, link in zip(by, links) for a, b in ((v[i], v[j]) for i, j in link))
            actual = correlation(figures, links)
            drawn = []
            for _ in range(DRAWS):
                pick = rng.integers(len(by), size=len(by))
                drawn.append(correlation([figures[k] for k in pick], [links[k] for k in pick]))
            stable = [correlation([t + rng.normal(0, [x[1] for x in v]) for v, t in zip(by, rng.normal(0, spread, len(by)))], links) for _ in range(DRAWS)]
            every, sizes, shuffled = np.concatenate(figures), np.cumsum([len(f) for f in figures])[:-1], []
            for _ in range(DRAWS):
                shuffled.append(correlation(np.split(rng.permutation(every), sizes), links))
            low, high = np.percentile(drawn, [2.5, 97.5])
            print(f"{outcome}, {minimum}+ shots: {len(by)} keepers, {sum(map(len, links))} pairs; correlation {actual:.2f} "
                  f"({low:.2f} to {high:.2f}); if levels never changed {np.median(stable):.2f} "
                  f"({np.percentile(stable, 2.5):.2f} to {np.percentile(stable, 97.5):.2f}); shuffled 95th percentile {np.percentile(shuffled, 95):.2f}")
            if minimum == 30:
                names = {str(r["keeper_id"]): r["keeper"] for r in s.rows}
                without = {names[v[0][3].split("|")[0]]: correlation(figures[:k] + figures[k + 1:], links[:k] + links[k + 1:]) for k, v in enumerate(by)}
                print("  leaving out one keeper: " + ", ".join(f"{name} {value:.2f}" for name, value in sorted(without.items(), key=lambda x: x[1])))


if __name__ == "__main__":
    main()
