"""The **governing safety-factor table** — the one authority for every case's factor.

Decision **G-11** (`docs/25_notes/23_step10_ground_cases_plan.md`), the re-shaped
form of backlog item **M4-8**. Before this module the factor was decided ad hoc:
``ConditionResult.safety_factor`` defaulted to ``constants.ULTIMATE_FACTOR`` and
exactly one producer (:mod:`sloads.modules.one_engine_out`) overrode it, with two
silent ``getattr(item, "safety_factor", ULTIMATE_FACTOR)`` fallbacks in
``report/content.py`` reading 1.5 for a factorless case and leaving no trace.

**What the table is.** One row per **load class / condition family**, not per case
(CLAUDE.md practice 3: a cross-cutting convention gets a single-source code owner
plus a drift-guard test). Each row states its factor, its regulatory **basis**, and
its :class:`RowStatus` — derived, overridden or defaulted. A case maps to a family
through :func:`classify`, so **no case can be forgotten by omitting a row**: every
per-case factor, including the report case index's ``SF`` column and the ``SF=``
marker on a bulk-data deck, is a derived view of one of these rows.

**Where the family boundaries come from.** Not invented here — they are 14 CFR
Subpart C's own section groupings (Flight Loads, Control Surface and System Loads,
Ground Loads, ...), so the table's granularity is the regulation's granularity.
Parts 23 and 25 number Subpart C in parallel, so one range table serves both; the
part is carried in the row's basis text, not in the range.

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

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .constants import ULTIMATE_FACTOR
from .units import is_load_unit

__all__ = [
    "DEFAULT_FAMILY",
    "DERIVED_FACTOR",
    "FAMILIES",
    "NOT_COMPUTED",
    "Family",
    "GoverningTable",
    "LoadClass",
    "Resolution",
    "Row",
    "RowStatus",
    "classify",
    "family",
    "stamp",
    "table_for",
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
    value replacing it (G-11 makes every row editable, including the
    regulation-fixed ones, on the precedent of ``APPROVED_CORRECTIONS``: a
    deviation that is not declared is invisible to the analyst, which is the whole
    point of declaring it). ``DEFAULTED`` means a case reached the boundary that
    this table could not classify — it states 1.5 and is **flagged**, never
    silently accepted, and a test asserts zero defaulted rows on every shipped
    fixture so the flag cannot normalise into background noise.
    """

    DERIVED = "derived"
    OVERRIDE = "override"
    DEFAULTED = "defaulted"


@dataclass(frozen=True)
class Family:
    """One condition family: the unit the table resolves a factor for."""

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

#: The governing table's rows, in regulation order. **Adding a produced FAR
#: reference without a family here is a red build, not a footnote** — the
#: unclassified case shows up as :data:`RowStatus.DEFAULTED`.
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
           "row exists so a reference condition is classified rather than "
           "defaulted; its factor is the LIMIT default and is inert."),
)

_BY_KEY: Dict[str, Family] = {f.key: f for f in FAMILIES}

#: The family an unclassifiable case falls back to, flagged as
#: :data:`RowStatus.DEFAULTED`.
DEFAULT_FAMILY = "general"


def family(key: str) -> Family:
    """The :class:`Family` for ``key``, or ``KeyError`` naming the valid keys."""
    try:
        return _BY_KEY[key]
    except KeyError:
        raise KeyError(f"Unknown safety-factor family {key!r}; the governing table "
                       f"has: {', '.join(_BY_KEY)}") from None


# --------------------------------------------------------------------------- #
# Classification: a case -> its family
# --------------------------------------------------------------------------- #
#: Exact-reference rows that override the section ranges **for the reference they
#: name, and only there**, because they sit inside a range whose class they do not
#: share (23.367(a)(2) is an ultimate case inside the limit flight-loads range).
#: An exact hit used to return from :func:`classify` outright, which skipped the
#: multi-reference agreement check below it: ``"23.361(a)(1) / 23.367(a)(2)"``
#: resolved to SF 1.0 on word order, where the same disagreement between two
#: *ranged* references is flagged (#179, review R-9). It now classifies one
#: reference out of many, and the one agreement rule runs over all of them.
_EXACT: Dict[str, str] = {
    "23.367(a)(2)": "engine_ultimate",
    "25.367(a)(2)": "engine_ultimate",
}

#: Paragraphs that **carry another condition's load onto a second surface** and
#: prescribe no condition of their own. 23.427(c) puts the fin's load on the
#: horizontal tail of a T-tail (design note 51 D-51.12): the load is the fin
#: condition's, so the fin condition's paragraph decides its factor. Named beside
#: the condition it carries (``"23.427(c) / 23.367(a)(2)"``) a carrier is left
#: out of the agreement rule; named alone it is classified by its range like any
#: other section. Without this the horizontal tail's share of the
#: 23.367(a)(2) engine-failure load, already ultimate, was stated at 1.5
#: beside a load file that stated 1.0 (#496).
_CARRIERS: Tuple[str, ...] = ("23.427(c)", "25.427(c)")

#: ``(low, high_exclusive) -> family key`` over the Subpart C section number,
#: shared by Parts 23 and 25 (their Subpart C numbering runs in parallel).
_RANGES: Tuple[Tuple[Tuple[int, int], str], ...] = (
    ((21, 30), "reference_data"),
    ((301, 308), "general"),
    ((321, 372), "flight"),
    ((391, 460), "control_system"),
    ((471, 512), "ground"),
    ((521, 538), "water"),
    ((561, 563), "emergency"),
)

#: ``23.485``, ``25.361(a)(3)(i)`` -> part 23/25 and section 485/361. A reference
#: may name several sections (``"23.333/23.337/23.341"``); every one of them is
#: classified and they must agree on a factor (see :func:`classify`).
#:
#: The trailing ``(?!\d)`` is load-bearing. Subpart C sections are two or three
#: digits, but a ``far_reference`` may name a section from elsewhere in the part:
#: STRSPEED cites ``"23.1505/23.1511"`` on its placard advisory and
#: ``"23.1505/23.335(b)(4)"`` on its target-feasibility check. Without the
#: boundary those read as sections **23.150 and 23.151** -- numbers no range
#: holds and no regulation carries -- so the second string named one section the
#: table knows (23.335, flight) and one it had invented, and the pair was
#: reported unclassified. Latent for the same reason R-9 is: those two conditions
#: come from ``operational_implications``, which no shipped path stamps, so the
#: "no defaulted case on a shipped fixture" gate never saw them. A four-digit
#: Subpart G section is now simply not a Subpart C reference: it is not matched
#: at all (#179 sweep, CLAUDE.md practice 4).
_REF_RE = re.compile(r"\b(2[35])\.(\d{2,3})(?!\d)")


def _references(text: str) -> List[str]:
    """Every ``23.xxx`` / ``25.xxx`` section named in ``text``, in written order."""
    return [f"{part}.{sec}" for part, sec in _REF_RE.findall(text or "")]


def _family_of_reference(ref: str) -> Optional[str]:
    section = int(ref.split(".")[1])
    for (low, high), key in _RANGES:
        if low <= section < high:
            return key
    return None


def _families_named(text: str) -> List[Optional[str]]:
    """The family of every section ``text`` names, in written order.

    An :data:`_EXACT` row classifies **the one reference it names**, matched by
    where it sits in the string rather than by whether the string contains it
    anywhere. Position is what keeps ``"23.367(a)(1) / 23.367(a)(2)"`` honest:
    both are section 23.367, only the second is the ultimate family, and a
    containment test would hand the first one the exact row's 1.0.
    """
    exact = {m.start(): key
             for whole, key in _EXACT.items()
             for m in re.finditer(re.escape(whole), text)}
    named = [(m.start(),
              exact.get(m.start(), _family_of_reference(f"{m.group(1)}.{m.group(2)}")))
             for m in _REF_RE.finditer(text)]
    carried = [key for at, key in named
               if not any(text.startswith(c, at) for c in _CARRIERS)]
    return carried if carried else [key for _, key in named]


def classify(item: Any) -> Tuple[Optional[str], str]:
    """``(family_key, far_reference)`` for one case-carrying result.

    The FAR reference is read from the result's own ``far_reference`` or, failing
    that, from its :class:`~sloads.models.results.CaseRef` — the distributed
    component results (wing/body/tail/control) carry theirs only on the case ref.

    A reference naming several sections is classified by **all** of them: the
    first is the family, and if any other resolves to a family with a *different*
    factor the case is left unclassified rather than silently taking the first —
    an ambiguity that would otherwise decide a deliverable's factor by word order.
    ``None`` means unclassified; the caller flags it as
    :data:`RowStatus.DEFAULTED`.

    **There is one path through that rule, and an exact row does not skip it**
    (#179, review R-9). An :data:`_EXACT` hit used to return before the agreement
    check ran, so ``"23.361(a)(1) / 23.367(a)(2)"`` — a LIMIT section beside the
    exact ultimate one — resolved to SF **1.0** on word order, the unconservative
    answer, while the same disagreement between two ranged references was flagged.
    An exact row now classifies its own reference (:func:`_families_named`) and
    the agreement rule runs over every reference, exact or ranged. A case whose
    references disagree is unclassified and flagged — which is the promise the
    table makes: flagged, never silently defaulted.
    """
    text = (getattr(item, "far_reference", "") or "")
    if not _REF_RE.search(text):
        ref = getattr(item, "case_ref", None)
        text = getattr(ref, "far_reference", "") or text
    keys = _families_named(text)
    if not keys:
        # No FAR section named: a configuration/geometry/weights reference
        # condition. Anything else with prose but no section is unclassified.
        return ("reference_data"
                if text.strip().lower() in ("", "configuration", "geometry")
                else None), text
    if any(k is None for k in keys):
        return None, text
    found = [k for k in keys if k is not None]
    if len({_BY_KEY[k].derived_factor for k in found}) > 1:
        return None, text
    return found[0], text


# --------------------------------------------------------------------------- #
# Does this condition prescribe a factor at all? (note 48 OR-83)
# --------------------------------------------------------------------------- #
def shared_basis_factor(results: Sequence[Any]) -> Optional[float]:
    """The basis a **shared column header** may state: ``1.0``, or ``None``.

    ``1.0`` only when every result in the table is already ultimate -- the two
    families the regulation prescribes that way, ``engine_ultimate``
    (23.367(a)(2)) and ``emergency`` (23.561(b)). A **mixed** table has no shared
    basis: its header stays plain and the per-row ``SF`` column carries the
    distinction, because a header that claimed ``-ULT`` over rows that are LIMIT
    would over-state five of six rows, and one that claimed LIMIT over an
    ultimate row would invite a reader to factor a load that is already factored
    (note 49 OR-118a).

    **The single owner of that rule.** It was written twice -- once in
    ``report.render._table_sf`` for the document's tables, once as an assumption
    in ``export.deck_format.load_label`` that no already-ultimate case would
    ever reach a per-component CSV. Note 44 OR-172 made the assumption false:
    admitting 23.367 to the fin's critical set puts an ``engine_ultimate`` case
    into the v-tail chordwise and spanwise sets alongside five LIMIT ones. The
    guard that assumption was carrying fired on the first run, which is what it
    was for; this function is where the rule lives now (CLAUDE.md rule 3).
    """
    # Read directly, never through a ``getattr`` default (M4-16, #180). The
    # sequence is heterogeneous -- conditions here, applied rows there -- but
    # every element type mints the field, and a default of ``None`` would make
    # a renamed field look exactly like a table with no shared basis: the
    # ``-ULT`` header would simply stop appearing, with nothing raised.
    factors = [r.safety_factor for r in results]
    return 1.0 if factors and all(f == 1.0 for f in factors) else None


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
    never averaged or defaulted. Distinct from :func:`shared_basis_factor`,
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

    @property
    def is_override(self) -> bool:
        return self.status == RowStatus.OVERRIDE

    @property
    def is_defaulted(self) -> bool:
        return self.status == RowStatus.DEFAULTED


@dataclass(frozen=True)
class Row:
    """A rendered row of the governing table."""

    key: str
    label: str
    far_reference: str
    load_class: str
    factor: float
    derived_factor: float
    basis: str
    status: str

    @property
    def is_override(self) -> bool:
        return self.status == RowStatus.OVERRIDE

    @property
    def below_regulation(self) -> bool:
        """An override *under* the regulation's derived value — the case that
        carries certification risk, and the one :mod:`sloads.validation` warns on."""
        return self.is_override and self.factor < self.derived_factor


@dataclass
class GoverningTable:
    """The project's governing safety-factor table: derived rows + user overrides.

    Build with :meth:`for_project`. ``defaulted`` accumulates the FAR references
    of cases this table could not classify, so a caller can state them rather than
    discover them — an empty list is the shipped-fixture requirement.
    """

    rows: List[Row] = field(default_factory=list)
    defaulted: List[str] = field(default_factory=list)
    #: Type names of items :meth:`stamp` was handed that carry no
    #: ``safety_factor`` attribute, so it could not write the factor onto them
    #: (review CR-B-6). Recorded the way ``defaulted`` records an unclassifiable
    #: case: an unstamped result is a result whose report figure and whose
    #: bulk-data card can still disagree, which is the whole defect class F-R1
    #: closed, and a silent ``hasattr`` skip is how it would come back. Empty on
    #: every shipped path, and a test says so.
    unstampable: List[str] = field(default_factory=list)

    @classmethod
    def for_project(cls, project: Any = None) -> "GoverningTable":
        overrides: Dict[str, Any] = {}
        policy = getattr(project, "safety_factors", None)
        for ov in getattr(policy, "overrides", ()) or ():
            overrides[ov.family] = ov
        rows = []
        for fam in FAMILIES:
            ov = overrides.get(fam.key)
            if ov is None:
                rows.append(Row(fam.key, fam.label, fam.far_reference,
                                fam.load_class, fam.derived_factor,
                                fam.derived_factor, fam.basis, RowStatus.DERIVED))
            else:
                rows.append(Row(fam.key, fam.label, fam.far_reference,
                                fam.load_class, float(ov.factor),
                                fam.derived_factor, ov.basis, RowStatus.OVERRIDE))
        return cls(rows=rows)

    # -- lookups ----------------------------------------------------------- #
    def row(self, key: str) -> Row:
        for r in self.rows:
            if r.key == key:
                return r
        raise KeyError(f"Unknown safety-factor family {key!r}")

    @property
    def has_overrides(self) -> bool:
        return any(r.is_override for r in self.rows)

    @property
    def overrides(self) -> List[Row]:
        return [r for r in self.rows if r.is_override]

    def resolve(self, key: str, far_reference: str = "") -> Resolution:
        """The factor for a family key, with its basis and provenance."""
        r = self.row(key)
        return Resolution(r.factor, r.basis, r.status, r.key,
                          far_reference or r.far_reference)

    def factor_for(self, item: Any) -> Resolution:
        """The factor for one case-carrying result — the per-case derived view.

        An unclassifiable case does not raise (G-11, user decision): it states the
        conservative ``ULTIMATE_FACTOR`` and is returned as
        :data:`RowStatus.DEFAULTED`, and its reference is recorded in
        :attr:`defaulted` so the report and the methods stamp can name it.

        A condition that prescribes no factor at all resolves to ``factor=None``
        with its family still named (note 48 OR-83). That is **not** a defaulted
        case — nothing failed to classify — so it is not recorded in
        :attr:`defaulted` and does not trip the "no defaulted row on a shipped
        fixture" gate.
        """
        key, ref = classify(item)
        if not prescribes_factor(item):
            return Resolution(None,
                              "Not a load case — this condition states no load "
                              "and identifies no case, so no factor of safety "
                              "applies to it (14 CFR 23.303 applies to limit "
                              "loads).",
                              RowStatus.DERIVED, key or DEFAULT_FAMILY, ref)
        if key is None:
            if ref not in self.defaulted:
                self.defaulted.append(ref)
            return Resolution(ULTIMATE_FACTOR,
                              "Unclassified condition — no row of the governing "
                              "table matched this FAR reference; stated at the "
                              "conservative default and flagged.",
                              RowStatus.DEFAULTED, DEFAULT_FAMILY, ref)
        return self.resolve(key, ref)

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
        """Write the table's factor onto each result's ``safety_factor`` carrier.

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
                item.safety_factor = self.factor_for(item).factor
            else:
                # Recorded, not passed over: see ``unstampable``.
                name = type(item).__name__
                if name not in self.unstampable:
                    self.unstampable.append(name)
        return self


def table_for(project: Any = None) -> GoverningTable:
    """Shorthand for :meth:`GoverningTable.for_project`."""
    return GoverningTable.for_project(project)


def stamp(project: Any, *groups: Sequence[Any]) -> GoverningTable:
    """Stamp every group with ``project``'s table and return it (for its flags)."""
    table = table_for(project)
    for group in groups:
        table.stamp(group)
    return table
