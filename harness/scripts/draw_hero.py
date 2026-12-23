"""Draw the landing page's hero picture: ten dominoes, nine falling together and one standing.

    python harness/scripts/draw_hero.py

An illustration, not data. The page loads only the saved file, so run this again after changing a
size below. The callouts are page text, placed by hero_art() in landing_charts.py.
"""

from __future__ import annotations

from math import cos, degrees, pi, sin, tan

import _common  # noqa: F401

from conifer_harness.landing_sample import FOLDER
from conifer_harness.theme import CORAL, LIME, ON_FIELD_SOFT

WIDTH, HEIGHT = 560, 440
FLOOR = 388
TALL, THICK, CORNER = 300, 25, 5
FIRST, APART = 29, 44  # the first domino's lower right corner, and the distance between dominoes
FALLING = 9
LAST_LEAN = 0.3  # radians from upright: how far the ninth has tipped towards the one that stands
STANDS = 526  # left edge of the one that stands


def leans() -> list[float]:
    """How far each of the nine leans, worked out from the last back, so each rests on the next."""
    out = [LAST_LEAN]
    for _ in range(FALLING - 1):
        ahead = out[0]
        # the lower left corner of the domino ahead, measured from this one's lower right corner
        x, y = APART - THICK * cos(ahead), THICK * sin(ahead)
        low, high = 0.0, pi / 2
        for _ in range(40):
            lean = (low + high) / 2
            touches = TALL * sin(lean) >= x + (TALL * cos(lean) - y) * tan(ahead)
            low, high = (low, lean) if touches else (lean, high)
        out.insert(0, low - 0.01)  # a hair's gap, so the edges stay crisp
    return out


def domino(x: float, colour: str, lean: float = 0) -> str:
    """A domino whose lower right corner is on the floor at x."""
    turn = f' transform="rotate({degrees(lean):.2f} {x} {FLOOR})"' if lean else ""
    return (
        f'<rect x="{x - THICK}" y="{FLOOR - TALL}" width="{THICK}" height="{TALL}" rx="{CORNER}" '
        f'fill="{colour}"{turn}/>'
    )


def draw() -> str:
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">',
            f'<path d="M0 {FLOOR + 1}H{WIDTH}" stroke="{ON_FIELD_SOFT}" '
            'stroke-opacity="0.35" stroke-width="2"/>',
            *(domino(FIRST + i * APART, CORAL, lean) for i, lean in enumerate(leans())),
            domino(STANDS + THICK, LIME),
            "</svg>\n",
        ]
    )


if __name__ == "__main__":
    out = FOLDER / "falling-together.svg"
    out.write_text(draw())
    print(f"Saved {out}")
