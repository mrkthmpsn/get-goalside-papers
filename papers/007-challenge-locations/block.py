"""The two block definitions from groups of players, for paper 007's comparison.

The block used in the paper, and the one from the outermost players, are `goalside`'s
(`goalside.block.team_block`, the `"simple"` and `"outermost"` definitions), as are the zones,
the distance outside the outline and the scaling onto a typical block. Positions are turned so
the defending team's own goal is on the left (`locations.turned`), so "deeper" is smaller x, and
a defender is placed against the block of the other nine outfield players.

This module adds the two definitions that split the nine into groups, which script 2 compares
with `goalside`'s:

- **Groups:** defence, midfield and attack, either by the players' positions (`units_by_position`:
  the split of the sorted x values into three groups with the smallest within-group sum of
  squares, found by trying every split) or by their listed roles (`units_by_role`).
- **Block:** `group_block` puts each line at its group's deepest player and the sides at the
  widest players, as a `goalside` `Block`, whose `midpoint` then holds the midfield line.
"""

from itertools import combinations

import numpy as np
from goalside.block import Block

UNITS = ("defence", "midfield", "attack")
#: Listed roles by unit.
ROLE_UNITS = {**dict.fromkeys(("LB", "LCB", "CB", "RCB", "RB", "LWB", "RWB"), "defence"),
              **dict.fromkeys(("LDM", "DM", "RDM", "LM", "CM", "RM", "AM"), "midfield"),
              **dict.fromkeys(("LW", "CF", "RW"), "attack")}
#: The paper's names for `goalside.block`'s zones, in the same order.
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


def group_block(points: np.ndarray, unit: np.ndarray) -> Block:
    """The block with each line at its unit's deepest player and the sides at the widest players.

    A unit with no players takes the line of the unit before it, or the deepest player's x for
    defence, and the lines are kept in order when the units overlap.
    """
    x = points[:, 0]
    out = []
    for u in range(3):
        members = x[unit == u]
        out.append(members.min() if len(members) else out[-1] if out else x.min())
    defensive, midfield, front = np.maximum.accumulate(np.array(out))
    return Block(float(defensive), float(midfield), float(front), float(points[:, 1].min()), float(points[:, 1].max()))


def line_gap(x: float, block: Block) -> float:
    """Metres in front of (+) or behind (-) the nearest of the block's three lines."""
    gaps = x - np.array(block.lines)
    return float(gaps[np.argmin(np.abs(gaps))])
