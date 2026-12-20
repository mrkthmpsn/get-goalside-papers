"""The paper's figures, written to `figures/`. Run after model.py, calibration.py, timing.py, gender.py,
keepers.py and seasons.py.

StatsBomb asks for its logo on published analysis. `statsbomb-logo.png` is `hudl-statsbomb-logo-default` from
https://statsbomb.com/media-pack/, and every figure made from its data carries it.
"""

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

import figure_style as style  # noqa: E402
import speed as sp  # noqa: E402
from model import Model, Study  # noqa: E402
from shots import HEIGHT_EDGES, OUTCOMES, OUTPUTS  # noqa: E402

FIGURES = Path(__file__).parent / "figures"
LOGO = Path(__file__).parent / "statsbomb-logo.png"
COLOURS = dict(zip(OUTCOMES, ["#f47230", "#257de0", "#00b894", "#f2a600", "#ee7fac"]))
NAMES = dict(goal="Goal", held="Held", out="Out of play", loose_safe="Loose, safe", loose_danger="Loose, in danger")
BLUE, GREY = COLOURS["held"], "#9c9c9c"


def credit(fig):
    fig.text(0.985, 0.012, style.CREDIT, ha="right", va="bottom", fontsize=style.SMALL, color=style.SECONDARY)
    if LOGO.exists():
        ax = fig.add_axes([0.015, 0.008, 0.16, 0.05])
        ax.imshow(plt.imread(LOGO))
        ax.axis("off")


def clean(ax, grid=None):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(style.MARKING)
    ax.tick_params(length=0, colors=style.SECONDARY)
    if grid:
        ax.grid(axis=grid, color="#e6e5e1", linewidth=0.8)
        ax.set_axisbelow(True)


def inputs_drawn():
    """A shot seen from above, with metres measured from the middle of the goal."""
    fig, ax = plt.subplots(figsize=(8, 6.2))
    fig.suptitle("The inputs measured around the goal, seen from above", x=0.04, ha="left", y=0.97)
    post, line = 3.66, 0.0
    ball, keeper, crossing = np.array([-5.0, -14.0]), np.array([-1.0, -3.0]), np.array([2.2, line])
    level = np.array([ball[0] + (crossing[0] - ball[0]) * (keeper[1] - ball[1]) / (line - ball[1]), keeper[1]])
    side = np.array([-(keeper - ball)[1], (keeper - ball)[0]]) / np.hypot(*(keeper - ball)) * 1.5
    ax.add_patch(Polygon([ball + side, keeper + side, keeper - side, ball - side], color="#eeeeec", linewidth=0))
    ax.plot([-10, 8], [line, line], color=style.MARKING, linewidth=1.5)
    for x in (-post, post):
        ax.add_patch(Rectangle((x - 0.09, 0), 0.18, 1.3, color=style.INK))
    ax.plot([-post, post], [1.3, 1.3], color=style.MARKING, linewidth=1)
    ax.annotate("", crossing, ball, arrowprops=dict(arrowstyle="-|>", color=style.INK, linewidth=1.5, shrinkA=8, shrinkB=0))
    ax.plot(*zip(keeper, level), color=BLUE, linewidth=3, solid_capstyle="round")
    ax.plot([keeper[0], keeper[0]], [keeper[1], line], color=COLOURS["out"], linewidth=3, solid_capstyle="butt")
    ax.plot([crossing[0], post - 0.09], [0.3, 0.3], color=COLOURS["goal"], linewidth=3, solid_capstyle="butt")
    ax.add_patch(Circle(ball, 0.28, facecolor="white", edgecolor=style.INK, linewidth=1.5, zorder=3))
    ax.add_patch(Circle(keeper, 0.42, color=style.INK, zorder=3))
    for x, y, inside in ((-2.9, -8.9, True), (2.6, -7.0, False)):
        ax.add_patch(Circle((x, y), 0.42, color=GREY, zorder=3))
    ax.text(*(ball + [0.7, -0.1]), "Ball at the shot", va="center")
    ax.text(keeper[0] - 0.7, keeper[1], "Goalkeeper", ha="right", va="center")
    ax.text(level[0] + 0.35, level[1], "Reach", va="center", fontweight="bold")
    ax.text(keeper[0] - 0.3, -1.3, "Distance off\nthe line", ha="right", va="center", fontweight="bold")
    ax.text(4.1, 0.65, "Distance inside\nthe post", va="center", fontweight="bold")
    ax.text(-2.2, -9.3, "Player in the channel", va="center")
    ax.text(3.3, -7.0, "Player outside the channel", va="center")
    ax.text(-9.8, 0.3, "Goal line", color=style.SECONDARY)
    ax.text(-9.8, -7.0, "Channel: 1.5m either\nside of the line from\nball to goalkeeper", va="center", color=style.SECONDARY)
    ax.set(xlim=(-10, 9.6), ylim=(-15, 1.7), aspect="equal")
    ax.axis("off")
    fig.subplots_adjust(0.02, 0.02, 0.98, 0.92)
    style.save(fig, FIGURES / "fig1-inputs.png")


def stack(ax, s, groups):
    """One bar per group, split by result; shares of 9% and over are labelled."""
    for row, (_, i) in enumerate(groups):
        left = 0
        for j, o in enumerate(OUTCOMES):
            share = 100 * np.mean(s.y[i] == j)
            ax.barh(row, share, left=left, height=0.66, color=COLOURS[o], edgecolor="white", linewidth=2)
            if share >= 8.5:
                ax.text(left + share / 2, row, f"{share:.0f}", ha="center", va="center", fontsize=style.SMALL, color=style.INK)
            left += share
        ax.text(101.5, row, f"{i.sum():,}", va="center", fontsize=style.SMALL, color=style.SECONDARY)
    ax.set_yticks(range(len(groups)), [g[0] for g in groups], color=style.INK)
    ax.set(xlim=(0, 112), xticks=[])
    ax.invert_yaxis()
    clean(ax)
    ax.spines["bottom"].set_visible(False)
    ax.text(101.5, -0.72, "Shots", fontsize=style.SMALL, color=style.SECONDARY)


def outcomes_by_input(s):
    reach, height = s["reach"], np.searchsorted(HEIGHT_EDGES, s["height"], side="left")
    edges = [0, 0.5, 1, 2, 3, 99]
    by_reach = [(f"{a} to {b}m" if b < 99 else "3m or more", (reach >= a) & (reach < b)) for a, b in zip(edges, edges[1:])]
    names = ["Along the ground", "Up to 0.5m", "0.5 to 1.2m", "1.2 to 1.8m", "Above 1.8m"]
    by_height = [(name, height == b) for b, name in enumerate(names)]
    fig, axes = plt.subplots(2, 1, figsize=(8, 7.6), height_ratios=[5, 5])
    fig.suptitle("What happens to shots on target, by reach and height", x=0.03, ha="left", y=0.98)
    for ax, title, groups in zip(axes, ("Reach: how far to the side the ball passes (% of shots)", "Height of the ball (% of shots)"), (by_reach, by_height)):
        stack(ax, s, groups)
        ax.set_title(title, loc="left", fontweight="bold", pad=18)
    handles = [Rectangle((0, 0), 1, 1, color=COLOURS[o]) for o in OUTCOMES]
    fig.legend(handles, [NAMES[o] for o in OUTCOMES], loc="upper left", bbox_to_anchor=(0.02, 0.95), ncols=5, frameon=False,
               handlelength=1, handleheight=1, columnspacing=1.3, handletextpad=0.5)
    fig.subplots_adjust(0.19, 0.06, 0.98, 0.83, hspace=0.36)
    credit(fig)
    style.save(fig, FIGURES / "fig2-reach-and-height.png")


def calibration():
    """Expected against actual shares, in five equal groups of shots for each result."""
    table = json.loads((OUTPUTS / "calibration.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(2, 3, figsize=(8, 6.3), sharex=True, sharey=True)
    fig.suptitle("The model's chances match what happened", x=0.03, ha="left", y=0.975)
    for ax, o in zip(axes.flat, OUTCOMES):
        ax.plot([0, 100], [0, 100], color=GREY, linewidth=1.5, dashes=(4, 3))
        for r in table[o]:
            ax.plot(r["expected"], r["actual"], "o", color=COLOURS[o], markersize=9, markeredgecolor="white", markeredgewidth=1.2)
        ax.set_title(NAMES[o], loc="left", fontweight="bold")
        ax.set(xlim=(-4, 100), ylim=(-4, 100), xticks=range(0, 101, 25), yticks=range(0, 101, 25), aspect="equal")
        clean(ax, "both")
    axes[0, 2].tick_params(labelbottom=True)
    note = axes[1, 2]
    note.axis("off")
    note.text(0, 78, "Each dot is a fifth of\nthe shots on target.\n\nOn the dashed line, the\nmodel expected exactly\nwhat happened.", va="top")
    fig.supxlabel("Chance the model gave (%)", fontsize=style.BODY, x=0.5, y=0.06)
    fig.supylabel("Shots that ended that way (%)", fontsize=style.BODY, x=0.02, y=0.53)
    fig.subplots_adjust(0.11, 0.15, 0.98, 0.86, wspace=0.16, hspace=0.24)
    credit(fig)
    style.save(fig, FIGURES / "fig3-calibration.png")


def outcomes_by_speed(s):
    m, speeds = Model(s.XS, s.y), np.arange(8, 31)
    shares = np.array([m.average(s.XS, s.speed_columns(), sp.fixed(v)) for v in speeds])
    fig, ax = plt.subplots(figsize=(8, 5.2))
    fig.suptitle("Faster shots are held less often", x=0.03, ha="left", y=0.97)
    for j, o in enumerate(OUTCOMES):
        ax.plot(speeds, shares[:, j], color=COLOURS[o], linewidth=3 if o == "held" else 2, solid_capstyle="round")
        ax.plot(30, shares[-1, j], "o", color=COLOURS[o], markersize=8, markeredgecolor="white", markeredgewidth=1.5)
    place = {o: shares[-1, j] for j, o in enumerate(OUTCOMES)}
    place.update(goal=19.8, loose_safe=15.6, held=11.4)  # apart enough to read; the ends are at 17, 16 and 13
    for o, y in place.items():
        ax.text(30.5, y, NAMES[o], va="center", fontweight="bold" if o == "held" else "normal")
    ax.set(xlim=(8, 35), ylim=(0, 72), xticks=range(10, 31, 5), yticks=range(0, 71, 10), xlabel="Shot speed (m/s)",
           ylabel="Average chance of each result (%)")
    clean(ax, "y")
    fig.subplots_adjust(0.09, 0.17, 0.98, 0.88)
    credit(fig)
    style.save(fig, FIGURES / "fig4-speed.png")


def timing_error():
    """The variation in speed, split into real differences and timing error."""
    r = json.loads((OUTPUTS / "timing_error.json").read_text(encoding="utf-8"))
    time, spread = np.array(r["table"]).T
    t = np.linspace(0.21, 1.4, 300)
    fig, ax = plt.subplots(figsize=(8, 6))
    fig.suptitle("Speeds vary most on the shortest shots", x=0.03, ha="left", y=0.975)
    fig.text(0.03, 0.9, "Each dot is a tenth of the shots on target", ha="left", va="center")
    curve = lambda fit: 100 * np.hypot(fit[0], fit[1] / t)
    real = 100 * r["real"]
    ax.fill_between(t, 0, real, color="#e9e9e7", linewidth=0)
    ax.fill_between(t, real, curve((r["real"], r["error"])), color=BLUE, alpha=0.16, linewidth=0)
    ax.plot(t, curve((r["real"], r["error"])), color=BLUE, linewidth=2)
    ax.plot(t, curve(r["left_out"][0]), color=style.SECONDARY, linewidth=1.5, dashes=(6, 4))
    ax.plot(time, 100 * spread, "o", color=style.INK, markersize=8, markeredgecolor="white", markeredgewidth=1.5)
    ax.text(0.8, real / 2 - 1, "Real differences between shots", ha="center", va="center")
    ax.text(0.265, 27, "Added by\ntiming errors", va="center")
    note = dict(color=style.MARKING, linewidth=1)
    ax.text(0.52, 69, f"Closest curve without the first dot:\ntiming error of {r['left_out'][0][1]:.2f}s", va="center")
    ax.plot([0.275, 0.51], [66, 69], **note)
    ax.text(0.52, 53, f"Closest curve with all ten dots:\ntiming error of {r['error']:.2f}s", va="center")
    ax.plot([0.262, 0.51], [49.5, 53], **note)
    ax.set(xlim=(0.15, 1.42), ylim=(0, 85), xticks=np.arange(0.2, 1.41, 0.2), yticks=range(0, 81, 20),
           xlabel="How long the shots should have taken (s)", ylabel="How much their speeds vary (%)")
    clean(ax, "y")
    fig.subplots_adjust(0.09, 0.15, 0.98, 0.86)
    credit(fig)
    style.save(fig, FIGURES / "fig5-timing-error.png")


def held_gap():
    g = json.loads((OUTPUTS / "gender.json").read_text(encoding="utf-8"))
    rows = [("Raw data", "all shots: raw held"), ("Like for like,\nwithout speed", "all shots: held, no speed"),
            ("Like for like,\nwith speed", "all shots: held, with speed")]
    fig, ax = plt.subplots(figsize=(8, 3.9))
    fig.suptitle("The gap in held shots goes once speed is included", x=0.03, ha="left", y=0.96)
    ax.axvline(0, color=style.SECONDARY, linewidth=1.5)
    for y, (label, key) in enumerate(rows):
        value, low, high = g[key]
        ax.plot([low, high], [y, y], color=BLUE, linewidth=4, alpha=0.35, solid_capstyle="round")
        ax.plot(value, y, "o", color=BLUE, markersize=11, markeredgecolor="white", markeredgewidth=1.5)
        ax.text(value, y - 0.2, f"{value:+.1f}".replace("-", "−"), ha="center", va="bottom", fontsize=style.NUMBER, fontweight="bold")
    ax.set_yticks(range(3), [r[0] for r in rows], color=style.INK)
    ax.set(ylim=(2.5, -0.75), xlim=(-4, 10.5), xticks=range(-4, 11, 2), xlabel="Held shots, women's matches minus men's (percentage points)")
    ax.set_xticks(range(-4, 11, 2), [f"{x:+d}".replace("-", "−") if x else "0" for x in range(-4, 11, 2)])
    clean(ax, "x")
    fig.subplots_adjust(0.2, 0.25, 0.97, 0.87)
    credit(fig)
    style.save(fig, FIGURES / "fig6-women-and-men.png")


SHORT = {"Aline Villares Reis": "Aline Reis", "Aubrey Renee Kingsbury": "Aubrey Kingsbury", "Rebecca Leigh Spencer": "Rebecca Spencer",
         "Keylor Navas Gamboa": "Keylor Navas", "Heurelho da Silva Gomes": "Heurelho Gomes", "Vicente Guaita Panadero": "Vicente Guaita"}


TEAMS = {"OGC Nice": "Nice", "Inter Milan": "Inter", "Costa Adeje Tenerife": "Tenerife", "Manchester United": "Man United", "Swansea City": "Swansea",
         "West Ham United": "West Ham", "Tottenham Hotspur": "Tottenham", "Republic of Ireland": "Ireland", "Brighton & Hove Albion": "Brighton",
         "Manchester City": "Man City", "Yeovil Town": "Yeovil"}


def where(r):
    """A goalkeeper's teams, with the seasons for up to two of them and the number of seasons otherwise."""
    stints = []
    for part in r["where"].split("; "):
        team, season = part.split(", ", 1)[0], part.rsplit(" ", 1)[1]
        for ending in (" Women's", " LFC", " WFC", " Women", " W"):
            team = team.removesuffix(ending)
        stints.append((TEAMS.get(team, team), season[:5] + season[7:] if "/" in season else season))
    if len(stints) < 3:
        return ", ".join(" ".join(s) for s in stints)
    return ", ".join(dict.fromkeys(team for team, _ in stints)) + f" ({len(stints)} seasons)"


def keepers(outcome, title, filename, top_value):
    """What happened and the best estimate of talent level for ten goalkeepers, in shots and per 100 shots."""
    with open(OUTPUTS / f"keepers_{outcome}.csv", encoding="utf-8") as f:
        top = [r for r in csv.DictReader(f) if int(r["shots"]) >= 60][:10]
    fig, axes = plt.subplots(1, 2, figsize=(8, 7.4), sharey=True)
    fig.suptitle(title, x=0.03, ha="left", y=0.975)
    for ax, columns, label in zip(axes, (("best", "low", "high"), ("per_100", "per_100_low", "per_100_high")), ("In total", "Per 100 shots faced")):
        ax.axvline(0, color=style.SECONDARY, linewidth=1.5)
        for y, r in enumerate(top):
            best, low, high = (float(r[k]) for k in columns)
            ax.plot([low, high], [y, y], color=BLUE, linewidth=4, alpha=0.35, solid_capstyle="round")
            ax.plot(best, y, "o", color=BLUE, markersize=9, markeredgecolor="white", markeredgewidth=1.5)
            happened = float(r["difference"]) * (1 if label == "In total" else 100 / int(r["shots"]))
            ax.plot(happened, y, "o", color="white", markersize=8, markeredgecolor=style.INK, markeredgewidth=1.5)
        ax.set(ylim=(9.6, -0.6), xlim=(-5, top_value + 1), xticks=range(-5, top_value + 1, 5))
        ax.set_title(label, loc="left", fontweight="bold")
        clean(ax, "x")
    axes[0].set_yticks(range(10), [f"{SHORT.get(r['keeper'], r['keeper'])}, {r['shots']} shots\n{where(r)}" for r in top], color=style.INK)
    fig.supxlabel("Shots " + ("held" if outcome == "held" else "kept out") + " above expected", fontsize=style.BODY, x=0.695, y=0.055)
    handles = [plt.Line2D([], [], marker="o", linestyle="", color="white", markersize=8, markeredgecolor=style.INK, markeredgewidth=1.5),
               plt.Line2D([], [], marker="o", linestyle="", color=BLUE, markersize=9),
               plt.Line2D([], [], color=BLUE, linewidth=4, alpha=0.35, solid_capstyle="round")]
    fig.legend(handles, ["What happened", "Best estimate of talent level", "95% confidence interval"], loc="upper left", bbox_to_anchor=(0.02, 0.945),
               ncols=3, frameon=False, handletextpad=0.4, columnspacing=1.6, handlelength=1.4)
    fig.subplots_adjust(0.42, 0.125, 0.97, 0.85, wspace=0.14)
    credit(fig)
    style.save(fig, FIGURES / filename)


# Dots to name: the goalkeeper, which of their pairs (in order of season), and where the name goes.
NAMED = {"Anke Preuß": ("Preuß", {0: "right"}), "Ellie Roebuck": ("Roebuck", {0: "right"}), "Sophie Baggaley": ("Baggaley", {0: "right", 1: "left"}),
         "Grace Moloney": ("Moloney", {0: "below"}), "Manuela Zinsberger": ("Zinsberger", {0: "right"}), "Rebecca Leigh Spencer": ("Spencer", {0: "above"})}


def years(season):
    """2018/2019 as 18/19, from a keeper|competition|season label."""
    return "/".join(part[2:] for part in season.split("|")[2].split("/"))


def season_pairs(s):
    names = {str(r["keeper_id"]): r["keeper"] for r in s.rows}
    with open(OUTPUTS / "season_pairs.csv", encoding="utf-8") as f:
        pairs = [(names[r["earlier_season"].split("|")[0]], float(r["earlier"]), float(r["later"]), years(r["earlier_season"]), years(r["later_season"]))
                 for r in csv.DictReader(f)]
    x, y = np.array([p[1:3] for p in pairs]).T
    fig, ax = plt.subplots(figsize=(8, 7))
    fig.suptitle("Held shots above expected, one season to the next", x=0.03, ha="left", y=0.975)
    ax.axhline(0, color=style.SECONDARY, linewidth=1)
    ax.axvline(0, color=style.SECONDARY, linewidth=1)
    ax.plot(x, y, "o", color=BLUE, markersize=10, markeredgecolor="white", markeredgewidth=1.5)
    places = dict(right=(0.55, 0, "left", "center"), left=(-0.55, 0, "right", "center"), above=(0, 0.6, "center", "bottom"), below=(0, -0.6, "center", "top"))
    for keeper, (label, chosen) in NAMED.items():
        own = [p[1:] for p in pairs if p[0] == keeper]
        for k, place in chosen.items():
            dx, dy, ha, va = places[place]
            ax.text(own[k][0] + dx, own[k][1] + dy, f"{label}\n{own[k][2]}, {own[k][3]}", ha=ha, va=va, fontsize=style.SMALL, linespacing=1.05)
    limit = 5 * np.ceil(max(np.abs(x).max(), np.abs(y).max()) / 5)
    ax.plot([-limit, limit], [-limit, limit], color=GREY, linewidth=1.5, linestyle=":", zorder=1)
    ax.text(12, 10.9, "Same in both\nseasons", va="top", color=style.SECONDARY)
    for a, b, words in ((1, 0.95, "Above expected in both"), (-1, -0.95, "Below expected in both")):
        ax.text(a * 0.4, b * limit, words, ha="left" if a > 0 else "right", va="center", color=style.SECONDARY)
    ticks = np.arange(-limit, limit + 1, 5)
    names = [f"{int(v):+d}".replace("-", "−") if v else "0" for v in ticks]
    ax.set(xlim=(-limit, limit), ylim=(-limit, limit), aspect="equal")
    ax.set_xticks(ticks, names)
    ax.set_yticks(ticks[1:], names[1:])
    ax.set(xlabel="First season: held above expected, per 100 shots", ylabel="Next season: held above expected, per 100 shots")
    clean(ax, "both")
    fig.subplots_adjust(0.12, 0.14, 0.97, 0.92)
    credit(fig)
    style.save(fig, FIGURES / "fig9-seasons.png")


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    style.apply()
    study = Study()
    inputs_drawn()
    outcomes_by_input(study)
    calibration()
    outcomes_by_speed(study)
    timing_error()
    held_gap()
    keepers("held", "Most likely to have above-average talent for holding shots", "fig7-held.png", 20)
    keepers("goal", "Most likely to have above-average talent for preventing goals", "fig8-goals.png", 15)
    season_pairs(study)
