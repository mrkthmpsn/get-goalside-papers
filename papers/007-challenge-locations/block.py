"""The defending team's block at an encounter, and the encounter's place relative to it, for paper 007.

Positions are turned so the defending team's own goal is on the left (`locations.turned`, which calls `goalside`'s `to_pitch_frame`), so
"deeper" is smaller x. A player is placed against the block of the other nine outfield players at
the encounter's frame, since nobody could be outside a block that included them:

- **Units:** the players in three units, defence, midfield and attack, either by their
  positions (`units_by_position`: the split of the sorted x values into three groups with
  the smallest within-group sum of squares, found by trying every split) or by their listed
  roles (`units_by_role`).
- **Lines:** four ways. `"pair"` puts the defensive line halfway between the two deepest of the
  nine, the front line halfway between the two furthest forward, and the middle one at the
  midpoint between them, splitting the block into a back half and a front half. `"outer"` puts the
  defensive and front lines at the deepest and furthest forward players, with the midpoint between
  them. `"deepest"` puts each at its unit's deepest player, and `"centre"` at its unit's
  mean x.
- **Edges:** the block's two sides, three ways. `"pair"` puts each halfway between the two widest
  players on that side, `"box"` at the widest, and `"hull"` at the convex hull of the nine level
  with the encounter (its full width when the encounter is deeper or higher than every
  outfield player).

`place` puts an encounter in a zone along the pitch (behind the defensive line, between two
lines, in front of the front line) and across it (inside the block's width, or wide on the
defending team's left, +y, or right, -y). `scaled` places it on a reference pitch, as the share
of the way through the gap it falls in.
`outside_outline` is the distance to the convex hull, 0 inside it.
"""

from dataclasses import dataclass
from itertools import combinations

import numpy as np

PITCH_HALF_LENGTH, PITCH_HALF_WIDTH = 52.5, 34.0
UNITS = ("defence", "midfield", "attack")
#: Listed roles by unit.
ROLE_UNITS = {**dict.fromkeys(("LB", "LCB", "CB", "RCB", "RB", "LWB", "RWB"), "defence"),
              **dict.fromkeys(("LDM", "DM", "RDM", "LM", "CM", "RM", "AM"), "midfield"),
              **dict.fromkeys(("LW", "CF", "RW"), "attack")}
ALONG = ("behind the defensive line", "back half of the block", "front half of the block",
         "in front of the front line")
ACROSS = ("wide, defending team's right", "inside the width", "wide, defending team's left")


def units_by_position(x: np.ndarray) -> np.ndarray:
    """Each player's unit index (0 defence, 1 midfield, 2 attack) from the best split of their sorted x into three groups."""
    order = np.argsort(x)
    sorted_x = x[order]
    best, cuts = np.inf, None
    for i, j in combinations(range(1, len(x)), 2):
        cost = sum(((g - g.mean()) ** 2).sum() for g in (sorted_x[:i], sorted_x[i:j], sorted_x[j:]))
        if cost < best:
            best, cuts = cost, (i, j)
    unit = np.empty(len(x), dtype=int)
    unit[order] = np.repeat([0, 1, 2], [cuts[0], cuts[1] - cuts[0], len(x) - cuts[1]])
    return unit


def units_by_role(roles: list[str]) -> np.ndarray:
    """Each player's unit index from their listed role (`ROLE_UNITS`)."""
    return np.array([UNITS.index(ROLE_UNITS[r]) for r in roles])


def lines(x: np.ndarray, unit: np.ndarray, at: str) -> np.ndarray:
    """The three lines along x: at each unit's deepest player (`"deepest"`) or mean (`"centre"`), `"pair"` or `"outer"`.

    `"pair"` is the midpoint of the two deepest players, the midpoint of the two furthest forward,
    and between them the midpoint of those two lines, whatever the units. `"outer"` is the same with
    the single deepest and furthest forward players.

    A unit with no players takes the line of the unit before it, or the deepest player's x for defence.
    """
    out = []
    for u in range(3):
        members = x[unit == u]
        if len(members):
            out.append(members.mean() if at == "centre" else members.min())
        else:
            out.append(out[-1] if out else x.min())
    if at == "pair":
        ends = np.sort(x)
        out[0], out[2] = ends[:2].mean(), ends[-2:].mean()
        out[1] = (out[0] + out[2]) / 2
    elif at == "outer":
        out = [x.min(), (x.min() + x.max()) / 2, x.max()]
    return np.maximum.accumulate(np.array(out))  # keeps the lines in order when units overlap


def hull_width_at(points: np.ndarray, at_x: float) -> tuple[float, float]:
    """The (lowest, highest) y of the convex hull of `points` along the vertical line x = `at_x`."""
    from scipy.spatial import ConvexHull

    if not points[:, 0].min() <= at_x <= points[:, 0].max():
        return float(points[:, 1].min()), float(points[:, 1].max())
    corners = points[ConvexHull(points).vertices]
    ys = []
    for (x0, y0), (x1, y1) in zip(corners, np.roll(corners, -1, axis=0)):
        if min(x0, x1) <= at_x <= max(x0, x1):
            ys += [y0, y1] if x0 == x1 else [y0 + (at_x - x0) * (y1 - y0) / (x1 - x0)]
    return float(min(ys)), float(max(ys))


def outside_outline(x: float, y: float, points: np.ndarray) -> float:
    """Metres from (`x`, `y`) to the nearest point of the convex hull of `points`; 0 inside it."""
    from scipy.spatial import ConvexHull

    point, hull = np.array([x, y], dtype=float), ConvexHull(points)
    if (hull.equations[:, :2] @ point + hull.equations[:, 2] <= 1e-9).all():
        return 0.0
    start = points[hull.vertices]
    step = np.roll(start, -1, axis=0) - start
    along = np.clip(((point - start) * step).sum(axis=1) / (step ** 2).sum(axis=1), 0, 1)
    return float(np.linalg.norm(start + along[:, None] * step - point, axis=1).min())


def edges(points: np.ndarray, at_x: float, kind: str) -> tuple[float, float]:
    """The block's (right, left) sides in y: midway between the two widest players on each side (`"pair"`),
    at the widest (`"box"`), or the hull's level with `at_x` (`"hull"`)."""
    if kind == "hull":
        return hull_width_at(points, at_x)
    if kind == "pair":
        y = np.sort(points[:, 1])
        return float(y[:2].mean()), float(y[-2:].mean())
    return float(points[:, 1].min()), float(points[:, 1].max())


@dataclass(frozen=True)
class Place:
    """An encounter's place relative to its block."""

    along: int  # index into ALONG
    across: int  # index into ACROSS
    line_gap_m: float  # metres in front of (+) or behind (-) the nearest line
    lines: tuple[float, float, float]
    edges: tuple[float, float]


def place(x: float, y: float, outfield: np.ndarray, unit: np.ndarray, at: str, edge_kind: str) -> Place:
    """Where the point (`x`, `y`) falls against the block of the other `outfield` players' (x, y) positions."""
    line = lines(outfield[:, 0], unit, at)
    right, left = edges(outfield, x, edge_kind)
    along = int(np.searchsorted(line, x, side="right"))
    across = 0 if y < right else 2 if y > left else 1
    gaps = x - line
    return Place(along, across, float(gaps[np.argmin(np.abs(gaps))]), tuple(line), (right, left))


def share(value: float, low: float, high: float) -> float:
    """How far `value` is from `low` to `high`, as a share; 0 when the gap is empty."""
    return 0.0 if high == low else (value - low) / (high - low)


def scaled(x: float, y: float, p: Place, reference_lines: np.ndarray, reference_edges: tuple[float, float]) -> tuple[float, float]:
    """The point on a reference pitch whose lines and edges sit at `reference_lines` and `reference_edges`.

    Along the pitch the point keeps its share of the way between the two markers either side of
    it, among the own goal line, the three lines and the far goal line; across it, its share of
    the way across the block, or from the block's side to the touchline when it is wide.
    """
    markers = np.r_[-PITCH_HALF_LENGTH, p.lines, PITCH_HALF_LENGTH]
    reference = np.r_[-PITCH_HALF_LENGTH, reference_lines, PITCH_HALF_LENGTH]
    i = p.along
    sx = reference[i] + share(x, markers[i], markers[i + 1]) * (reference[i + 1] - reference[i])
    (right, left), (ref_right, ref_left) = p.edges, reference_edges
    if p.across == 1:
        sy = ref_right + share(y, right, left) * (ref_left - ref_right)
    elif p.across == 2:
        sy = ref_left + share(y, left, PITCH_HALF_WIDTH) * (PITCH_HALF_WIDTH - ref_left)
    else:
        sy = ref_right - share(-y, -right, PITCH_HALF_WIDTH) * (ref_right + PITCH_HALF_WIDTH)
    return float(sx), float(sy)
