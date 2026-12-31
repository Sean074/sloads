"""The **governing safety-factor table** — the one authority for every case's factor.

Decision **G-11** (`docs/25_notes/23_step10_ground_cases_plan.md`), the re-shaped
form of backlog item **M4-8**. Before this module the factor was decided ad hoc:
``ConditionResult.safety_factor`` defaulted to ``constants.ULTIMATE_FACTOR`` and
exactly one producer (:mod:`sloads.modules.one_engine_out`) overrode it, with two
silent ``getattr(item, "safety_factor", ULTIMATE_FACTOR)`` fallbacks in
``report/content.py`` reading 1.5 for a factorless case and leaving no trace.

**What the table is.** One row per **load type**: the rows of
:mod:`sloads.load_types`, every analysis case type sloads calculates (design
note 90, #497). Each row states its factor, its regulatory **basis** and its
:class:`RowStatus`, derived or overridden. A case names its load type where it
is minted (``CaseRef.load_type``, or ``load_type`` on a condition that has no
case id), and :func:`load_type_of` reads it: every per-case factor, including
the case index's ``SF`` column and the ``SF=`` marker on a bulk-data deck, is a
view of one of these rows. **Nothing here reads a regulation reference to
decide a factor**, and a load case that names no load type is refused by name
(P1 rule 9); there is no default.

**The regulation groups** (:data:`FAMILIES`) are 14 CFR Subpart C's own section
groupings. They are a column of the table, for reading and for the row bases,
and decide nothing (note 90 Q6).

**Why an override cannot move an oracle — or, since note 49, any number at
all.** The factor was applied at the render/export boundary and nowhere else, so
no row of this table could shift an Appendix-A figure; what it could move was the
deliverable. Under **OR-116** the factor is applied *nowhere* — every load sloads
delivers is LIMIT, on every surface including the exported deck — so what a row
now decides is the number **stated** beside a load, not the load. It is still
never silent: a stated factor a recipient applies is a factor applied, one step
downstream. See :class:`GoverningTable` and the four mitigations recorded with
G-11.

Sources: ``reference/14CFR_factor_of_safety.md`` (§ 25.303 / historically § 23.303
— "a factor of safety of 1.5 must be applied to the prescribed limit load");
``reference/ug.txt`` for the Subpart C section text quoted in the row bases.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import load_types
from .constants import ULTIMATE_FACTOR
from .load_types import UnknownLoadType
from .units import is_load_unit

__all__ = [
    "DERIVED_FACTOR",
    "FAMILIES",
    "NOT_COMPUTED",
    "REFERENCE_GROUP",
    "Family",
    "GoverningTable",
    "LoadClass",
    "Resolution",
    "Row",
    "RowStatus",
    "UnknownLoadType",
    "clear_override",
    "family",
    "is_edited",
    "is_ultimate",
    "load_type_of",
    "prescribes_factor",
    "set_override",
    "shared_ultimate",
    "stamp",
    "stamp_result",
    "stamps_factors",
    "table_for",
    "ultimate_basis",
    "uniform_factor",
]


# --------------------------------------------------------------------------- #
# Layer 1: the regulation-fixed classification
# --------------------------------------------------------------------------- #
class LoadClass:
    """How the governing regulation *classifies* the prescribed load.

    This — not the speed, not the module — decides the factor: a LIMIT load
    reaches ultimate when 1.5 is applied to it; a load the regulation already
    prescribes as ULTIMATE is ultimate as computed (14 CFR 23.303 / 25.303).
    sloads does neither multiplication — it states which of the two a case is,
    and the sizing analysis applies what the first one needs (note 49 OR-116).
    """

    LIMIT = "LIMIT"
    ULTIMATE = "ULTIMATE"


#: Layer 1 of M4-8: class -> factor. Subsumes :data:`constants.ULTIMATE_FACTOR`,
#: which stays as the carrier's dataclass default so a result built outside the
#: table still *states* the conservative factor rather than none at all.
DERIVED_FACTOR = {
    LoadClass.LIMIT: ULTIMATE_FACTOR,
    LoadClass.ULTIMATE: 1.0,
}


class RowStatus:
    """Provenance of a row's factor — stated in the table, the report and the stamp.

    ``DERIVED`` is the regulation's own value. ``OVERRIDE`` is a user-supplied
    value replacing it: every row is editable, on the precedent of
    ``APPROVED_CORRECTIONS``, because a deviation that is not declared is
    invisible to the analyst.
    """

    DERIVED = "derived"
    OVERRIDE = "override"


@dataclass(frozen=True)
class Family:
    """One regulation group: a column of the table, and the source of the
    basis text its load types share. It decides no factor (note 90 Q6)."""

    key: str
    label: str
    far_reference: str
    load_class: str
    basis: str

    @property
    def derived_factor(self) -> float:
        return DERIVED_FACTOR[self.load_class]


#: Said first in the basis of a family no module produces a case for, so the
#: table states a factor for a future case without implying a present one (#496).
NOT_COMPUTED = ("Not computed: this program produces no case of this family. "
                "The row classifies one if a later version does. ")

_LIMIT_BASIS = ("14 CFR 23.303 / 25.303 — a factor of safety of 1.5 must be "
                "applied to the prescribed limit load, by the sizing analysis "
                "and not by sloads (note 49 OR-116)")

def factor_paragraph(part25: bool) -> str:
    """The paragraph that prescribes the factor of safety on a limit load.

    14 CFR 25.303 on the Part 25 basis and 23.303 otherwise: a sentence that
    states the factor beside a case cites the paragraph of the project's
    basis, as the case's own paragraph does (#511).
    """
    return "14 CFR 25.303" if part25 else "14 CFR 23.303"


#: The one noun for the 23.367(a)(2) family (#233; #178 found this table's old
#: "sudden-stoppage torque" — a 23.361(b)(1) LIMIT case, not this family). The
#: section is "Unsymmetrical loads due to engine failure"; (a)(2) makes ultimate
#: the loads from disconnection of the engine compressor from the turbine or
#: loss of the turbine blades — the OEI fin cases, no torque among them.
#: Every prose description of the family (this row's basis, the report
#: Introduction, the methods statement) consumes this noun, so a torque noun
#: cannot again invite reading the 23.361 mount torque — LIMIT ×1.5 — as
#: already ultimate.
ENGINE_FAILURE_NOUN = "engine-failure unsymmetrical loads"

#: The regulation groups, in regulation order. ``LoadType.group`` names one.
FAMILIES: Tuple[Family, ...] = (
    Family("general", "General structural loads", "23.301–23.307",
           LoadClass.LIMIT,
           "Strength requirements are specified in terms of limit and ultimate "
           "loads (23.301(a)); " + _LIMIT_BASIS),
    Family("flight", "Flight loads — manoeuvre, gust, engine torque and gyroscopic",
           "23.321–23.371", LoadClass.LIMIT,
           "Flight load factors represent the ratio of an aerodynamic force to "
           "the weight and are prescribed as limit values (23.321(a)); "
           + _LIMIT_BASIS),
    Family("engine_ultimate",
           "Unsymmetrical loads due to engine failure — prescribed ultimate",
           "23.367(a)(2)", LoadClass.ULTIMATE,
           "23.367(a)(2) prescribes the " + ENGINE_FAILURE_NOUN + " — those "
           "resulting from the disconnection of the engine compressor from "
           "the turbine or from loss of the turbine blades — as ULTIMATE: "
           "they are already ultimate as computed, so apply nothing "
           "(SF = 1.0)."),
    Family("control_system", "Control surface and system loads", "23.391–23.459",
           LoadClass.LIMIT,
           "The control surface loads of 23.391–23.459, including the "
           "horizontal- and vertical-surface manoeuvre and gust conditions, are "
           "limit loads; " + _LIMIT_BASIS),
    Family("ground", "Ground and landing loads", "23.471–23.511", LoadClass.LIMIT,
           "\"The limit ground loads specified in this subpart …\" (23.471); every "
           "embedded multiplier — 1.33 and 0.83 (23.485), 0.8 (23.493), 2.25 "
           "(23.499) — is prescribed as a limit quantity, so " + _LIMIT_BASIS),
    Family("water", "Water loads", "23.521–23.537", LoadClass.LIMIT,
           NOT_COMPUTED + "Seaplane/float water loads are limit loads "
           "(23.521); " + _LIMIT_BASIS),
    Family("emergency", "Emergency landing conditions — prescribed ultimate",
           "23.561–23.562", LoadClass.ULTIMATE,
           NOT_COMPUTED + "23.561(b) prescribes ULTIMATE inertia load factors "
           "for the emergency landing conditions: such a load is ultimate as "
           "prescribed, so nothing is applied to it (SF = 1.0)."),
    Family("reference_data",
           "Weight, CG and configuration reference conditions", "23.21–23.29",
           LoadClass.LIMIT,
           "Not a load case: these conditions carry weights, centres of gravity "
           "and configuration data, and the factor is never applied to them. The "
           "group names a condition that is not a load case; no load type "
           "belongs to it and it states no factor."),
)

_BY_KEY: Dict[str, Family] = {f.key: f for f in FAMILIES}

#: The group a condition that is not a load case is filed under.
REFERENCE_GROUP = "reference_data"


def family(key: str) -> Family:
    """The :class:`Family` for ``key``, or ``KeyError`` naming the valid keys."""
    try:
        return _BY_KEY[key]
    except KeyError:
        raise KeyError(f"Unknown regulation group {key!r}; the governing table "
                       f"has: {', '.join(_BY_KEY)}") from None


# --------------------------------------------------------------------------- #
# A case -> its load type
# --------------------------------------------------------------------------- #
def load_type_of(item: Any) -> str:
    """The load type key of one load-carrying result (design note 90 D-90.3).

    Read from the result's own ``load_type`` or, failing that, from its
    :class:`~sloads.models.results.CaseRef`: the distributed component results
    carry theirs only on the case ref, and a condition with no case id (a V-n
    matrix point, a balancing-table row) carries its own. A result that names
    none, or one the register does not hold, is refused by name. Nothing is
    read from a regulation reference and nothing defaults.
    """
    ref = getattr(item, "case_ref", None)
    key = getattr(item, "load_type", "") or getattr(ref, "load_type", "")
    if not key:
        name = (getattr(ref, "case_id", "") or getattr(item, "title", "")
                or getattr(item, "case", "") or getattr(item, "label", ""))
        raise UnknownLoadType(
            f"{type(item).__name__} {name!r} states a load and names no load "
            "type. A result saved by an earlier version carries none: run its "
            "module again. Otherwise set load_type where the case is minted "
            "(sloads/load_types.py, design note 90 D-90.3)")
    return load_types.get(key).key


# --------------------------------------------------------------------------- #
# Does this condition prescribe a factor at all? (note 48 OR-83)
# --------------------------------------------------------------------------- #
def is_ultimate(item: Any) -> bool:
    """Whether the regulation prescribes ``item``'s load as ULTIMATE (#516).

    Read from the load type's **class** (``load_types.LoadType.load_class``,
    design note 90 D-90.1), never from the factor's value. Any positive factor
    may be entered against a load type (D-90.4): a LIMIT type edited to 1.0 is
    still a limit load, and an ULTIMATE type edited away from 1.0 is still one
    the regulation prescribes as ultimate (23.367(a)(2), 23.561(b)). The ``-ULT``
    marker and the deck's basis sentence follow the class; the factor is stated
    beside them as entered (CLAUDE.md SL-1).

    A condition that states no load has no factor and no class: ``False``,
    whether the table has stamped it (``None``) or not yet
    (:func:`prescribes_factor`). One that states a load names its load type, and
    one that does not is refused by :func:`load_type_of`.
    """
    # Read directly, never through a ``getattr`` default (M4-16, #180): every
    # element type mints the field, and a default would make a renamed field
    # look like a table of limit loads.
    if item.safety_factor is None or not prescribes_factor(item):
        return False
    return load_types.get(load_type_of(item)).load_class == LoadClass.ULTIMATE


def is_edited(project: Any, item: Any) -> bool:
    """Whether ``item``'s load type holds an entered factor in ``project``'s
    governing table (#528): a sentence about the case then says "entered" and
    does not attribute the number to the regulation. A condition that states no
    load has no factor to edit."""
    if item.safety_factor is None or not prescribes_factor(item):
        return False
    return table_for(project).row(load_type_of(item)).is_override


def shared_ultimate(results: Sequence[Any]) -> bool:
    """Whether a **shared column header** may carry the ``-ULT`` marker: only
    when every result in the table is of an ULTIMATE load type.

    A **mixed** table has no shared class: its header stays plain and the
    per-row ``SF`` column carries the distinction, because a header that claimed
    ``-ULT`` over rows that are LIMIT would over-state them, and one that
    claimed LIMIT over an ultimate row would invite a reader to factor a load
    that is already factored (note 49 OR-118a). Note 44 OR-172 made the mixed
    table real: 23.367(a)(2) sits in the v-tail's sets beside LIMIT cases.

    **The single owner of that rule** (CLAUDE.md rule 3); ``report.render`` and
    ``report.applied`` both read it.
    """
    return bool(results) and all(is_ultimate(r) for r in results)


# --------------------------------------------------------------------------- #
# The comparison basis (design note 58)
# --------------------------------------------------------------------------- #
def ultimate_basis(value: float, safety_factor: float) -> float:
    """The magnitude one load case is ranked against another by: ``|value| x SF``.

    An envelope or governing-case pick taken over cases whose *prescribed*
    factors differ is a maximum of quantities that are not comparable -- a
    2,000 lb LIMIT case at SF 1.5 sizes more structure than a 2,500 lb case at
    SF 1.0, and a raw-magnitude pick names the second (note 58 D-58.2; the fin
    is where it first bites, 23.367(a)(2) being ULTIMATE among LIMIT cases
    since note 44 OR-172). So every comparison *between* load cases is made on
    the basis the structure is actually sized to. On a uniform-factor set this
    is the raw ranking scaled by a constant, so nothing moves where factors
    agree -- which is every set but the fin's.

    **This is a comparison key, never a delivered value** (note 49 OR-116:
    every load sloads delivers is LIMIT, the factor stated and applied
    nowhere). The factor is required, not defaulted: a case without one is not
    a load case and has no business in a governing-case comparison
    (:func:`prescribes_factor` is that boundary's owner).
    """
    return abs(value) * safety_factor


def uniform_factor(factors: "Sequence[float]") -> Optional[float]:
    """The one factor a set shares, or ``None`` for a mixed set.

    The owner of "same basis" for cross-case *value* constructs (note 58
    D-58.3): a pointwise envelope publishes values, and there is no honest
    value to publish across differing prescribed factors -- the LIMIT envelope
    is not a governance statement, an ultimate-scaled trace would deliver a
    factored load (the G-OR-71 class), and the LIMIT values of ultimate-basis
    winners draw a non-enveloping curve. So a mixed set is refused by name,
    never averaged or defaulted. Distinct from :func:`shared_ultimate`,
    which answers a *header wording* question (may a shared column claim
    ``-ULT``) and returns ``1.0`` or ``None`` only.
    """
    distinct = set(factors)
    return distinct.pop() if len(distinct) == 1 else None


def prescribes_factor(item: Any) -> bool:
    """True unless ``item`` is a condition to which no safety factor applies.

    A safety factor is a property of a **load case**. Much of what the suite
    publishes as a ``ConditionResult`` is not one: surface geometry, weights and
    centres of gravity, design speeds, Mach-limit lines, spanwise `c·cl`
    distributions, a dimensionless landing load factor. Before note 48 those
    carried ``safety_factor = 1.5`` from the dataclass default and printed it,
    which is the false claim **#154** was filed for.

    Two clauses, and the second is the one that matters:

    * the item states no value in load units (:func:`sloads.units.is_load_unit`),
      **and**
    * it carries no ``case_ref``.

    The second clause protects the group a content-only test gets wrong.
    SELECT's *Critical wing load* conditions (ten slots since note 62) publish only CL, V, Nz, Nx and
    altitude — their loads live on ``WingLoadResult`` — but they are load cases,
    they carry a ``CaseRef``, and their bulk-data cards state a factor. Blanking
    them would print ``N/A`` in the case index against a case that has one, which is
    worse than the banner #154 was filed for. Measured over both shipped
    airframes: 38 conditions prescribe no factor on GA6 and 38 on the Baron 58,
    with the wing slots protected in each.

    Anything that is not a ``ConditionResult``-shaped item — every dedicated load
    carrier — prescribes a factor: those types exist only to carry loads.
    """
    if getattr(item, "case_ref", None) is not None:
        return True
    values = getattr(item, "values", None)
    if values is None:
        return True
    return any(is_load_unit(getattr(v, "units", "") or "",
                            getattr(v, "quantity", "") or "")
               for v in values)


# --------------------------------------------------------------------------- #
# The table itself
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Resolution:
    """One case's factor and where it came from — never a bare float.

    ``factor`` is ``None`` when the condition prescribes no factor at all
    (:func:`prescribes_factor`, note 48 OR-82/OR-83) — distinct from 1.0, which
    means *already at ultimate* and is a factor like any other.
    """

    factor: Optional[float]
    basis: str
    status: str
    family_key: str
    far_reference: str = ""
    #: The row the factor was read from; ``""`` on a condition that is not a load case.
    load_type: str = ""

    @property
    def is_override(self) -> bool:
        return self.status == RowStatus.OVERRIDE


@dataclass(frozen=True)
class Row:
    """A rendered row of the governing table: one load type."""

    key: str
    component: str
    part23: str
    part25: str
    group: str
    load_class: str
    factor: float
    derived_factor: float
    basis: str
    status: str
    computed: bool = True

    @property
    def label(self) -> str:
        """The load type's name, which is its key."""
        return self.key

    @property
    def far_reference(self) -> str:
        """The paragraphs the row addresses, Part 23 first (the baseline)."""
        return " / ".join(p for p in (self.part23, self.part25) if p)

    def paragraph(self, part25: bool) -> str:
        """The paragraph a case of this load type states on a project's basis.

        Part 23 is the baseline (design note 90 D-90.8): the Part 25 paragraph
        is stated only on a Part 25 project and only where the row holds one,
        and a row that exists for Part 25 alone states that one.
        """
        return (self.part25 if part25 and self.part25 else self.part23) or self.part25

    @property
    def is_override(self) -> bool:
        return self.status == RowStatus.OVERRIDE

    @property
    def below_regulation(self) -> bool:
        """An override *under* the regulation's derived value — the case that
        carries certification risk, and the one :mod:`sloads.validation` warns on."""
        return self.is_override and self.factor < self.derived_factor


def _derived_basis(row: "load_types.LoadType") -> str:
    """The regulation's basis for a row: its group's, marked where no module
    produces a case of it (the group's own text already says so for two)."""
    basis = _BY_KEY[row.group].basis
    return basis if row.computed or basis.startswith(NOT_COMPUTED) else NOT_COMPUTED + basis


@dataclass
class GoverningTable:
    """The project's governing safety-factor table: derived rows + user overrides.

    Build with :meth:`for_project`.
    """

    rows: List[Row] = field(default_factory=list)
    #: Type names of items :meth:`stamp` was handed that carry no
    #: ``safety_factor`` attribute, so it could not write the factor onto them
    #: (review CR-B-6). An unstamped result is a result whose report figure and
    #: whose bulk-data card can still disagree, which is the whole defect class
    #: F-R1 closed, and a silent ``hasattr`` skip is how it would come back.
    #: Empty on every shipped path, and a test says so.
    unstampable: List[str] = field(default_factory=list)
    #: Whether the project's certification basis is Part 25: it picks the
    #: paragraph a case states (:meth:`Row.paragraph`).
    part25: bool = False

    @classmethod
    def for_project(cls, project: Any = None) -> "GoverningTable":
        overrides: Dict[str, Any] = {}
        policy = getattr(project, "safety_factors", None)
        for ov in getattr(policy, "overrides", ()) or ():
            # Refused here too, so an override built in the session cannot
            # state a factor the file reader and the writer would both refuse
            # (design note 90 D-90.4). An unknown load type is validation's
            # finding: it reaches no row.
            if ov.load_type in overrides:
                raise ValueError(f"safety factor override: {ov.load_type!r} is "
                                 "edited twice; a load type has one factor")
            if ov.load_type in load_types.KEYS and not _positive(ov.factor):
                raise ValueError(f"safety factor override: the factor for "
                                 f"{ov.load_type!r} must be a positive number, "
                                 f"got {ov.factor!r}")
            overrides[ov.load_type] = ov
        rows = []
        for lt in load_types.LOAD_TYPES:
            ov = overrides.get(lt.key)
            factor, basis, status = (
                (lt.factor, _derived_basis(lt), RowStatus.DERIVED) if ov is None
                else (float(ov.factor), ov.basis, RowStatus.OVERRIDE))
            rows.append(Row(lt.key, lt.component, lt.part23, lt.part25, lt.group,
                            lt.load_class, factor, lt.factor, basis, status,
                            lt.computed))
        return cls(rows=rows, part25=bool(getattr(project, "is_part25", False)))

    # -- lookups ----------------------------------------------------------- #
    def row(self, key: str) -> Row:
        for r in self.rows:
            if r.key == key:
                return r
        raise UnknownLoadType(f"load type {key!r} is not in the register")

    @property
    def has_overrides(self) -> bool:
        return any(r.is_override for r in self.rows)

    @property
    def overrides(self) -> List[Row]:
        return [r for r in self.rows if r.is_override]

    def resolve(self, key: str, far_reference: str = "") -> Resolution:
        """The factor for a load type key, with its basis and provenance."""
        r = self.row(key)
        return Resolution(r.factor, r.basis, r.status, r.group,
                          far_reference or r.far_reference, r.key)

    def factor_for(self, item: Any) -> Resolution:
        """The factor for one load-carrying result — the per-case derived view.

        A condition that prescribes no factor at all resolves to ``factor=None``
        (note 48 OR-83). Every other result names its load type and takes that
        row's factor; one that names none is refused (:func:`load_type_of`).
        """
        if not prescribes_factor(item):
            return Resolution(None,
                              "Not a load case — this condition states no load "
                              "and identifies no case, so no factor of safety "
                              "applies to it (14 CFR 23.303 applies to limit "
                              "loads).",
                              RowStatus.DERIVED, REFERENCE_GROUP,
                              getattr(item, "far_reference", "") or "")
        ref = getattr(item, "case_ref", None)
        return self.resolve(
            load_type_of(item),
            getattr(item, "far_reference", "") or getattr(ref, "far_reference", ""))

    def required_factor_for(self, item: Any) -> float:
        """The factor for an item the caller knows to be a load case.

        The case index and the solver decks only ever see load cases, so a
        ``None`` there is not a value to render but a defect upstream: a
        bulk-data card would state a factor for a condition that prescribes
        none. Raises rather than substituting 1.0, which is
        the loud failure note 48 OR-82 asks for (a silent 1.0 is how the F-R1
        defect class returns).
        """
        resolution = self.factor_for(item)
        if resolution.factor is None:
            raise ValueError(
                f"{type(item).__name__} prescribes no safety factor "
                f"(FAR {resolution.far_reference or '—'}) but was handed to a "
                "channel that applies one; see sloads.safety_factors."
                "prescribes_factor and design note 48.")
        return resolution.factor

    def stamp(self, items: Sequence[Any]) -> "GoverningTable":
        """Write the table's factor onto each result's ``safety_factor`` carrier,
        and the load type's paragraph onto its case reference.

        **A case states the paragraph its load type holds for the project's
        basis** (#498, design note 90 D-90.8): the case reference's
        ``far_reference`` is the row's, so the case index, the load files and
        the deck's case map agree with table 1 and a Part 25 project's cases
        state the Part 25 paragraph where the row holds one. The reference is
        replaced, never written to: a stored case and its copies share one, and
        a stamp may not change the project. The result's own ``far_reference``
        is the module's citation for that output and is left alone: the
        coverage table reads it.

        The carrier stays where it is (M4-8: centralize the *policy*, not the
        carrier) — this is how an override reaches the export side, so a report
        figure and its bulk-data card can never state different factors for one
        case (the defect class review finding **F-R1** closed). Returns ``self``
        so a caller can stamp several groups in one expression.
        """
        for item in items or ():
            if hasattr(item, "safety_factor"):
                # ``None`` is written through like any other resolution: a
                # condition that prescribes no factor must not keep the
                # dataclass default, or #154 survives the fix (note 48 OR-82).
                resolution = self.factor_for(item)
                item.safety_factor = resolution.factor
                ref = getattr(item, "case_ref", None)
                if ref is not None and resolution.load_type:
                    key = getattr(ref, "load_type", "") or resolution.load_type
                    stated = self.row(key).paragraph(self.part25)
                    if ref.far_reference != stated:
                        item.case_ref = replace(ref, far_reference=stated)
            else:
                # Recorded, not passed over: see ``unstampable``.
                name = type(item).__name__
                if name not in self.unstampable:
                    self.unstampable.append(name)
        return self


def _positive(factor: Any) -> bool:
    """Whether ``factor`` is a usable safety factor: a positive finite number
    (design note 90 Q3). ``validation.safety_factor_valid`` is the same rule."""
    return (not isinstance(factor, bool) and isinstance(factor, (int, float))
            and math.isfinite(factor) and factor > 0.0)


def stamp_result(project: Any, result: Any) -> Any:
    """Stamp every factor carrier a builder returned, whatever its shape.

    A builder returns a list, a tuple, a ``{component: [results]}`` dict or a
    one-level container of lists (``LoadsResult``, ``CriticalLoadSet``); each
    item with a ``safety_factor`` is stamped from the table. Returns ``result``.
    """
    table = table_for(project)

    def walk(node: Any, depth: int) -> None:
        if node is None or isinstance(node, (str, bytes, int, float)):
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value, depth)
        elif hasattr(node, "safety_factor"):
            table.stamp([node])
        elif is_dataclass(node) and depth < 1:
            for f in fields(node):
                walk(getattr(node, f.name), depth + 1)

    walk(result, 0)
    return result


def stamps_factors(builder: Callable[..., Any]) -> Callable[..., Any]:
    """Decorate a load builder so what it returns has been past the table.

    **A module's own minted factor is not a second owner** (#497 review, P1
    rule 4). ``registry.register`` wraps every module's ``run``, but the
    report, the issue package and the GUI also call the builders, whose
    results carried whatever the module wrote: an edited load type then stated
    its edit in the module view and the regulation's factor in the applied-load
    file beside it. Every ``build_*`` that returns load carriers is decorated,
    so there is no unstamped door. The first argument is the project.
    """
    @functools.wraps(builder)
    def stamped(project: Any, *args: Any, **kwargs: Any) -> Any:
        return stamp_result(project, builder(project, *args, **kwargs))

    return stamped


def set_override(project: Any, load_type: str, factor: Any, basis: str) -> None:
    """Edit one load type's factor on ``project`` (design note 90 D-90.4).

    The one writer of the override layer, shared by every front end. Refused by
    name: a load type the register does not hold, a factor that is not a
    positive number, an empty basis. A factor equal to the regulation's is
    still an override, because it was declared with a basis.
    """
    from .models import SafetyFactorOverride, SafetyFactorPolicyInput

    key = load_types.get(load_type).key
    if not _positive(factor):
        raise ValueError(f"the safety factor for {key!r} must be a positive "
                         f"number, got {factor!r}")
    if not str(basis).strip():
        raise ValueError(f"an edited safety factor must state why: give a "
                         f"basis for {key!r}")
    policy = project.safety_factors or SafetyFactorPolicyInput()
    kept = [o for o in policy.overrides if o.load_type != key]
    kept.append(SafetyFactorOverride(key, float(factor), str(basis).strip()))
    order = {t.key: i for i, t in enumerate(load_types.LOAD_TYPES)}
    kept.sort(key=lambda o: order.get(o.load_type, len(order)))
    project.safety_factors = SafetyFactorPolicyInput(kept)


def clear_override(project: Any, load_type: str) -> None:
    """Return one load type to the regulation's factor."""
    policy = project.safety_factors
    if policy is None:
        return
    kept = [o for o in policy.overrides if o.load_type != load_type]
    project.safety_factors = type(policy)(kept) if kept else None


def table_for(project: Any = None) -> GoverningTable:
    """Shorthand for :meth:`GoverningTable.for_project`."""
    return GoverningTable.for_project(project)


def stamp(project: Any, *groups: Sequence[Any]) -> GoverningTable:
    """Stamp every group with ``project``'s table and return it (for its flags)."""
    table = table_for(project)
    for group in groups:
        table.stamp(group)
    return table
