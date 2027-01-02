"""What a project leaves out, stated once (#538, P1 rule 9).

An empty wing table and an optional section a project lacks are both legal,
and both change what is delivered: a wing with no twist table is analysed
untwisted, a project with no horizontal tail section delivers no horizontal
tail case. Neither said so. The owner ruled (2027-01-01) that the meaning
stays and the delivery states it: nothing is refused.

:func:`input_statements` is the one owner. The consistency warnings, the LRA
deck header and the case index each print its sentences and write none of
their own. Each sentence starts with the path of the input it is about.

A field a project *file* lacks is :func:`sloads.io.absent_inputs`' (#515); a
zero that is never a value is :func:`sloads.field_registry.zero_refusals`'
(design note 93); a case family whose module refuses is the record of
conditions not assembled (#523).
"""

from __future__ import annotations

import dataclasses
from typing import List, Optional, Tuple

from .models import Project

WING = "wing"

#: The consistency-warning code of every statement here.
CODE = "input_not_entered"

#: A wing table that holds no point, and what the wing is then analysed with
#: (``AeroSurfaceInput``: "Leave ``twist`` empty for an untwisted wing").
_WING_TABLES: Tuple[Tuple[str, str], ...] = (
    ("twist", "no twist (a basic lift distribution of zero)"),
    ("profile_drag", "no section profile drag"),
    ("section_cm", "no section pitching moment"),
)

#: An optional section, the page that enters it, and what its absence means for
#: the delivery. The sentence is true of any project that lacks the section.
_SECTIONS: Tuple[Tuple[str, str, str], ...] = (
    ("geometry.parametric", "configuration_layout",
     "the wing is analysed at zero dihedral with its root on the zero waterline"),
    ("geometry.empennage.htail", "configuration_layout",
     "no horizontal tail load or case is delivered"),
    ("geometry.empennage.vtail", "configuration_layout",
     "no vertical tail load or case is delivered"),
    ("weight.envelope", "weight_mass",
     "the weight envelope is not run and its file is not delivered"),
    ("weight.estimation", "weight_mass",
     "the weight estimate is not run and its file is not delivered"),
    ("aileron_loads", "aileron_loads",
     "the aileron loads are not run and their file is not delivered"),
    ("flap_loads", "flap_loads",
     "the flap loads are not run and their file is not delivered"),
    ("tab_loads", "tab_loads",
     "the tab loads are not run and their file is not delivered"),
)

#: Every path a statement can be about, for the guard that deletes each section.
STATED_SECTIONS: Tuple[str, ...] = tuple(path for path, _, _ in _SECTIONS)
STATED_WING_TABLES: Tuple[str, ...] = tuple(name for name, _ in _WING_TABLES)


@dataclasses.dataclass(frozen=True)
class InputStatement:
    """One thing a project leaves out: the input, the page that enters it, and
    the sentence every surface prints."""

    path: str
    page: str
    sentence: str


def _at(project: Project, path: str) -> Optional[object]:
    node: Optional[object] = project
    for name in path.split("."):
        if node is None:
            return None
        node = getattr(node, name, None)
    return node


def input_statements(project: Project) -> List[InputStatement]:
    """The statements for ``project``, sections first, in a fixed order."""
    out: List[InputStatement] = []
    for path, page, meaning in _SECTIONS:
        if _at(project, path) is None:
            out.append(InputStatement(path, page, f"{path} is not entered: {meaning}."))
    aero = project.aero
    wing = aero.by_name(WING) if aero is not None else None
    if wing is not None:
        for name, meaning in _WING_TABLES:
            if not getattr(wing, name):
                path = f"aero.surfaces['{WING}'].{name}"
                out.append(InputStatement(
                    path, "wing_loads",
                    f"{path} holds no point: the wing is analysed with {meaning}."))
    return out


def statement_lines(project: Project) -> List[str]:
    """The sentences alone, for a deck header or a file's notes."""
    return [statement.sentence for statement in input_statements(project)]


def wing_case_filter_statement(project: Project) -> Optional[str]:
    """The wing conditions ``wing_mass.cases`` leaves out of the wing files
    (#529 item 17), or ``None`` where it leaves none out.

    An entered ``wing_mass.cases`` is a filter on SELECT's wing conditions
    (design note 63 D-63.7): the wing distributions -- the wing applied-load
    file, the wing load-case files and Appendix B -- run the entered names
    only, while the case index and the deck carry every condition the
    selection picked. On ``ga6_normal`` the filter runs W-01, W-05 and W-06 of
    thirteen, and a condition it leaves out can govern: W-03 PMAA's root
    bending, 505,187 lb-in, is 11.0 % above W-01's 455,140 (measured
    2027-01-01 by entering every slot and reading ``net_loads``). Nothing is refused (the #538 ruling: the
    meaning stays and the delivery states it); the sentence names what is
    left out, by case id, so a reader looking for it in these files is told.
    """
    from .modules.wing_inertia import resolve_wing_cases, wing_case_sources

    wm = project.wing_mass
    if wm is None or not wm.cases:
        return None
    sources = wing_case_sources(project)
    run = {c.name for c in resolve_wing_cases(project, wm, sources)}
    left_out = [c for c in sources.wing_conditions
                if c.case is not None and c.label not in run]
    if not left_out:
        return None
    entered = ", ".join(e.name for e in wm.cases)
    named = ", ".join(
        f"{c.case_ref.case_id} {c.label}" if c.case_ref else c.label
        for c in left_out)
    kept = len(sources.wing_conditions) - len(left_out)
    return (
        f"wing_mass.cases enters {entered}: the wing distributions (the wing "
        "applied-load file, the wing load-case files and Appendix B) hold "
        f"{kept} of the {len(sources.wing_conditions)} wing conditions the "
        f"selection picked. Not held: {named}. The case index lists them. A "
        "condition left out here can be the governing one for the wing; add "
        "its name to wing_mass.cases to deliver its distribution.")
