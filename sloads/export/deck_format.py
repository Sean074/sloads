"""Deck-writing primitives shared by every bulk-data writer in this package.

One owner for *how a card is written* — number format, dust snapping, ``$``
comment wrapping, the ``$``-block stamp, and the placeholder section properties
a determinate stick model needs to be solvable. It also owns the load-output
contract's *statements* — the basis sentence, the ``-ULT`` marker, the per-case
factor and the solver unit set — which note 56 D-56.1 brought here when
``sbeam_bridge`` was dissolved.

**Why it is its own module (CH-4, #15).** These helpers were private names in
``sbeam_bridge``, and five sibling writers — ``mass_cards``, ``balanced_deck``,
``lra_model``, ``lra_import``, ``roundtrip`` — reached across the package to
import them through the underscore. A private imported from another module is
not private; it is an undeclared API whose every rename is a silent breakage.
They are public here, under the names the card writers actually mean, so there
is one import path and one place a format rule changes.

Every name is byte-critical: :func:`fmt`, :func:`fmt3` and :func:`snap_zero`
each exist because a printed deck differed across platforms for a load that did
not (see their docstrings and ``tests/test_platform_stability.py``).
"""

from __future__ import annotations

import math
import textwrap
from typing import List, Sequence, Tuple, Union

from ..constants import ULTIMATE_FACTOR
from ..models import (
    BalancedCaseResult,
    BodyLoadResult,
    ControlSurfaceLoadResult,
    TailChordResult,
    TailSpanResult,
    WingLoadResult,
)
from ..safety_factors import factor_paragraph
from ..units import (
    Channel,
    DeliverableUnits,
    NonFiniteValue,
    UnitSystem,
    canonical,
    deliverable_units,
)
from .bands import band

# --------------------------------------------------------------------------- #
# Number formatting
# --------------------------------------------------------------------------- #

# Loads below this magnitude are treated as zero and not emitted (matches
# sbeam/results/load_export.py).
CARD_TOL = 1e-9


def fmt(val: float) -> str:
    """Format a load/coordinate component in NASTRAN 6-digit scientific style.

    Canonicalised first: seven printed digits is finer than a computed load is
    reproducible across platforms, and a value on the tie of its seventh digit
    prints two ways for one load. :func:`sloads.units.canonical` is the owner of
    that rule for every channel -- see it for the two cases that earned it.

    A non-finite component **refuses by name** instead of printing: ``%E`` of a
    NaN is the string ``NAN``, so without this the solver channel was the one
    delivered channel that would ship the upstream defect
    :class:`~sloads.units.NonFiniteValue` exists to stop (#316 class --
    ``format_value`` guards every human/CSV cell, and the ``.bdf`` writers all
    format through here, so this is the deck's single choke point).
    """
    if not math.isfinite(val):
        raise NonFiniteValue(f"a bulk-data card component is {val!r}")
    return f"{canonical(val):.6E}"  # note 65 exempt: solver channel


def fmt3(x: float, y: float, z: float) -> str:
    """The three components of one FORCE/MOMENT card, **dust snapped to zero**.

    A component that is zero by construction -- ``Fy`` of a symmetric case, the
    off-axis terms of a transferred couple -- lands on ~1e-14 of cancellation
    residue after the coordinate transfers, and :func:`fmt` would print that
    residue to seven significant digits: ``6.101335E-15`` on one machine,
    ``1.987480E-14`` on another. Every digit of it is libm/FMA/reassociation
    noise, so the byte differs across platforms and Python versions while the
    load does not (the same failure class :func:`snap_zero` fixed for the stated
    totals; this is the per-component form, found on the LRA deck's cards in CI).

    The floor is the card's own scale (:data:`CARD_TOL` relative to its largest
    component, or absolute for an all-tiny card), so a real small component on a
    light airplane is never masked -- and a card whose components are *all* under
    the emitter's threshold is not emitted at all, as before.

    Refused **before** the snap: an infinite component is also the card's scale,
    so ``snap_zero`` would floor every component against it and the card would
    print all zeros -- the one way :func:`fmt`'s own guard could be reached too
    late (a NaN passes through, every comparison with it being false).
    """
    for v in (x, y, z):
        if not math.isfinite(v):
            raise NonFiniteValue(f"a bulk-data card component is {v!r}")
    scale = max(abs(x), abs(y), abs(z), 1.0)
    return ", ".join(fmt(snap_zero(v, scale)) for v in (x, y, z))


def snap_zero(value: float, scale: float) -> float:
    """A quantity that is zero **by construction** renders as an unsigned zero.

    The fuselage set closes exactly in exact arithmetic -- ``sum(Fz) == 0`` and
    the terminal ``Myy == 0`` are the equilibrium the deck claims -- but in
    floating point the sum lands on ~1e-11 of accumulated cancellation dust. Its
    magnitude is irrelevant at any printed precision; its **sign is not
    reproducible across platforms** (x86 vs ARM, different libm/FMA builds
    reassociate the upstream arithmetic), so ``f"{total:.2f}"`` prints ``0.00``
    on one machine and ``-0.00`` on another. That is a byte difference in a
    deliverable, and it is what failed the Imperial digest baseline in CI
    (``sbeam/body_cards``) while the same commit passed locally.

    Cards already have this rule -- nothing under :data:`CARD_TOL` is emitted at
    all. This gives the *stated totals* the same one, relative to the set's own
    scale so it cannot mask a real residual on a heavy airplane: a genuine
    imbalance is orders above ``1e-9 x`` the largest load in the same column.
    """
    return 0.0 if abs(value) <= CARD_TOL * max(abs(scale), 1.0) else value


def sf_str(sf: float) -> str:
    """``SF`` as it appears on a deliverable: ``1.0``/``1.5``/``1.25`` — always
    with a decimal point (``SF=1`` reads poorly on an engineering document,
    M4-16)."""
    s = f"{sf:g}"  # note 65 exempt: solver channel
    return s if "." in s else f"{sf:.1f}"  # note 65 exempt: solver channel


# --------------------------------------------------------------------------- #
# ``$`` comment channel
# --------------------------------------------------------------------------- #


#: The executive control of every deck the suite writes. MSC inserts a missing
#: ``CEND`` itself (QRG 2024.1 p. 116); pyNastran does not, and without one it
#: finds no subcases (note 81 D-81.6).
EXECUTIVE_CONTROL = ("SOL 101", "CEND")

#: The width of a case-control line (QRG 2024.1 p. 177).
CASE_CONTROL_WIDTH = 72


#: The non-ASCII characters sloads' own wording puts in a sentence, spelled in
#: ASCII for a deck (#529 item 5). A bulk-data reader is not obliged to read
#: anything else, and a Fortran-era one reads a multi-byte character as two or
#: three columns.
_ASCII_FOLD = {
    "\u2014": "--", "\u2013": "-", "\u2212": "-", "\u00b1": "+/-",
    "\u00b6": "para ", "\u00a7": "sec ", "\u00b7": ".", "\u00d7": "x",
    "\u00b0": " deg", "\u2264": "<=", "\u2265": ">=", "\u2248": "~",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2026": "...", "\u00b2": "^2", "\u00b3": "^3", "\u00b5": "u",
    "\u03bc": "u", "\u00a0": " ",
}


def deck_ascii(text: str) -> str:
    """``text`` in ASCII, the one fold every deck line goes through (#529 item 5).

    The table above first, then a compatibility decomposition with the accents
    dropped (an entered name such as ``"Müller"`` reads ``"Muller"``). A
    character neither spells is left as it is, and the deck guard
    (``test_deck_text::test_every_deck_line_is_ascii``) names it.
    """
    if text.isascii():
        return text
    import unicodedata

    folded = "".join(_ASCII_FOLD.get(ch, ch) for ch in text)
    return "".join(ch for ch in unicodedata.normalize("NFKD", folded)
                   if ch.isascii() or not unicodedata.combining(ch))


def dollar_lines(text: str, *, initial_indent: str = "",
                 subsequent_indent: str = "") -> List[str]:
    """``text`` as ``$`` lines wrapped at 70, folded to ASCII first so the fold
    cannot push a wrapped line past 72 columns (#529 item 5)."""
    return [f"$ {ln}" for ln in textwrap.wrap(
        deck_ascii(text), width=70, initial_indent=initial_indent,
        subsequent_indent=subsequent_indent)]


def case_text(command: str, text: str) -> str:
    """A ``TITLE``/``LABEL`` line under a ``SUBCASE``, held to 72 columns.

    Cut, never wrapped: a case-control line is continued by a trailing comma, so
    one that the cut leaves at the end is dropped with the spaces around it. The
    full text is in the deck's ``$`` case map (note 81 D-81.6). A title that is
    built to fit (:func:`case_title`) is never cut.
    """
    return f"  {command} = {deck_ascii(text)}"[:CASE_CONTROL_WIDTH].rstrip(" ,")


def case_title(head: str, body: str, tail: str) -> str:
    """A ``TITLE`` line that keeps ``head`` and ``tail`` whole (#529 item 5).

    ``head`` is the case's identity (its id and hand), ``tail`` its numbers (the
    Nz and the mass/CG case): a cut there dropped the hand and left a weight cut
    mid-number. ``body`` -- the condition's name, which the ``$`` case map holds
    in full -- is shortened to fit, at a word where one is near, and the line is
    cut by column only if the head and tail alone do not fit.
    """
    prefix = "  TITLE = "
    head, body, tail = deck_ascii(head), deck_ascii(body), deck_ascii(tail)
    room = CASE_CONTROL_WIDTH - len(prefix) - len(head) - len(tail) - 2
    if len(body) > room:
        if room < 3:
            body = ""
        else:
            cut = body[:room - 2]
            space = cut.rfind(" ")
            if space > 0 and space >= len(cut) - 8:    # a word end near the cut
                cut = cut[:space]
            body = cut.rstrip(" ,-") + ".."
    text = " ".join(part for part in (head, body, tail) if part)
    return case_text("TITLE", text)


def subcase_title(case: BalancedCaseResult) -> str:
    """The ``TITLE`` of a balanced case's ``SUBCASE``: id and hand, condition,
    Nz and mass/CG case (#529 item 5) -- one owner for every deck that writes
    a balanced case."""
    from ..case_ids import handed_case_id

    ref = case.case_ref
    head = ref.case_id if ref else ""
    if head and case.hand:
        head = handed_case_id(head, case.hand)
    return case_title(head, case.label, f"(Nz={case.nz:g}, {case.cg})")  # note 65 exempt: solver channel


def comment(text: str) -> List[str]:
    """``text`` as ``$`` comment lines, wrapped inside the 72-column card width.

    Free-field bulk data is 72 columns; ``$ `` costs two of them, so the text
    wraps at 70. Every generated ``$`` sentence goes through here rather than
    being hand-fitted, because the same sentence is wider in SI (the same load in
    newtons carries more digits) -- which is exactly how the wing deck's ``$``
    lines reached ~100 columns unnoticed. Guarded by
    ``test_deck_comments_fit_the_free_field_card_width``.
    """
    return dollar_lines(text)


def feasibility_notes(notes: Sequence[str]) -> List[str]:
    """A case's balance-feasibility flags as ``$ NOTE:`` lines (design note 73
    D-73.9, #521): each flag starts a line of its own, so a reader of the deck
    finds a state that cannot be reached beside the case that carries it.

    The one writer for every deck with a case header. The flags were calculated
    and reached no delivered deck: the header copied two named notes and no other.
    The gyroscopic case's same-airplane-state note rides with them (#529 item 6):
    it names the case that carries the same load set.
    """
    from ..feasibility import FLAG_PREFIX
    from ..modules.balance.engine_cases import SAME_STATE_PREFIX

    lines: List[str] = []
    for note in notes:
        if note.startswith((FLAG_PREFIX, SAME_STATE_PREFIX)):
            lines += dollar_lines(f"NOTE: {note}", subsequent_indent="    ")
    return lines


def stamped(header_comment: str, deck: str) -> str:
    """Prepend a ``$``-comment block to a bulk-data deck (M4-20 step 5).

    Every BDF writer takes a ``header_comment`` for the same reason the CSV
    writers do: a deck forwarded on its own must still state which basis its
    loads are on and which unit set it is in. Until step 5 the Export page built a
    ``bdf_comment_block`` and then never applied it, so the four decks were the
    one channel in the bundle carrying no statement at all.

    ``$`` is a comment to every bulk-data parser, so the block is inert; a blank
    ``header_comment`` returns the deck untouched, which keeps every existing
    caller (and the frozen Imperial comparison) byte-identical.
    """
    if not header_comment:
        return deck
    return header_comment.rstrip("\n") + "\n" + deck


# --------------------------------------------------------------------------- #
# Placeholder section properties for the minimal stick models
# --------------------------------------------------------------------------- #
# Nominal placeholder structural properties, quoted in the Imperial inch /
# pound-force set and converted with the rest of the deck. A clamped cantilever
# loaded only at its nodes is statically determinate, so the reaction loads sbeam
# recovers are independent of these values; they exist only to make the deck
# solvable. They are converted anyway because a deck that mixes an Imperial
# modulus with millimetre GRIDs is wrong on its face -- someone will read it, or
# swap in a real section, long before anyone re-derives that the reactions do not
# depend on it.
MAT1_E = 1.0e7      # psi (aluminium-ish placeholder)
MAT1_NU = 0.33      # dimensionless
PBAR_A = 1.0        # in^2
PBAR_I = 1.0        # in^4 (I1 = I2)
PBAR_J = 1.0        # in^4


# --------------------------------------------------------------------------- #
# The load-output contract: solver unit set, column label, per-case factor
# --------------------------------------------------------------------------- #
# Promoted here from ``sbeam_bridge`` with note 56 D-56.1, for the reason this
# module's docstring already gives for the format helpers: they were private
# names that siblings reached across the package to import through the
# underscore. ``_units`` had gone further and drifted into **four identical
# copies** -- ``sbeam_bridge``, ``balanced_deck``, ``roundtrip`` and
# ``lra_model`` -- each re-deciding which unit set a deck may use.
#
# D-56.1 dissolved ``sbeam_bridge`` and sent its report half to ``report/applied.py``, so
# a helper both halves need must have one owner or it becomes a fifth copy.
# The authority for *which* factor a case carries is still
# :mod:`sloads.safety_factors` (M4-8 / G-11); these only render what it decides.


#: SID of the constraint set every deck that carries one emits. A different
#: NASTRAN namespace from ``LOAD``, so the collision is only apparent -- it is
#: registered in :mod:`sloads.export.bands` so nothing quietly allocates a load
#: set at 1.
#:
#: It lived in ``roundtrip`` until note 56 D-56.8, which is backwards: the
#: harness held the constant and the two **writers** each spelled ``1`` into an
#: f-string. With the wrapper retired the constant moved to the card-primitive
#: owner and both writers read it, so the registry's declared owner is the code
#: that actually allocates the id.
SPC_SID = band("spc").start


def orientation_vector(a: Tuple[float, float, float],
                       b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """A ``CBAR`` orientation vector not parallel to the element axis.

    Tried in ``z, y, x`` order so a beam line along ``x`` (a fuselage, an
    h-tail chord run) and a wing-ward element both keep the ``(0, 0, 1)``
    convention, and only a genuinely vertical element -- a fin chain -- takes
    another.

    It lived in ``roundtrip`` until note 56 D-56.8, because the round-trip
    wrapper was the first writer that needed one. The wrapper is gone and
    :mod:`sloads.export.lra_model` is the only writer left, so the rule sits
    with the other card primitives rather than being imported privately out of
    a test harness.
    """
    ax, ay, az = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    norm = (ax * ax + ay * ay + az * az) ** 0.5
    if norm == 0.0:
        raise ValueError("zero-length element: two GRIDs share a location")
    ux, uy, uz = ax / norm, ay / norm, az / norm
    for v in ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)):
        cross = (uy * v[2] - uz * v[1], uz * v[0] - ux * v[2], ux * v[1] - uy * v[0])
        if max(abs(c) for c in cross) > 1e-6:
            return v
    raise AssertionError("no orientation vector is independent of the axis")


def solver_units(system: UnitSystem) -> DeliverableUnits:
    """The **solver** unit set for ``system`` -- the only one a deck may use (D-19).

    Resolved per writer rather than passed around as a bare factor, so a caller
    cannot hand one file a different set from the file beside it: the writer's
    parameter is a *system*, and which units that means for a deck is decided
    here, once.
    """
    return deliverable_units(system, Channel.SOLVER)


def load_label(label: str, ultimate: bool = False) -> str:
    """The unit label for a load column in an export CSV.

    LIMIT is the project's only basis (note 49 OR-116) and every export file
    states it in the comment stamp, so a load column normally carries its plain
    unit and the row's ``SF`` cell states the factor that was not applied.

    ``ultimate`` is the table's **shared** class from
    :func:`sloads.safety_factors.shared_ultimate`: true only when every case in
    the file is of a load type the regulation prescribes as ULTIMATE
    (23.367(a)(2), 23.561(b)). Such a file keeps the marker on its header; a
    mixed file's header stays plain and states the rule in its stamp (OR-118a).
    The class is the load type's, never read off the factor's value (#516).
    """
    return ult_label(label) if ultimate else label


def ult_label(label: str) -> str:
    """``label`` with the already-ultimate marker (note 49 OR-118)."""
    return f"{label}-ULT"


# Every exported force / moment / pressure magnitude is the calc's LIMIT value,
# unscaled (note 49 OR-116). The *case's* factor (``result.safety_factor``;
# 14 CFR 23.303 -> 1.5 by default, 1.0 for a case whose values are already
# ultimate) is stated beside the cards, never multiplied into them.
# ``SUITE_SF`` is the suite default constant (kept for the closure tests, which
# read it); :func:`case_sf` reads each result's own field directly (M4-13/M4-16).
SUITE_SF = ULTIMATE_FACTOR


def case_sf(result: Union[WingLoadResult, BodyLoadResult, TailChordResult,
                          TailSpanResult, ControlSurfaceLoadResult]) -> float:
    """The limit->ultimate factor to scale ``result``'s loads by (defect M4-7).

    Read off the result so each exported load set carries its own case's factor,
    rather than a flat suite-wide constant that would double-factor a case already
    at ultimate (``safety_factor = 1.0``). Every producer mints the field
    (M4-13), so the attribute is read directly — no ``getattr`` fallback that
    would mask an attribute rename (M4-16)."""
    return result.safety_factor


def basis_sentence(sf: float, *, part25: bool, ultimate: bool,
                   edited: bool = False) -> str:
    """The per-subcase basis line every deck carries (note 49 OR-117).

    The deck is read by a program, so the factor it does not apply is stated
    where a person opening the file cannot miss it. ``ultimate`` is the case's
    load class (:func:`sloads.safety_factors.is_ultimate`), never a test of
    ``sf`` (#516): a case the regulation prescribes as ultimate says so
    (OR-118), whatever factor is stated against it. The paragraph cited is the
    one of the project's certification basis (#511).

    ``edited`` is whether the case's load type holds an entered factor
    (:func:`sloads.safety_factors.is_edited`, #528). An entered factor is
    stated as entered and is never attributed to the regulation; on an
    ultimate load nothing is said about applying it, because the regulation
    prescribes none and what the entered one means is the project's.
    """
    if ultimate and edited:
        return ("Loads are ULTIMATE as the regulation prescribes them. The "
                f"entered safety factor SF={sf_str(sf)} is NOT applied here.")
    if ultimate:
        return (f"Loads are ALREADY ULTIMATE (SF={sf_str(sf)}) -- apply no further "
                "factor.")
    if edited:
        return (f"Loads are LIMIT. The entered safety factor SF={sf_str(sf)} (an "
                f"edit of the {factor_paragraph(part25)} factor) is NOT applied "
                "here -- apply it in the sizing analysis.")
    return (f"Loads are LIMIT. The {factor_paragraph(part25)} safety factor "
            f"SF={sf_str(sf)} is NOT applied here -- apply it in the sizing "
            f"analysis.")
