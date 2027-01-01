"""The **load type register**: every analysis case type sloads calculates.

**The register is every case type sloads calculates; the delivered set is a
selection from it** (owner, 2026-12-30). Far more cases are calculated than
are delivered to the stress team, and how the delivered ones are selected may
change. So a load type and its factor hold for a calculated case whether or
not it is delivered, and nothing here may assume that a case is.

Design note 90 (#497). Table 1 of the note: one row per load type, with the
regulation it addresses on each certification basis and the class the
regulation prescribes it in. Every calculated load condition names one load
type (``CaseRef.load_type``) and reads its safety factor from here.

**Part 23 is the baseline** (D-90.8). ``part23 == ""`` is a load type that
exists only for Part 25 (printed ``N/A``); ``part25 == ""`` is one with no
Part 25 paragraph assigned yet (printed as a dash), which still runs on a
Part 25 project under its Part 23 paragraph. A Part 25 paragraph is entered
only from rule text captured in ``reference/``, never worked out from the
Part 23 number.

**One factor per load type.** Where the two parts would prescribe different
factors, they are two load types. A derived condition is a load type of its
own, one per parent type (D-90.6), so no factor is inherited at run time; a
power-on twin and a substitute are their parent's type (D-90.5).

Sources of the paragraphs: [MCMASTER-1996] Ch. 9 p. 69 for the wing search;
its Appendix A SELECT, FLAPLOAD and LANDLOAD listings for the tail, flap and
ground cases; [DOT-FAA-AR-96-46] section 22.2.1 for 23.367;
``reference/14CFR_Part25_engine_torque.md`` and
``reference/14CFR_25_367_engine_failure.md`` for the Part 25 rows. Each row's
own source and printed page is its ``source`` (G-90.8). Pages 69, 75 and 126
were read from the PDF, where the extracted text's page mark is garbled.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

from .constants import ULTIMATE_FACTOR
from .power import family_label

__all__ = [
    "AILERON",
    "ENGINE_FAILURE",
    "ENTERED_WING_CASE",
    "FLAP",
    "FLIGHT_POINT",
    "KEYS",
    "LANDING",
    "LIMIT",
    "LOAD_TYPES",
    "ULTIMATE",
    "LoadType",
    "UnknownLoadType",
    "flight_point",
    "get",
    "induced_roll",
    "of_label",
]

#: The two classes a regulation prescribes a load in (14 CFR 23.303 / 25.303).
#: The same strings as ``safety_factors.LoadClass``, which reads this module
#: from step 2 of the note onward.
LIMIT = "LIMIT"
ULTIMATE = "ULTIMATE"

#: The component of a V-n matrix point, which is no structural component's case.
FLIGHT_POINT = "flight_point"


class UnknownLoadType(Exception):
    """A case names a load type the register does not hold (P1 rule 9).

    Not a ``KeyError``: handlers that read a ``KeyError`` or a ``ValueError`` as
    "inputs absent" would then skip a case that has no factor (#499)."""


@dataclass(frozen=True)
class LoadType:
    """One analysis case type: a row of design note 90's table 1."""

    key: str
    component: str
    part23: str
    part25: str = ""
    load_class: str = LIMIT
    #: The factor the regulation requires on this load type: 1.5 on a limit
    #: load (14 CFR 23.303 / 25.303), 1.0 where the paragraph prescribes the
    #: load as ultimate. A 25.302 failure case states its own (D-90.10).
    factor: float = ULTIMATE_FACTOR
    #: The regulation section group, for reading and for the coverage table.
    #: It decides nothing (note 90 Q6).
    group: str = "flight"
    #: False for a row no module produces a case for (D-90.9).
    computed: bool = True
    #: Where the row's paragraph and class are read from (P1 rule 8, G-90.8):
    #: a register key with its printed page, a captured file under
    #: ``reference/``, or the design note that added a case no source prints.
    source: str = ""


def _rows(component: str, group: str, source: str,
          *rows: Tuple[str, str]) -> Tuple[LoadType, ...]:
    return tuple(LoadType(key, component, part23, group=group, source=source)
                 for key, part23 in rows)


_REF1 = "[MCMASTER-1996] "
_P25_367 = "reference/14CFR_25_367_engine_failure.md"
_P25_ENGINE = "reference/14CFR_Part25_engine_torque.md"


_WING = _rows(
    "wing", "flight", _REF1 + "Ch. 9 p. 69",
    ("PHAA", "23.333(b)(1)"), ("PLAA", "23.333(b)(1)"),
    # PMAA and NMAA name the manoeuvre and the gust paragraph, because the
    # pick may be either (D-90.7); kept as built (owner, 2026-12-30, #499).
    ("PMAA", "23.333(b)(1) / 23.333(c)(1)(i)"),
    ("NMAA", "23.333(b)(2) / 23.333(c)(1)(i)"),
    ("TORS", "23.349(b)"),
) + _rows(
    "wing", "flight", _REF1 + "Ch. 12 p. 91; design note 52",
    ("ACRL", "23.349(a)(2)"),
) + _rows(
    "wing", "flight", _REF1 + "Ch. 9 p. 69; design note 62 D-62.3",
    ("NLAA", "23.333(b)(2) / 23.333(c)(1)(i)"),
) + _rows(
    # p. 59 quotes 23.333(b) with its reference to 23.337, and 23.341.
    "wing", "flight", _REF1 + "p. 59; design note 62 D-62.3",
    ("NHAA", "23.333(b) / 23.337(b)"),
    ("PNZ", "23.337(a) / 23.341"), ("NNZ", "23.337(b) / 23.341"),
) + _rows(
    # p. 60: the flight envelope of 23.345 for take-off, approach and landing.
    "wing", "flight", _REF1 + "p. 60; design note 89 D-89.5",
    ("FDUP", "23.345(a)"), ("FDDN", "23.345(a)"),
    ("FDTN", "23.345(a)"), ("FDAF", "23.345(a)"),
)

#: A wing case a caller states under a name the selection does not use
#: (``case_ids.WING_BAND_EXTRA``), handed to the wing builds as ``cases``: the Appendix A gates and every
#: case of an assessment set (``sloads.assessment``). A
#: project cannot enter one since v91 (design note 92 D-92.7). Not in note 90's
#: §3 table: found at build.
ENTERED_WING_CASE = "ENTERED WING CASE"

_WING_OTHER = _rows("wing", "general", "design note 90, ruled at build",
                    (ENTERED_WING_CASE, "23.301(b)"))

#: Module label -> load type, for the modules whose own labels are prose.
AILERON: Dict[str, str] = {"down aileron": "AILERON DOWN", "up aileron": "AILERON UP"}
FLAP: Dict[str, str] = {
    "flap 23.345(a)": "FLAP CRITICAL",
    "flap gust-combined": "FLAP GUST",
    "flap slipstream 23.457(b)": "FLAP SLIPSTREAM",
}
LANDING: Dict[str, str] = {
    "3-wheel level landing": "LEVEL 3-WHEEL",
    "2-wheel level landing (nose clear)": "LEVEL 2-WHEEL",
    "tail-down landing": "TAIL-DOWN",
    "one-wheel landing": "ONE-WHEEL",
    "braked roll (nose down)": "BRAKED ROLL NOSE DOWN",
    "braked roll (nose clear)": "BRAKED ROLL NOSE CLEAR",
    "side load": "SIDE LOAD",
    "supplementary nose-wheel": "NOSE WHEEL",
}

_CONTROL = _rows(
    "wing", "control_system", _REF1 + "p. 105",
    ("AILERON DOWN", "23.455"), ("AILERON UP", "23.455"),
) + _rows(
    "wing", "flight", _REF1 + "Ch. 17 p. 109",
    ("FLAP CRITICAL", "23.345(a)"), ("FLAP GUST", "23.345"),
    ("FLAP SLIPSTREAM", "23.457(b)"),
) + _rows("tab", "control_system", _REF1 + "Ch. 18 p. 113", ("TAB", "23.409"))
# TAB's component is "tab", not the H-tail of design note 90 section 3: a tab is
# on any surface (owner, 2026-12-30, #499).

_FUSELAGE = _rows(
    "fuselage", "general", _REF1 + "p. 78",
    ("MAX DOWN LOAD ON WING", "23.301"), ("GREATEST NZ", "23.301"),
) + _rows(
    "fuselage", "flight", _REF1 + "p. 78",
    ("AFT DOWN BENDING", "23.331"), ("AFT UP BENDING", "23.331"),
)

_HTAIL = _rows(
    "htail", "control_system", _REF1 + "p. 71",
    ("BAL UP RETRACTED", "23.421"), ("BAL DN RETRACTED", "23.421"),
    ("BAL UP EXTENDED", "23.421"), ("BAL DN EXTENDED", "23.421"),
) + _rows(
    "htail", "control_system", _REF1 + "pp. 73-74",
    ("UNCHECKED MAN DN", "23.423(a)(1)"), ("UNCHECKED MAN UP", "23.423(a)(2)"),
    ("CHECKED MAN DN", "23.423(b)"), ("CHECKED MAN UP", "23.423(b)"),
) + _rows(
    "htail", "control_system", _REF1 + "p. 75",
    ("GUST UP RETRACTED", "23.425(a)(1)"), ("GUST DN RETRACTED", "23.425(a)(1)"),
) + _rows(
    "htail", "control_system", _REF1 + "p. 76",
    ("GUST UP EXTENDED", "23.425(a)(2)"), ("GUST DN EXTENDED", "23.425(a)(2)"),
    ("UNSYMMETRICAL", "23.427(a)"),
)

#: The engine-failure fin types by what the case is, not by its speed label.
#: ``LOW SPEED`` is the shared low end of both ranges, the entered VMC or VS
#: (the note's §3 calls it VS); ``ENTERED SPEED`` is a speed the user listed.
ENGINE_FAILURE: Dict[str, str] = {
    "mechanical": "ENGINE FAILURE VC",
    "fuel": "ENGINE FAILURE VD",
    "low": "ENGINE FAILURE LOW SPEED",
    "entered": "ENGINE FAILURE ENTERED SPEED",
}

_VTAIL = _rows(
    "vtail", "control_system", _REF1 + "p. 77",
    ("SUDDEN RUDDER", "23.441(a)(1)"), ("YAW TO SIDESLIP", "23.441(a)(2)"),
    ("YAW 15 NEUTRAL", "23.441(a)(3)"), ("SIDE GUST", "23.443(c)"),
) + _rows(
    "vtail", "control_system", _REF1 + "p. 76; design note 51 D-51.2a",
    ("HTAIL UNSYM", "23.427(c)"),
) + (
    LoadType("ENGINE FAILURE VD", "vtail", "23.367(a)(1)", "25.367(a)(1)",
             source=_REF1 + "Ch. 11 p. 87; " + _P25_367),
    LoadType("ENGINE FAILURE LOW SPEED", "vtail", "23.367", "25.367",
             source=_REF1 + "Ch. 11 p. 87; " + _P25_367),
    LoadType("ENGINE FAILURE ENTERED SPEED", "vtail", "23.367", "25.367",
             source=_REF1 + "Ch. 11 p. 87; " + _P25_367),
    LoadType("ENGINE FAILURE VC", "vtail", "23.367(a)(2)", "25.367(a)(2)",
             load_class=ULTIMATE, factor=1.0, group="engine_ultimate",
             source=_REF1 + "Ch. 11 p. 87; [DOT-FAA-AR-96-46] section 22.2.1 pp. 22-1 to 22-2; "
             + _P25_367),
)

#: The label prefix of a T-tail load carried from a fin condition (note 51).
_INDUCED = "INDUCED ROLL — "


def induced_roll(vtail_load_type: str) -> str:
    """The h-tail load type carrying ``vtail_load_type``'s induced roll."""
    return _INDUCED + vtail_load_type


#: One induced-roll type per fin type (D-90.6): the class is the fin type's,
#: written here once, so nothing is inherited when a case is built.
_INDUCED_ROLL = tuple(
    LoadType(induced_roll(v.key), "htail", "23.427(c)", load_class=v.load_class,
             factor=v.factor,
             source="[AC-23-9] paragraph 5a; design note 51 D-51.12; " + _REF1 + "p. 76",
             group=v.group)
    for v in _VTAIL if v.key != "HTAIL UNSYM")

_ENGINE = _rows(
    "engine_mount", "flight", _REF1 + "Ch. 19 p. 117",
    ("TAKEOFF TORQUE", "23.361(a)(1)"), ("MAX CONTINUOUS TORQUE", "23.361(a)(2)"),
    ("PROPELLER MALFUNCTION", "23.361(a)(3)"), ("SUDDEN STOPPAGE", "23.361(b)(1)"),
    # SIDE LOAD ENGINE, not the SIDE LOAD of design note 90 section 3, which is
    # the landing gear's key: a key is unique (owner, 2026-12-30, #499).
    ("SIDE LOAD ENGINE", "23.363"), ("GYROSCOPIC", "23.371(b)"),
) + (
    LoadType("SUDDEN DECELERATION", "engine_mount", "", "25.361(a)(3)(i)",
             source=_P25_ENGINE),
    LoadType("MAXIMUM ACCELERATION", "engine_mount", "", "25.361(a)(3)(ii)",
             source=_P25_ENGINE),
    LoadType("GYROSCOPIC 25", "engine_mount", "", "25.371", source=_P25_ENGINE),
)

_LANDING = _rows(
    "landing_gear", "ground", _REF1 + "Ch. 20 p. 126",
    ("LEVEL 3-WHEEL", "23.479(a)"), ("LEVEL 2-WHEEL", "23.479(a)"),
    ("TAIL-DOWN", "23.481"), ("ONE-WHEEL", "23.483"), ("SIDE LOAD", "23.485"),
) + _rows(
    "landing_gear", "ground", _REF1 + "Ch. 20 p. 127",
    ("BRAKED ROLL NOSE DOWN", "23.493"), ("BRAKED ROLL NOSE CLEAR", "23.493"),
    ("NOSE WHEEL", "23.499"),
)

#: The V-n matrix's own point labels (note 90 Q1). A flight point cites the
#: paragraphs the matrix is built to: the manual describes the envelope's
#: points as a set and assigns no paragraph to each.
# 23.349 is in the list because the roll points are V-n points too; kept as
# built (owner, 2026-12-30, #499).
_VN = "23.333 / 23.337 / 23.341 / 23.345 / 23.349 / 23.421"
_FLIGHT_POINTS = tuple(
    LoadType(key, FLIGHT_POINT, _VN, source=_REF1 + "p. 60") for key in (
        "STALL +N", "STALL -N", "STALL 1G", "STALL -1G",
        "MAN A", "MAN C", "MAN D", "MAN -C", "MAN -D",
        "GUST +C", "GUST -C", "GUST +D", "GUST -D",
        "AC ROLL", "ST ROL A", "ST ROL C", "ST ROL D",
        "BAL A", "BAL C", "BAL D",
        "STALL 1GL", "STALL 2G", "STAL 2/3G", "MAN 2G VF", "MAN 0G VF",
        "GUST VF", "GUST -VF", "BAL VF", "BAL 1.4VSF"))

_NOT_COMPUTED = (
    LoadType("EMERGENCY LANDING", "none", "23.561(b)", load_class=ULTIMATE,
             factor=1.0, group="emergency", computed=False,
             source=_REF1 + "p. 11 (the list of paragraphs); [14CFR-23] 23.561(b)"),
    LoadType("WATER", "none", "23.521", group="water", computed=False,
             source=_REF1 + "p. 11 (the list of paragraphs); [14CFR-23] 23.521"),
)

#: Table 1, in the note's order. **The definitive list** (D-90.1): a module
#: that mints a case of a type not here is refused, and a row no fixture
#: produces must say ``computed=False``.
LOAD_TYPES: Tuple[LoadType, ...] = (
    _WING + _WING_OTHER + _CONTROL + _FUSELAGE + _HTAIL + _INDUCED_ROLL + _VTAIL
    + _ENGINE + _LANDING + _FLIGHT_POINTS + _NOT_COMPUTED)

_BY_KEY: Dict[str, LoadType] = {t.key: t for t in LOAD_TYPES}
#: Every registered key, for a membership test that must not raise.
KEYS = frozenset(_BY_KEY)
if len(_BY_KEY) != len(LOAD_TYPES):  # pragma: no cover -- an import-time defect
    raise ValueError("load type keys are not unique")


def get(key: str) -> LoadType:
    """The register row for ``key``; refused by name when there is none."""
    try:
        return _BY_KEY[key]
    except KeyError:
        raise UnknownLoadType(
            f"load type {key!r} is not in the register (sloads/load_types.py); "
            "every calculated case names a registered load type") from None


def of_label(label: str) -> str:
    """The load type of a selection label that is itself a load type key.

    A power-on twin and a substitute are their parent's type (D-90.5), so both
    suffixes are stripped. Refused by name when what is left is not a key.
    """
    return get(family_label(label)).key


def flight_point(label: str) -> str:
    """The load type of a V-n matrix point, from its manoeuvre label."""
    key = get(family_label(label)).key
    if _BY_KEY[key].component != FLIGHT_POINT:
        raise UnknownLoadType(f"{label!r} is a load type but not a flight point")
    return key
