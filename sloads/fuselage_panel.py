"""The fuselage structure's mass shape: a weight row spread along the body outline.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), D-86.7.
Conventions: ``docs/10_standard/CONVENTIONS.md``.

Weight per inch is taken as proportional to the outline's perimeter times
``e^(lambda x)``, with ``lambda`` solved so the strips' CG is the row's own. The
perimeter says there is more shell where the body is bigger; the exponential says
where the row's CG shows the structure to be denser, and cannot go negative (a
linear tilt does, on ga6 and the Baron). This is a **modelling assumption, not a
cited method** (note 86 Q1).

It sits below :mod:`sloads.mass_distribution` and :mod:`sloads.mass_points`
because both read it: the Ch 15 beam's stations and the airplane model's masses
are the same strips.
"""

from __future__ import annotations

import math
from typing import List, Tuple

from .convergence import solver_failure
from .models import MassItem, MissingInputError, Project

#: Strips along the whole outline. A mesh, not a load: the row's weight and CG are
#: exact at any count, and at 24 no strip of a shipped example is over 11 % of its row.
FUSELAGE_STRIPS = 24

#: Halvings of the bracket on ``lambda``: to the last digit of a double.
_TRIPS = 200


def _outline_strips(project: Project, name: str) -> List[Tuple[float, float]]:
    """``(x, area)`` per strip, nose to tail: the station of its middle, and the
    skin area there to a constant factor.

    ``width + height`` stands for the perimeter: exactly proportional to it for a
    circle or a rectangle, and only the proportion is read."""
    fuselage = project.geometry.fuselage if project.geometry is not None else None
    sections = sorted(fuselage.sections, key=lambda s: s.x) if fuselage is not None else []
    if len(sections) < 2 or sections[-1].x <= sections[0].x:
        raise MissingInputError(
            f"'{name}' is a fuselage weight row with carriage PANEL, to be spread along "
            "the body, but 'geometry.fuselage.sections' has no outline to spread it "
            "over. Enter the outline, or clear the row's carriage to carry it as a point")
    nose = sections[0].x
    dx = (sections[-1].x - nose) / FUSELAGE_STRIPS
    out: List[Tuple[float, float]] = []
    j = 0
    for i in range(FUSELAGE_STRIPS):
        x = nose + (i + 0.5) * dx
        while sections[j + 1].x < x:
            j += 1
        a, b = sections[j], sections[j + 1]
        f = (x - a.x) / (b.x - a.x)
        size = (1.0 - f) * (a.width + a.height) + f * (b.width + b.height)
        if size > 0.0:
            out.append((x, size * dx))
    if len(out) < 2:
        raise MissingInputError(
            f"'{name}' is a fuselage weight row with carriage PANEL, but the body outline "
            "in 'geometry.fuselage.sections' has no width or height to spread it over")
    return out


def _tilted(strips: List[Tuple[float, float]], x_ref: float, rate: float) -> List[float]:
    """Each strip's share of the weight at tilt ``rate`` (per inch); they sum to 1."""
    exponents = [rate * (x - x_ref) for x, _ in strips]
    top = max(exponents)
    raw = [a * math.exp(e - top) for (_, a), e in zip(strips, exponents)]
    total = math.fsum(raw)
    return [r / total for r in raw]


def fuselage_strips(it: MassItem, project: Project) -> List[Tuple[float, float]]:
    """``it`` as ``(x, weight)`` along the body, its weight and CG kept.

    Raises, naming the row: :class:`MissingInputError` when there is no outline, a
    plain ``ValueError`` when the row's CG is off it and no positive spread can have it.
    """
    strips = _outline_strips(project, it.name)
    first, last = strips[0][0], strips[-1][0]
    if not first < it.x < last:
        raise ValueError(
            f"'{it.name}' is a fuselage weight row with carriage PANEL, and its CG 'x' is off "
            "the body outline in 'geometry.fuselage.sections' or at its very end, so no "
            "spread along the body can have that CG. Correct the station or the outline, or "
            "clear the row's carriage to carry it as a point")

    def cg(rate: float) -> float:
        return math.fsum(f * x for f, (x, _) in zip(_tilted(strips, it.x, rate), strips))

    # The CG rises with the rate from ``first`` to ``last``, so a bracket exists.
    bound = 1.0 / (last - first)
    while not cg(-bound) < it.x < cg(bound):
        bound *= 2.0
    lo, hi = -bound, bound
    for _ in range(_TRIPS):
        mid = 0.5 * (lo + hi)
        if mid in (lo, hi):
            break
        if cg(mid) < it.x:
            lo = mid
        else:
            hi = mid
    else:  # the bisection never closed on the row's CG
        raise solver_failure(
            "the fuselage structure's fore-and-aft tilt", trips=_TRIPS,
            detail=f"'{it.name}' at X {it.x:.6g}, tilt {lo:.6g} to {hi:.6g} per inch")
    return [(x, it.weight_lb * f)
            for f, (x, _) in zip(_tilted(strips, it.x, 0.5 * (lo + hi)), strips)]


__all__ = ["FUSELAGE_STRIPS", "fuselage_strips"]
