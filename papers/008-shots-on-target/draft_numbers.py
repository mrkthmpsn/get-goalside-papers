"""Counts and shares quoted in the paper that no other script prints."""

import numpy as np

from footedness import FEET
from model import HELD, Model, Study
from shots import HEIGHT_EDGES, OUTCOMES, is_modelled, read

REACH = [0, 0.5, 1, 2, 3, 99]
OFF_LINE = [0, 1, 2, 3, 5, 99]


def mix(s, i):
    return " | ".join(f"{100 * np.mean(s.y[i] == j):.0f}" for j in range(5))


def table(s, title, groups):
    print(f"\n{title}\n| Group | Shots | " + " | ".join(OUTCOMES) + " |")
    for label, i in groups:
        print(f"| {label} | {i.sum():,} | {mix(s, i)} |")


def main():
    s = Study()
    every = [r for r in read("shots.jsonl.gz") if is_modelled(r)]
    print(f"shots without penalties: {len(every):,}; women's shots on target {s.women.sum():,}, men's {(~s.women).sum():,}")
    print(f"matches: women's {len(set(s.matches[s.women])):,}, men's {len(set(s.matches[~s.women])):,}; keepers {len(set(s['keeper_id'])):,}")
    print({k: int(s[k].sum()) for k in ("header", "deflected", "free_kick", "first_time")}, "techniques", s.techniques)
    reach = s["reach"]
    table(s, "By reach (m)", [(f"{a}-{b}", (reach >= a) & (reach < b)) for a, b in zip(REACH, REACH[1:])])
    off_line = s["off_line"]
    table(s, "By keeper's distance off the line (m)", [(f"{a}-{b}", (off_line >= a) & (off_line < b)) for a, b in zip(OFF_LINE, OFF_LINE[1:])])
    band = np.searchsorted(HEIGHT_EDGES, s["height"], side="left")
    table(s, "By height", [(name, band == b) for b, name in enumerate(("ground", "low", "middle", "high", "top"))])
    post = s["inside_post"]
    table(s, "By distance inside the post (m)", [(f"{a}-{b}", (post >= a) & (post < b)) for a, b in ((-9, .5), (.5, 1), (1, 2), (2, 4))])
    d = s["distance"]
    table(s, "By distance (m)", [(f"{a}-{b}", (d >= a) & (d < b)) for a, b in ((0, 6), (6, 11), (11, 16.5), (16.5, 25), (25, 99))])
    v = s.speed["speed"]
    table(s, "By speed (m/s)", [(f"{a}-{b}", (v >= a) & (v < b)) for a, b in ((5, 10), (10, 15), (15, 20), (20, 25), (25, 30), (30, 35.01))])
    table(s, "Women's and men's", [("women", s.women), ("men", ~s.women)])
    header = s["header"]
    print(f"\nmedian speed: headers {np.median(v[header]):.1f}, others {np.median(v[~header]):.1f}; women {np.median(v[s.women]):.1f}, men {np.median(v[~s.women]):.1f}")
    foot = np.isin(s["body_part"], FEET)
    print("foot shots on target", foot.sum())
    used, typical = s.speed["used"], s.speed["typical"]
    print(f"model with speed: shots replaced fast {(v > 35).sum()}, slow {(v < 5).sum()}")
    # two shots of 0.1s error, for the walkthrough
    for metres, time in ((6, 0.4), (20, 1.0)):
        print(metres, time, [round(metres / (time + e), 1) for e in (-0.1, 0, 0.1)])
    # out-of-sample match between predicted and actual, worst fifth
    m = Model(s.XS, s.y)
    print("mean predicted held", m.predict(s.XS)[:, HELD].mean())


if __name__ == "__main__":
    main()
