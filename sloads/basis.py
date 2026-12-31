"""The Part 25 rows sloads builds, and the basis statement every deliverable carries.

Design note 80 (#441). The certification basis is one project field,
``Project.certification_basis``, read through ``Project.is_part25`` only
(D-80.5). Selecting Part 25 does not make a case set a Part 25 set: it adds the
rows below and nothing else, and every other load is still the Part 23 method.
So the registry is what the deliverables print (D-80.7) and what the registry
guard checks (G-80.4): every result citing a Part 25 paragraph is a row here,
and appears only on the Part 25 basis.

Each later Part 25 item adds its row in the commit that adds its case.

Pure: no I/O, no Streamlit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Tuple

from .applicability import Exceedance, far23_applicability
from .models import Project


@dataclass(frozen=True)
class Part25Row:
    """One Part 25 rule sloads builds: its 14 CFR paragraph and owning module."""
    far_reference: str
    module: str
    what: str


#: The Part 25 rows, in paragraph order (D-80.6). The engine rows are the cases
#: ``include_far25`` selected until #441; 25.335(b) is the Mach-margin dive
#: speed, moved from category C to the basis (D-80.8).
PART25_ROWS: Tuple[Part25Row, ...] = (
    Part25Row("25.335(b)", "structural_speeds",
              "the Mach-margin dive speed, when speeds.vd_basis is mach_margin"),
    Part25Row("25.361(a)(3)(i)", "engine",
              "sudden engine stoppage torque with 1 g (turbopropeller)"),
    Part25Row("25.361(a)(3)(ii)", "engine",
              "maximum engine acceleration torque with 1 g (turbopropeller)"),
    Part25Row("25.367", "one_engine_out",
              "the engine-failure conditions, which state this paragraph and are "
              "calculated by the 14 CFR 23.367 method (design note 90 Q4)"),
    Part25Row("25.371", "engine",
              "gyroscopic loads on the A2 load factor (turbopropeller)"),
)

#: The paragraphs of :data:`PART25_ROWS`, for the registry guard.
PART25_REFERENCES: Tuple[str, ...] = tuple(r.far_reference for r in PART25_ROWS)


#: A Part 25 paragraph anywhere in a reference: "25.371", "FAR 25.371",
#: "23.361 / 25.361(a)". Not preceded by a digit or a point, so "125.3" and
#: "23.25.1" are not read as one.
_PART25_PARAGRAPH = re.compile(r"(?<![\d.])25\.\d")


def is_part25_row(far_reference: str) -> bool:
    """True when ``far_reference`` is a row of :data:`PART25_ROWS` or one of
    its sub-paragraphs (``25.367(a)(2)`` under ``25.367``)."""
    return any(far_reference == row or far_reference.startswith(row + "(")
               for row in PART25_REFERENCES)


def is_part25_reference(far_reference: str) -> bool:
    """True when ``far_reference`` cites a 14 CFR Part 25 paragraph anywhere."""
    return bool(_PART25_PARAGRAPH.search(far_reference))


def basis_lines(project: Project) -> List[str]:
    """The certification-basis statement, one paragraph (D-80.7, D-80.10).

    On Part 25 it names every row of :data:`PART25_ROWS` and says the rest is
    the Part 23 method. On Part 23 it says so, and when the airplane is over a
    Part 23 applicability limit it names the limit and says the loads are the
    Part 23 method extrapolated (D-80.10); no project is refused.

    The exceedances are worded by the caller's renderer (units differ by
    channel), so they are returned separately by :func:`over_limit`.
    """
    if project.is_part25:
        rows = "; ".join(f"{r.far_reference} {r.what}" for r in PART25_ROWS)
        return [
            "CERTIFICATION BASIS: 14 CFR Part 25 (certification_basis part25). "
            f"The Part 25 rules sloads builds are applied: {rows}. Every other "
            "load is the 14 CFR Part 23 method, so this is not a complete Part 25 "
            "load set (design note 80 D-80.7)."
        ]
    return [
        "CERTIFICATION BASIS: 14 CFR Part 23 (certification_basis part23, the "
        "default). No Part 25 rule is applied."
    ]


def over_limit(project: Project) -> List[Exceedance]:
    """The Part 23 applicability limits a Part 23-basis project exceeds (D-80.10).

    Empty on the Part 25 basis: the Part 23 limits are not that basis's limits
    (G-80.7).
    """
    if project.is_part25:
        return []
    return far23_applicability(project)


#: The sentence that follows the exceedances on an over-limit Part 23 project.
OVER_LIMIT_SENTENCE = (
    "These loads are the Part 23 method extrapolated beyond its applicability."
)

#: The advice after it, for a project that has not set the Part 25 basis. Not
#: printed where the project as entered already has (design note 87 D-87.6).
OVER_LIMIT_ADVICE = (
    "If the airplane is certified under Part 25, set certification_basis to "
    "part25 and speeds.category to C."
)


def oracle_report_basis() -> str:
    """The oracle report's basis, for its generated control table (note 80 Q9).

    The oracle report replicates the FAR 23 suite and is built on the oracle
    reduction, which the basis is not part of: its loads are the Part 23 method
    on any project. One fixed statement, because a field the oracle GUI cannot
    set may not move that document (G-OR-6): it says where Part 25 rows go
    without reading whether this project has them.
    """
    refs = ", ".join(r.far_reference for r in PART25_ROWS)
    return ("14 CFR Part 23 method: this report replicates the FAR 23 suite on "
            "either certification basis. On a Part 25 project its Part 25 rows "
            f"({refs}) are delivered in the exported deck and in the load files of "
            "this package, not on these pages")
