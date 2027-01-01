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
