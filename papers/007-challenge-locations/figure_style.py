"""Readable figures: one width, a smallest text size, and a check on every figure saved.

A figure is shown at about 850 pixels wide on a page, whatever its size in inches, so text
shrinks as the figure gets wider. At `WIDTH_IN` inches, 10 pt text shows at about 15 pixels,
close to the page's own text. `save` draws a figure and raises if any text is smaller than
`SMALL`, runs off the figure or overlaps other text, so that a figure that cannot be read is
never written.
"""

from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.text import Text

WIDTH_IN = 8.0
SMALL, BODY, TITLE, NUMBER = 10, 11, 14, 17  # pt: the smallest text, labels, the title, numbers to read first
INK, SECONDARY, MARKING = "#191919", "#595959", "#c9c8c4"
CREDIT = "Data: SkillCorner open data (https://github.com/SkillCorner/opendata)"


def apply() -> None:
    """Set matplotlib's defaults to these sizes and colours."""
    plt.rcParams.update({
        "font.size": BODY, "axes.titlesize": BODY, "axes.labelsize": BODY, "xtick.labelsize": SMALL,
        "ytick.labelsize": SMALL, "legend.fontsize": BODY, "figure.titlesize": TITLE, "figure.titleweight": "bold",
        "text.color": INK, "axes.labelcolor": INK, "axes.titlecolor": INK, "figure.dpi": 100, "savefig.dpi": 200,
    })


def drawn_text(fig: Figure) -> list[Text]:
    """Every piece of text the figure shows; axes switched off show only their title and the text drawn on them."""
    found = [*fig.texts, *([fig._suptitle] if fig._suptitle else []), *(t for leg in fig.legends for t in leg.get_texts())]
    for ax in fig.axes:
        found += [ax.title, *ax.texts, *(ax.get_legend().get_texts() if ax.get_legend() else [])]
        if ax.axison:
            found += [ax.xaxis.label, ax.yaxis.label, *ax.get_xticklabels(), *ax.get_yticklabels()]
    unique = {id(t): t for t in found}.values()
    return [t for t in unique if t.get_visible() and t.get_text().strip()]


def problems(fig: Figure) -> list[str]:
    """What would make the figure hard to read: its width, and text that is too small, cut off or overlapping."""
    fig.canvas.draw()
    found = []
    if fig.get_figwidth() > WIDTH_IN:
        found.append(f"{fig.get_figwidth():g} in wide; text shrinks beyond {WIDTH_IN:g} in")
    renderer = fig.canvas.get_renderer()
    shown = drawn_text(fig)
    boxes = [(t.get_text().replace("\n", " "), t.get_window_extent(renderer)) for t in shown]
    for text in shown:
        if text.get_fontsize() < SMALL:
            found.append(f"{text.get_text()!r} is {text.get_fontsize():g} pt, under {SMALL}")
    for text, box in boxes:
        if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width + 1 or box.y1 > fig.bbox.height + 1:
            found.append(f"{text!r} runs off the figure")
    for (a, box_a), (b, box_b) in combinations(boxes, 2):
        if min(box_a.x1, box_b.x1) - max(box_a.x0, box_b.x0) > 1 and min(box_a.y1, box_b.y1) - max(box_a.y0, box_b.y0) > 1:
            found.append(f"{a!r} overlaps {b!r}")
    return found


def save(fig: Figure, path: Path) -> None:
    """Write the figure, or raise `ValueError` listing everything that would make it hard to read."""
    found = problems(fig)
    if found:
        raise ValueError(f"{path.name} is not readable:\n  " + "\n  ".join(found))
    fig.savefig(path)
    plt.close(fig)
