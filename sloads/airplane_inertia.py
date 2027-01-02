"""The airplane's pitch and yaw inertia in a loads analysis, per payload case.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), R-5, R-6 and
D-86.9. Conventions: ``docs/10_standard/CONVENTIONS.md`` §1.

``WeightInput.inertia_basis`` selects where SELECT (23.423(b), 23.443(c)) and the
engine-out march (23.367) take the inertia from:

* ``distributed`` (the default): the placed masses (:mod:`sloads.mass_points`) of the
  loading the condition is assessed at -- the tensor the balanced case of that loading
  is closed with. An entered ``izz_slugft2`` is not read (owner's ruling, 2026-12-27)
  and validation names it. A case whose loading cannot be derived has no placed
  masses, so it takes the rod estimate and says so (Q4);
* ``rod_estimate``: the original programs' own inertias -- SELECT.BAS's slender rods,
  or an entered ``izz_slugft2``; ONENGOUT's from the weight data base's items.

The distributed basis departs from the manual, which estimates both inertias from
weight and length: ``docs/20_theory/02_approved_corrections.md`` §inertia-distributed.
"""

from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Tuple

from .cg_cases import flight_cases
from .constants import LBIN2_PER_SLUGFT2
from .mass_distribution import CaseLoading, derive_case_loadings
from .mass_points import mass_properties, place_rows
from .models import INERTIA_BASIS_CHOICES, MissingInputError, Project
from .resolution import resolved

DISTRIBUTED = "distributed"
ROD_ESTIMATE = "rod_estimate"

#: The entered yaw inertias, which act on the rod basis only.
ENTERED_IZZ_PATHS = ("geometry.empennage.vtail.izz_slugft2", "one_engine_out.izz_slugft2")

#: What a result says of an inertia that came from the rods.
ROD_STATEMENT = "the original program's rod estimate"


class LoadingInertia(NamedTuple):
    """One FLIGHT case's inertia about its own CG (slug-ft^2), from the placed masses.

    ``iyy`` and ``izz`` are ``None``, with the reason in ``why_none``, when the case's
    loading cannot be derived."""

    case: str
    iyy: Optional[float]
    izz: Optional[float]
    why_none: str = ""

    @property
    def statement(self) -> str:
        """Where the number came from, for the result that uses it."""
        if self.why_none:
            return f"{ROD_STATEMENT}, because loading '{self.case}' cannot be derived"
        return f"the distributed mass model at loading '{self.case}'"


def inertia_basis(project: Project) -> str:
    """The project's ``weight.inertia_basis``; an unknown value is refused by name."""
    value = project.weight.inertia_basis if project.weight is not None else DISTRIBUTED
    if value not in INERTIA_BASIS_CHOICES:
        raise ValueError(
            f"weight.inertia_basis {value!r} is not one of "
            + ", ".join(f"{k} = {v}" for k, v in INERTIA_BASIS_CHOICES.items()))
    return value


def is_distributed(project: Project) -> bool:
    return inertia_basis(project) == DISTRIBUTED


def loading_inertia(loading: CaseLoading, project: Project) -> LoadingInertia:
    """The inertia of one loading's placed masses about their own CG."""
    if not loading.derivable:
        return LoadingInertia(loading.name, None, None,
                              loading.note or "no loading derives from the weight data base")
    tensor = mass_properties(place_rows(loading.items, project)).tensor
    return LoadingInertia(loading.name, tensor.iyy / LBIN2_PER_SLUGFT2,
                          tensor.izz / LBIN2_PER_SLUGFT2)


def flight_inertias(project: Project) -> Optional[Dict[str, LoadingInertia]]:
    """``{FLIGHT case: its inertia}``, or ``None`` on the rod basis.

    The distributed basis with no weight items is an error (D-86.10): there is no mass
    to take an inertia from, and falling back to the rods would not be what was asked.

    Derived by hand: a data-flow owner of sloads' own (design note 86), which
    selects the loading inertia each FLIGHT case is assessed at; no printed source.
    """
    if not is_distributed(project):
        return None
    if project.weight is None or not project.weight.items:
        raise MissingInputError(
            "weight.items is empty, and weight.inertia_basis 'distributed' takes the "
            "airplane's inertia from it: enter the weight items, or set "
            "weight.inertia_basis to 'rod_estimate'")
    try:
        return resolved(project, "flight_inertias", lambda: {
            ld.name: loading_inertia(ld, project)
            for ld in derive_case_loadings(project, flight_cases(project))})
    except MissingInputError as exc:
        raise MissingInputError(
            f"{exc} (weight.inertia_basis 'distributed' takes the airplane's inertia from "
            "the placed masses; 'rod_estimate' does not need them)") from exc


def rod_fallbacks(project: Project) -> List[LoadingInertia]:
    """The FLIGHT cases on the distributed basis that take the rod estimate (Q4)."""
    return [i for i in (flight_inertias(project) or {}).values() if i.why_none]


def ignored_entries(project: Project) -> List[Tuple[str, float]]:
    """``(path, value)`` of each entered yaw inertia the distributed basis does not read."""
    if not is_distributed(project):
        return []
    vt, oeo = project.vtail_loads, project.one_engine_out
    # default: a slice the project lacks enters no yaw inertia to report
    values = (vt.izz_slugft2 if vt is not None else 0.0,
              oeo.izz_slugft2 if oeo is not None else 0.0)
    return [(path, v) for path, v in zip(ENTERED_IZZ_PATHS, values) if v]


def basis_statement(project: Project) -> str:
    """The project's inertia basis in one paragraph, for the stamp every file carries."""
    if not is_distributed(project):
        return ("rod_estimate. The checked-manoeuvre (23.423(b)), side-gust (23.443(c)) and "
                "engine-out (23.367) tail loads use the original program's inertias: "
                "SELECT's slender-rod estimates and the weight data base's items, or an "
                "entered yaw inertia.")
    try:
        rods = [r.case for r in rod_fallbacks(project)]
    # refusal: the analyses that need the inertia refuse by name
    except (MissingInputError, ValueError):
        rods = []
    return ("distributed. The checked-manoeuvre (23.423(b)), side-gust (23.443(c)) and "
            "engine-out (23.367) tail loads use the pitch and yaw inertia of the payload "
            "case each is assessed at, from the masses the balanced cases carry."
            + (f" The loading of {', '.join(rods)} cannot be derived from the weight items, "
               "so conditions at it use the original program's rod estimate." if rods else ""))


__all__ = [
    "DISTRIBUTED",
    "ENTERED_IZZ_PATHS",
    "ROD_ESTIMATE",
    "ROD_STATEMENT",
    "LoadingInertia",
    "basis_statement",
    "flight_inertias",
    "ignored_entries",
    "inertia_basis",
    "is_distributed",
    "loading_inertia",
    "rod_fallbacks",
]
