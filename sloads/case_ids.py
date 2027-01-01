"""Structured load-case ID allocation (Step D1; unified at M4-2).

Exactly six component prefixes -- control surfaces fold into their host
structural component, per the D-1 taxonomy decision:

======================  ========  ============================================
Component               Prefix    Hosts
======================  ========  ============================================
wing                    ``W``     SELECT + WINGINER/NETLOADS, AILERON, FLAPLOAD, wing tab
htail                   ``HT``    SELECT rational h-tail loads, htail tab
vtail                   ``VT``    SELECT rational v-tail loads, ONENGOUT, vtail tab
fuselage                ``F``     SELECT critical fuselage conditions
engine_mount            ``EM``    ENGLOADS
landing_gear            ``LG``    LANDLOAD
======================  ========  ============================================

IDs are ``f"{prefix}-{seq:02d}"``. **One ID per physical condition** (M4-2
decision 1): where two modules deliver the same condition -- SELECT names the
governing wing point, WINGINER/NETLOADS distribute it spanwise -- they carry the
*same* ``CaseRef``, minted once, so ``report.tables.case_index_rows_from``'s
dedupe-by-``case_id`` collapses them to one row as it was written to.

Wing sequence: fixed slots, not positions (M4-2 decision 4)
-----------------------------------------------------------
The wing ``seq`` is a property of the *condition*, taken from
:data:`WING_SLOTS` -- ``select_wing``'s own fixed pick order. A wing case is
``W-01`` because it is PHAA, not because it happened to be first in a list, so a
changed envelope (one pick missing, a different order in
``WingMassInput.cases``) leaves a gap instead of renumbering every other case.
Persisted ``selected_case_ids`` and previously exported decks reference these
strings, which is why they may not float.

Bands
-----
Modules that mint from their own allocator are **banded** into disjoint numeric
ranges wide enough that no realistic case count collides -- two independent
counters starting at 1 would otherwise produce the same ID for two different
physical cases (an outright collision, not merely a divergent sequence):

* ``W-01``..``W-19`` -- the fixed :data:`WING_SLOTS` conditions (SELECT and the
  WINGINER/NETLOADS results derived from them: the same case, the same ID)
* ``W-20``..``W-25`` -- :data:`WING_BAND_EXTRA`: a hand-authored
  ``WingMassInput.cases`` entry with no ``WING_SLOTS`` name (a concept-mode
  extra condition SELECT does not emit)
* ``W-26``..``W-29`` -- :data:`FLAPS_DOWN_SLOTS`: the critical flaps-down wing
  conditions (design note 89 D-89.5), fixed by slot. ``W-11``..``W-19`` are not
  free: agreed notes 77, 78, 79 and 85 have reserved ids there.
* ``W-30``..``W-39`` -- :data:`SUBSTITUTE_BANDS`: a substitute for a critical
  condition whose loading the weight items cannot produce (design note 88
  D-88.6), power-on from ``W-35``. Its own id, because it is not that condition.
* ``W-40``..``W-49`` -- :data:`WING_BAND_POWER`: the power-on twins of the
  :data:`WING_SLOTS` conditions (``PHAA-P`` is ``W-40``), fixed by slot like
  their power-off originals (design note 21 §10, #226)
* ``W-50``..``W-59`` -- AILERON
* ``W-60``..``W-69`` -- FLAPLOAD
* ``W-70``..``W-75`` -- a wing-hosted tab (TABLOADS)
* ``W-76``..``W-79`` -- :data:`WING_BAND_SUBSTITUTE_FLAPS_DOWN`: the flaps-down
  wing conditions' substitutes, fixed by slot (#495). ``W-30``..``W-34`` has no
  room for them: the ten flaps-up slots already share its five ids.
  ``W-80``..``W-99`` are not free: agreed note 85 has reserved them.
* ``HT-01``..``HT-15`` -- SELECT's rational h-tail conditions, the flaps-extended
  ones after the rest (design note 89 D-89.8)
* ``HT-16``..``HT-19`` -- :data:`HTAIL_BAND_SUBSTITUTE_EXTENDED`: the
  flaps-extended conditions' substitutes, which ``HT-60``..``HT-69`` has no room
  for; no power-on twin, as those conditions have none
* ``HT-20``..``HT-49`` -- :data:`HTAIL_BAND_TTAIL`: a T-tail h-tail condition
  carrying a fin condition's AC 23-9 induced rolling moment (``INDUCED ROLL --
  <fin condition>``, design note 51 D-51.12). Minted by ``tail_span``.
* ``HT-50``..``HT-59`` -- a horizontal-tail-hosted tab
* ``HT-60``..``HT-79`` -- substitutes, power-on from ``HT-70``
* ``HT-80``..``HT-99`` -- :data:`HTAIL_BAND_POWER`: SELECT's power-on h-tail
  conditions (``... -P``, design note 21 §10)
* ``VT-01``..``VT-19`` -- SELECT's rational v-tail conditions
* ``VT-20``..``VT-29`` -- :data:`VTAIL_BAND_TTAIL`: a T-tail fin condition
  that reacts a horizontal-tail case at the fin tip (``HTAIL UNSYM``, design
  note 51 D-51.2a). Minted by ``tail_span``, not SELECT.
* ``VT-30``..``VT-49`` -- :data:`VTAIL_BAND_ONENGOUT`: ONENGOUT (23.367). Its
  dynamic one-engine-out case is **not** one of SELECT's picks, so it is a
  different case object with its own ID -- banded rather than sharing SELECT's
  counter, which would need cross-module allocator state and make IDs depend on
  module run order (M4-2 decision 5).
* ``VT-50``..``VT-99`` -- a vertical-tail-hosted tab
* ``F-01``..``F-29`` -- SELECT's critical fuselage conditions
* ``F-30``..``F-49`` -- substitutes, power-on from ``F-40``
* ``F-50``..``F-99`` -- :data:`FUSELAGE_BAND_POWER`: their power-on twins
* ``EM-01``..``EM-49`` -- ENGLOADS' Part 23 conditions, engine by engine
* ``EM-50``..``EM-99`` -- :data:`ENGINE_BAND_PART25`: its Part 25 conditions,
  engine by engine, so an id names one condition on either certification basis
  (design note 87 D-87.1)

``tests/test_case_ids.py`` is the drift guard: it asserts every minted ID across
a full run is unique, so a new minter that forgets its band fails there rather
than in a deck. Each band's top edge is :data:`BAND_LAST`, and a band that
fills is refused by name at the mint (#366) rather than spilling into the next.

Deck subcase numbering (M4-2 decision 8)
----------------------------------------
:func:`subcase_id` maps a case ID to the integer a solver deck uses for its
``SUBCASE`` and its load-set ``SID``. It is a pure function of the case ID, so a
filtered export (``filter_by_selected_case_ids``) cannot renumber the subcases
that survive, and the component blocks keep wing/tail/body subcases distinct in
an assembled multi-component deck.

The full-span balanced deck mints through :func:`balanced_subcase_id`, which is
the same map moved into its own per-hand block (decision **D-R7**, 2026-08-10):
that deck is the only family carrying handed twins, and an integer subcase id
has nowhere to put the ``L``/``R`` suffix.

Because there are two minters, one case can hold **two** deck numbers -- ``W-05``
is ``105`` in the wing component deck and ``5105`` in the assembled one.
:func:`deck_load_id` is the single owner of that choice for every deliverable
(report, case index, GUI), and :func:`case_label` the single formatter that
states id + ``LABEL`` + ``LOAD``/``SUBCASE`` together
(``docs/25_notes/22_case_load_id_linkage_note.md``).
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from .power import base_label, is_power_on

COMPONENT_PREFIX: Dict[str, str] = {
    "wing": "W",
    "htail": "HT",
    "vtail": "VT",
    "fuselage": "F",
    "engine_mount": "EM",
    "landing_gear": "LG",
}

#: The wing condition -> sequence number map: ``select_wing``'s fixed pick order
#: (``modules/select.py``'s ``picks`` list). The *name* owns the number, so
#: WINGINER/NETLOADS and SELECT reach the same ID for the same condition without
#: sharing runtime state, and a missing pick leaves a gap rather than shifting
#: its neighbours (M4-2 decision 4).
WING_SLOTS: Dict[str, int] = {
    "PHAA": 1,
    "PLAA": 2,
    "PMAA": 3,
    "NMAA": 4,
    "ACRL": 5,
    "TORS": 6,
    # Above SELECT.BAS (design note 62 D-62.3, #288): appended after TORS so
    # W-01..W-06 do not move and no persisted ``selected_case_ids`` or exported
    # deck re-reads. A slot with no eligible point is a gap, as ever.
    "NHAA": 7,
    "NLAA": 8,
    "PNZ": 9,
    "NNZ": 10,
}

#: The critical flaps-down wing conditions (design note 89 D-89.5, #491): the
#: largest and smallest root bending, the most nose-down root torsion about the
#: loads reference axis, the largest aft root bending. No power-on twin exists:
#: 14 CFR 23.345(c) lets the thrust be taken as zero, and FLTLOADS runs none.
FLAPS_DOWN_SLOTS: Dict[str, int] = {"FDUP": 26, "FDDN": 27, "FDTN": 28, "FDAF": 29}

# Reserved starting sequence numbers for each band (see the module docstring).
# An allocator is pre-seeded at (band_start - 1) so its first next_id() call
# yields band_start.
WING_BAND_SLOTS = 1        # WING_SLOTS conditions: 1..19
WING_BAND_EXTRA = 20       # hand-authored wing cases outside WING_SLOTS: 20..25
WING_BAND_FLAPS_DOWN = 26  # FLAPS_DOWN_SLOTS conditions: 26..29
WING_BAND_POWER = 40       # the WING_SLOTS conditions' power-on twins: 40..49
WING_BAND_AILERON = 50
WING_BAND_FLAP = 60
WING_BAND_TAB = 70
# The flaps-down wing conditions' substitutes, one place per slot (#495).
WING_BAND_SUBSTITUTE_FLAPS_DOWN = 76

# TABLOADS mints from its own allocator (not SELECT's), so its HT-/VT- tab ids
# are banded away from SELECT's own htail/vtail sequences.
HTAIL_BAND_TAB = 50
VTAIL_BAND_TAB = 50

# ONENGOUT's own VT- band, below the tab band (M4-2 decision 5).
# The T-tail fin conditions tail_span mints (note 51 D-51.2a), below ONENGOUT's.
VTAIL_BAND_TTAIL = 20
# The T-tail h-tail conditions tail_span mints, one per fin condition carrying
# the AC 23-9 induced moment (note 51 D-51.12): HT-20..HT-49, below the tab band.
HTAIL_BAND_TTAIL = 20
VTAIL_BAND_ONENGOUT = 30
# The flaps-extended h-tail conditions' substitutes (design note 89 D-89.7).
HTAIL_BAND_SUBSTITUTE_EXTENDED = 16
# SELECT's power-on h-tail and fuselage conditions (design note 21 §10, #226),
# minted after every power-off condition from a second allocator.
HTAIL_BAND_POWER = 80
FUSELAGE_BAND_POWER = 50
# ENGLOADS' Part 25 conditions (design note 87 D-87.1, #482), minted from a
# second allocator so the Part 23 ids are the same on either basis.
ENGINE_BAND_PART25 = 50

#: Substitute conditions (design note 88 D-88.6, #490): ``component -> (power-off
#: band, power-on band)``.
SUBSTITUTE_BANDS: Dict[str, Tuple[int, int]] = {
    "wing": (30, 35),
    "htail": (60, 70),
    "fuselage": (30, 40),
}

#: SELECT's flaps-extended h-tail conditions, FAR 23.421 and 23.425(a)(2).
EXTENDED_HTAIL_CONDITIONS: Tuple[str, ...] = (
    "BAL UP EXTENDED", "BAL DN EXTENDED", "GUST UP EXTENDED", "GUST DN EXTENDED")

#: The place of each tail and fuselage condition's substitute in its band, so an id
#: names one condition whichever others a project has to substitute (the printed
#: report and the deck are built on two projects). The wing's ten slots do not fit
#: its five ids, so the wing's are handed out in order. The flaps-down wing slots
#: have a band of their own, in :data:`FLAPS_DOWN_SLOTS` order.
SUBSTITUTE_SLOTS: Dict[str, Tuple[str, ...]] = {
    "htail": ("BAL UP RETRACTED", "BAL DN RETRACTED", "UNCHECKED MAN DN", "UNCHECKED MAN UP",
              "CHECKED MAN DN", "CHECKED MAN UP", "GUST UP RETRACTED", "GUST DN RETRACTED",
              "UNSYMMETRICAL"),
    "fuselage": ("MAX DOWN LOAD ON WING", "AFT DOWN BENDING", "AFT UP BENDING", "GREATEST NZ"),
}

#: The last sequence number of each band, by component and band start -- **the
#: one owner of every band's top edge** (#366). A band ends where the next one
#: starts, and the last band where the component's 100-wide deck subcase block
#: does (:data:`SUBCASE_BLOCK`); a component with no row here has one band,
#: ``01``..``99``. :class:`CaseIdAllocator` and :func:`band_case_id` both read
#: it, so a band that fills is refused by name instead of minting the next
#: band's first id -- a silent collision that would corrupt the case index and
#: the deck's subcase numbering.
BAND_LAST: Dict[str, Dict[int, int]] = {
    "wing": {WING_BAND_SLOTS: WING_BAND_EXTRA - 1, WING_BAND_EXTRA: WING_BAND_FLAPS_DOWN - 1,
             WING_BAND_FLAPS_DOWN: 29, 30: 34, 35: 39,
             WING_BAND_POWER: WING_BAND_AILERON - 1,
             WING_BAND_AILERON: WING_BAND_FLAP - 1, WING_BAND_FLAP: WING_BAND_TAB - 1,
             WING_BAND_TAB: WING_BAND_SUBSTITUTE_FLAPS_DOWN - 1,
             WING_BAND_SUBSTITUTE_FLAPS_DOWN: 79},
    "htail": {1: HTAIL_BAND_SUBSTITUTE_EXTENDED - 1,
              HTAIL_BAND_SUBSTITUTE_EXTENDED: HTAIL_BAND_TTAIL - 1,
              HTAIL_BAND_TTAIL: HTAIL_BAND_TAB - 1,
              HTAIL_BAND_TAB: 59, 60: 69, 70: 79, HTAIL_BAND_POWER: 99},
    "fuselage": {1: 29, 30: 39, 40: 49, FUSELAGE_BAND_POWER: 99},
    "vtail": {1: VTAIL_BAND_TTAIL - 1, VTAIL_BAND_TTAIL: VTAIL_BAND_ONENGOUT - 1,
              VTAIL_BAND_ONENGOUT: VTAIL_BAND_TAB - 1, VTAIL_BAND_TAB: 99},
    "engine_mount": {1: ENGINE_BAND_PART25 - 1, ENGINE_BAND_PART25: 99},
}


def band_last(component: str, band_start: int) -> int:
    """The last sequence number the band starting at ``band_start`` may mint."""
    # default: a band with no stated end runs to the end of its block of 99
    return BAND_LAST.get(component, {}).get(band_start, 99)


def substitute_band(component: str, family: str, power_on: bool) -> Tuple[int, Optional[int]]:
    """``(band start, place in it)`` of the substitute of ``component``'s condition
    ``family``; the place is ``None`` for the wing's flaps-up slots, whose ids go
    out in order."""
    if component == "wing" and family in FLAPS_DOWN_SLOTS:
        return WING_BAND_SUBSTITUTE_FLAPS_DOWN, list(FLAPS_DOWN_SLOTS).index(family)
    if component == "htail" and family in EXTENDED_HTAIL_CONDITIONS:
        return HTAIL_BAND_SUBSTITUTE_EXTENDED, EXTENDED_HTAIL_CONDITIONS.index(family)
    slots = SUBSTITUTE_SLOTS.get(component)
    return (SUBSTITUTE_BANDS[component][power_on],
            None if slots is None else slots.index(family))


def band_case_id(component: str, band_start: int, k: int) -> str:
    """The ``k``-th (0-based) id of a band, refused by name past its top edge.

    For the ids a module mints by position rather than through an allocator
    (``tail_span``'s T-tail bands)."""
    n = band_start + k
    last = band_last(component, band_start)
    if not 0 <= k <= last - band_start:
        prefix = COMPONENT_PREFIX[component]
        raise ValueError(
            f"case id band {prefix}-{band_start:02d}..{prefix}-{last:02d} is full: "
            f"case {k + 1} would mint {prefix}-{n:02d}, beyond the band's "
            f"{last - band_start + 1} ids, which belongs to the next band (#366)")
    return f"{COMPONENT_PREFIX[component]}-{n:02d}"


class CaseIdAllocator:
    """A per-call-site sequential allocator: one counter per component.

    Not shared across modules or runs -- create a fresh instance at the top of
    each minting build function so IDs are a pure function of that function's
    own (already-deterministic) emission order.
    """

    def __init__(self) -> None:
        self._counters: Dict[str, int] = {}
        self._starts: Dict[str, int] = {}

    def seed(self, component: str, start_before: int) -> None:
        """Pre-seed a component's counter so the next ``next_id`` call yields
        ``start_before`` (used to start a band at 20/30/50/60/70)."""
        self._counters[component] = start_before - 1
        self._starts[component] = start_before

    def next_id(self, component: str) -> str:
        """The component's next id, refused by name once its band is full
        (:data:`BAND_LAST`, #366)."""
        # default: a component not yet minted numbers from 1, and its counter from 0
        start = self._starts.get(component, 1)
        n = self._counters.get(component, 0) + 1
        self._counters[component] = n
        return band_case_id(component, start, n - start)


def is_wing_slot(label: str) -> bool:
    """Whether ``label`` is a fixed-slot wing condition, clean or flaps-down, or
    a clean one's power-on twin."""
    return base_label(label) in WING_SLOTS or label in FLAPS_DOWN_SLOTS


def wing_case_id(label: str) -> str:
    """The ``W-nn`` id of the fixed-slot wing condition ``label`` (``"PHAA"``),
    or of its power-on twin (``"PHAA-P"`` -> ``W-40``, :data:`WING_BAND_POWER`).

    Raises :class:`KeyError` for a label outside :data:`WING_SLOTS` and
    :data:`FLAPS_DOWN_SLOTS` -- the caller decides whether that is an error or an
    extra-band case."""
    if label in FLAPS_DOWN_SLOTS:
        return f"{COMPONENT_PREFIX['wing']}-{FLAPS_DOWN_SLOTS[label]:02d}"
    slot = WING_SLOTS[base_label(label)]
    if is_power_on(label):
        return f"{COMPONENT_PREFIX['wing']}-{WING_BAND_POWER + slot - WING_BAND_SLOTS:02d}"
    return f"{COMPONENT_PREFIX['wing']}-{slot:02d}"


#: The id prefix of an assessment case (design note 92 D-92.10): a case a user
#: states and ``sloads assess`` runs. No component mints into it and no SELECT
#: search reaches it, so an assessment id is never a release id.
ASSESSMENT_PREFIX = "ASM"

#: The most cases one assessment set holds: the two digits of an id.
ASSESSMENT_LAST = 99


def assessment_case_id(k: int) -> str:
    """The id of the ``k``-th (0-based) case of an assessment set, ``ASM-01`` on,
    refused past :data:`ASSESSMENT_LAST`."""
    if not 0 <= k < ASSESSMENT_LAST:
        raise ValueError(f"an assessment set holds at most {ASSESSMENT_LAST} cases; "
                         f"case {k + 1} has no id")
    return f"{ASSESSMENT_PREFIX}-{k + 1:02d}"


#: Deck subcase/SID block per component prefix: ``W-03`` -> ``103``,
#: ``HT-02`` -> ``202``, ... Blocks are 100 wide, which covers every band above
#: (the widest, ``W``, tops out in the 70s). ``ASM`` is the assessment set's.
SUBCASE_BLOCK: Dict[str, int] = {
    "W": 100,
    "HT": 200,
    "VT": 300,
    "F": 400,
    "EM": 500,
    "LG": 600,
    ASSESSMENT_PREFIX: 900,
}


#: The handedness suffixes a balanced case id may carry (plan 11 decision B-7).
HANDS = ("L", "R")


def handed_case_id(case_id: str, hand: str) -> str:
    """``("W-05", "R") -> "W-05R"`` -- the handed form of a case id (B-7).

    Every asymmetric family has an opposite-hand twin, and decision B-7 makes
    handedness a **suffix on the existing id** rather than a new ID series
    (``CLAUDE.md`` naming rule): the unhanded id remains the physical condition,
    and ``W-05L``/``W-05R`` are the two cases derived from it. Idempotent -- a
    handed id re-handed keeps one suffix, so a twin of a twin is not ``W-05RL``.

    Deliberately **not** understood by :func:`subcase_id`: a handed id reaching
    the per-component numbering would mean a component deck had grown a hand it
    has no band for. That raises, loudly, which is correct. The assembled deck,
    which is where handed cases live, mints through
    :func:`balanced_subcase_id` instead.
    """
    if hand not in HANDS:
        raise ValueError(f"hand must be one of {HANDS}, got {hand!r}")
    return unhanded_case_id(case_id) + hand


def unhanded_case_id(case_id: str) -> str:
    """The physical condition's id, with any handedness suffix removed."""
    return case_id[:-1] if case_id[-1:] in HANDS else case_id


def index_case_id(case_id: str) -> str:
    """The id the **load-case index** names a delivered id under (#241).

    A delivered row may carry an id the index does not list verbatim, because one
    index row can stand for more than one delivered case: a handed twin
    (``W-05R``) is the assembled deck's view of ``W-05``, a suffix on an id that
    *is* listed, so the join is a strip. (The gyro condition's ``a``-``d``
    suffixes retired at design note 66 Q7, #286: each sign combination carries
    an id of its own.)

    Returns ``case_id`` unchanged when it carries no hand, which is every id in
    every other family.
    """
    return unhanded_case_id(case_id)


def subcase_id(case_id: str) -> int:
    """The deck ``SUBCASE`` / load-set ``SID`` integer for ``case_id``.

    ``"W-03"`` -> ``103``, ``"VT-31"`` -> ``331``. Deterministic and reversible
    by eye, so a solver result labelled ``SUBCASE 103`` traces back to the
    governing condition through the deck's own ``$`` map block and the exported
    case index (M4-2 decisions 8/9).

    Raises :class:`ValueError` for a string that is not a case ID -- the deck
    writers fall back to positional numbering only for results that carry no
    ``CaseRef`` at all, never for a malformed one.
    """
    prefix, _, seq = case_id.partition("-")
    if prefix not in SUBCASE_BLOCK or not seq.isdigit():
        raise ValueError(f"not a case id: {case_id!r}")
    return SUBCASE_BLOCK[prefix] + int(seq)


#: The assembled (balanced) deck's subcase block, per hand: the thousands part
#: names the hand, the rest is the case's own :func:`subcase_id`, so ``W-05R``
#: reads as *starboard, wing slot 5* by eye. ``6000`` is deliberately skipped --
#: the balanced deck's own GIDs run 6001-7000, and a file whose SUBCASE ids
#: repeat its node numbers is needlessly hard to read (``export/bands.py``).
BALANCED_HAND_BLOCK: Dict[str, int] = {"": 5000, "R": 7000, "L": 8000}


def balanced_subcase_id(case_id: str, hand: str = "") -> int:
    """The assembled deck's ``SUBCASE`` / ``SID`` integer for ``case_id`` (D-R7).

    ``"W-01"`` -> ``5101``, ``"W-05R"`` -> ``7105``, ``"VT-01L"`` -> ``8301``.

    ``hand`` states the case's hand **explicitly** and wins over any suffix on
    the id (decision G-8). Every case shipped before the ground families carries
    its hand in its id, so the two agree and no shipped number moves -- ``W-05R``
    is still ``7105`` whether the hand is passed or parsed. What needed the
    parameter is the 23.485 side family, where LANDLOAD supplies **both** drift
    directions under ids of their own: ``LG-19`` is the port case and ``LG-20``
    the starboard, with no suffix on either, because minting ``LG-19L``/``LG-19R``
    beside a shipped ``LG-20`` would put two ids on one physical condition (M4-2
    decision 1 forbids it). Read off the id alone, both would land in the
    symmetric ``5000`` block and the port case would collide with nothing while
    claiming to be unhanded.

    The assembled deck numbered its subcases positionally (``BALANCED_SID_BASE +
    i``) until 2026-08-10, which is exactly the renumbering instability M4-2
    decision 8 removed from every other deck family: dropping one condition from
    the set moved the id of every case after it, and a solver result labelled
    ``SUBCASE 5007`` meant nothing without the run that produced it. Minted here
    instead, from the case's own :class:`~sloads.models.CaseRef` id, the number
    survives any edit to the case set and traces back by eye.

    Handedness is a **block**, not a suffix on the number, because a ``SUBCASE``
    id is an integer: the port twin of ``W-05`` cannot be ``7105L``. The
    unhanded id still names the physical condition, so the two twins of one
    condition differ only in their thousands digit.
    """
    if hand and hand not in HANDS:
        raise ValueError(f"hand must be one of {HANDS} or blank, got {hand!r}")
    hand = hand or (case_id[-1:] if case_id[-1:] in HANDS else "")
    return BALANCED_HAND_BLOCK[hand] + subcase_id(unhanded_case_id(case_id))


# --------------------------------------------------------------------------- #
# Deck-side identity for the deliverables (report, case index, GUI)
# --------------------------------------------------------------------------- #
#: The two deck families a case can be numbered in. They are **not**
#: interchangeable and one case may have a number in both: ``W-05`` is ``105`` in
#: the wing component deck and ``5105`` in the assembled full-span deck. Every
#: deliverable that prints the integer states which family it is quoting, because
#: an unqualified number is silently wrong for whichever family it is not.
COMPONENT_DECK = "component"
ASSEMBLED_DECK = "assembled"
DECK_FAMILIES = (COMPONENT_DECK, ASSEMBLED_DECK)


def deck_load_id(case_id: str, family: str = COMPONENT_DECK, hand: str = "") -> str:
    """The deck ``LOAD``/``SUBCASE`` integer for ``case_id`` as display text.

    ``hand`` is passed straight to :func:`balanced_subcase_id` and matters for
    the same one family (G-8): a caller quoting the assembled deck's number for a
    ``LG-19``/``LG-20`` side case must hand it the case's hand, or it will read
    the unsuffixed id as symmetric and print a number the deck does not contain.

    The single owner of "which minter applies, and what a case without a number
    in this family shows" -- the report (``report/content``), the case index
    (``report/applied``) and the GUI all read it here rather than each
    reaching into :func:`subcase_id` / :func:`balanced_subcase_id` with their own
    handedness rule. ``tests/test_case_ids.py`` pins the answers against the deck
    writers' own output.

    Returns ``""`` -- never raises -- when the case has no number in ``family``:

    * a **handed** id (``W-05R``) in the component family: those cases exist only
      in the assembled deck, and :func:`subcase_id` refuses a hand by design;
    * a string that is not a case id at all.

    A blank is deliberate and is never filled with the positional fallback
    (``sid_base + index``) the deck writers keep for a result carrying no
    ``CaseRef``: that number is the position-dependent id M4-2 decision 8
    removed, and publishing it invites a reader to key on it.
    """
    if family not in DECK_FAMILIES:
        raise ValueError(f"family must be one of {DECK_FAMILIES}, got {family!r}")
    try:
        if family == ASSEMBLED_DECK:
            return str(balanced_subcase_id(case_id, hand))
        if hand or case_id[-1:] in HANDS:
            return ""
        return str(subcase_id(case_id))
    # refusal: a string that is not a case id has no number in this deck
    except ValueError:
        return ""


#: What a deliverable prints where a case has no number in the family it is
#: quoting -- one em dash, so a blank cell reads as "none", not as "not filled in".
NO_LOAD_ID = "—"


def stated_paragraph(item: object) -> str:
    """The regulation paragraph a result states beside its case id (#498).

    A result that identifies a case states the paragraph of its case
    reference, which the governing table writes from the case's load type for
    the project's certification basis (``GoverningTable.stamp``): every table
    that prints a case id prints the paragraph the case index prints. A result
    with no case reference states its own citation.
    """
    ref = getattr(item, "case_ref", None)
    stated: str = getattr(ref, "far_reference", "") if ref is not None else ""
    own: str = getattr(item, "far_reference", "")
    return stated or own or ""



def case_label(case_ref: object, family: str = COMPONENT_DECK, *, condition: str = "") -> str:
    """One case's display identity: ``"W-03 · LOAD 103 · PHAA · FAR 23.333(b)"``.

    The single formatter for every GUI case label and any prose that names a
    case, so the id, the deck ``LABEL`` (which *is* the id) and the deck
    ``LOAD``/``SUBCASE`` integer are stated together everywhere a human reads
    them -- before this existed the views each built their own string and only
    the case-index CSV carried the number at all.

    ``case_ref`` is anything with ``case_id`` / ``condition`` / ``far_reference``
    (a :class:`~sloads.models.results.CaseRef`); ``condition`` overrides the
    ref's own text for a caller that has a better label to hand. ``family``
    picks which deck's number is quoted -- pass :data:`ASSEMBLED_DECK` on a page
    showing the assembled full-span cases.
    """
    case_id = getattr(case_ref, "case_id", "") or ""
    load = deck_load_id(case_id, family) or NO_LOAD_ID
    parts = [case_id or "(no case id)", f"LOAD {load}"]
    text = condition or getattr(case_ref, "condition", "") or ""
    if text:
        parts.append(text)
    far = getattr(case_ref, "far_reference", "") or ""
    if far:
        parts.append(f"FAR {far}")
    return " · ".join(parts)
