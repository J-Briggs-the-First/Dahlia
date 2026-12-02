#!/usr/bin/env python3
"""Draw the monochrome ("symbolic") dahlia used in the GNOME top bar.

Symbolic icons are recoloured by the desktop (every fill becomes the panel's
text colour), so there is one colour only: the rings of petals interlock
with small gaps between them and are told apart by opacity.

  python3 tools/make_symbolic_icon.py OUT.svg
"""

import math
import sys


def petal(angle_deg, r0, r1, w):
    """A pointed petal from radius r0 to r1 (half-width w), around (8, 8)."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(x, y):          # local: y points outwards from the centre
        return f"{8 + x * ca - y * sa:.3f},{8 + x * sa + y * ca:.3f}"

    span = r1 - r0
    return (f"M{pt(0, r0)} "
            f"C{pt(w, r0 + span * 0.30)} {pt(w * 0.85, r0 + span * 0.78)} {pt(0, r1)} "
            f"C{pt(-w * 0.85, r0 + span * 0.78)} {pt(-w, r0 + span * 0.30)} {pt(0, r0)}Z")


def ring(count, offset, r0, r1, w):
    return " ".join(petal(offset + i * 360 / count, r0, r1, w) for i in range(count))


def svg():
    # Three rings of eight petals that interlock without touching: each ring
    # sits half a petal round from the one inside it. The rings get stronger
    # towards the centre, like a dahlia's tightly-curled middle.
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <g fill="#2e3436">
    <path opacity="0.55" d="{ring(8, 0, 4.35, 7.95, 1.85)}"/>
    <path opacity="0.8" d="{ring(8, 22.5, 2.55, 6.35, 1.55)}"/>
    <path d="{ring(8, 0, 1.6, 4.6, 1.12)}"/>
    <circle cx="8" cy="8" r="1.3"/>
  </g>
</svg>
"""


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "dahlia-symbolic.svg"
    with open(out, "w") as fh:
        fh.write(svg())
    print(out)
