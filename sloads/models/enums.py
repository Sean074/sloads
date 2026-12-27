"""Enumerations for the project schema (split from models.py at M3-1).

Engine/rotor/weight/mass-item kinds and the empennage-arrangement TailType.
"""

from __future__ import annotations

from enum import Enum


class EngineType(str, Enum):
    RECIPROCATING = "R"
    TURBOPROP = "T"


class EngineLayout(str, Enum):
    """Where the engines sit, constrained to the layouts the suite models.

    The value's leading digit is the engine count, so ``expected_count`` reads it
    directly: one engine on the fuselage nose, or a symmetric pair / two pairs of
    wing-mounted engines. Wing layouts place engines at mirror-symmetric butt
    lines (``+y``/``-y``); the nose engine sits on the centreline (``y = 0``).
    """
    SINGLE_NOSE = "1N"
    TWIN_WING = "2W"
    QUAD_WING = "4W"

    @property
    def expected_count(self) -> int:
        return int(self.value[0])

    @property
    def is_wing_mounted(self) -> bool:
        return self.value.endswith("W")


class RotorType(str, Enum):
    COMPRESSOR = "C"
    TURBINE = "T"


class RotorDirection(str, Enum):
    CLOCKWISE = "CW"          # viewed from rear of engine looking forward
    COUNTERCLOCKWISE = "CC"


class EngineWeightType(str, Enum):
    """Engine family used by WTESTIMA's installed-weight correlation (WTESTIMA.BAS
    lines 230-290): the two-letter codes of the original program."""
    RECIP_4CYCLE = "RF"
    RECIP_2CYCLE = "RT"
    TURBOCHARGED = "TC"
    TURBOPROP = "TP"
    LIQUID_COOLED = "LC"


class MassItemKind(str, Enum):
    """Where a mass item sits in the loading hierarchy of WTONECG/WTENV.

    Mirrors the data-base partition of WTONECG.BAS (empty-weight items, then
    minimum-flight-weight items, then discretionary useful-load items).
    """
    EMPTY = "empty"                  # part of the empty weight
    MINIMUM = "minimum"              # in minimum flight weight, not empty (crew; 23.25(b)(3) fuel where entered)
    DISCRETIONARY = "discretionary"  # optional useful load (passengers, fuel, baggage, ballast)


class MassComponent(str, Enum):
    """Which structural component a mass item is carried by (plan 11 B-2, step B1).

    Orthogonal to :class:`MassItemKind`: ``kind`` says *when* an item is aboard
    (empty / minimum / discretionary — the WTONECG/WTENV loading hierarchy),
    ``component`` says *where its weight is reacted* — which beam carries it, and
    therefore which distributed load set it belongs to.

    This is the partition :mod:`sloads.mass_distribution` needs to turn
    ``weight.items`` into per-component station inertia, so that the fuselage
    beam, the wing spanwise distribution and (later) the CONM2 export all read
    one mass model instead of three.

    **Why it is an explicit field and not inferred from geometry.** Plan 11 §3.1
    proposed defaulting it from ``(x, y, z)``. Measured 2026-08-08: *every* mass
    item in *every* shipped fixture has ``y = 0`` — the entries are lumped
    airplane totals on the centreline (``"Engines (2)"``, ``"Nacelles (2)"``), a
    correct convention for CG and inertia about the airplane axis, but one that
    carries no side information at all. Inference on ``(x, y, z)`` would tag the
    whole database ``FUSELAGE``. :func:`sloads.mass_distribution.infer_component`
    survives as a documented, deliberately conservative fallback for a file that
    predates the field; every shipped fixture carries explicit tags.
    """
    WING = "wing"          # outboard wing panel + anything hung on it (engine, nacelle, wing fuel)
    FUSELAGE = "fuselage"  # the Ch 15 longitudinal beam: structure, payload, systems, body fuel
    HTAIL = "htail"        # horizontal tail
    VTAIL = "vtail"        # vertical tail


class GearLeg(str, Enum):
    """Which landing-gear leg a weight-database row belongs to (#384).

    The gear report's free body (G-12a) needs each leg's own mass. It was a
    typed number on the Geometry page with no link to the rows that carry the
    same mass, and the fixtures drifted: the ATR fixture typed 525 lb a leg
    beside a 1,250 lb main-gear row, ``baron_58`` typed both legs' 150 lb as
    one. A typed tag rather than a name match (note 63 OV-1): ``MAIN`` rows
    are the pair -- a single centreline row or a left/right pair -- and a leg
    is half their total; ``NOSE`` rows are the one leg. The typed leg weight
    becomes the override of that derivation (``gear_loads.leg_weight``).
    """
    MAIN = "main"
    NOSE = "nose"


class WingCarriage(str, Enum):
    """How a member carries a mass row (design note 63 D-63.3, design note 86 D-86.6).

    On a **fuselage** row ``PANEL`` spreads it along the body outline
    (:mod:`sloads.fuselage_panel`): the shell, tagged by hand. On a **tail** row
    ``POINT`` keeps it at its own CG. On the **wing**:

    ``PANEL`` mass is spread along the span by WINGINER's tapered area density
    -- the outboard structure itself. ``POINT`` mass is a WINGINER concentrated
    mass at the part's own ``x``/``y``/``z`` (Ref 1 Ch 13, WINGINER.BAS
    1180-1270): an engine, a nacelle, a gear leg, a tank.

    A blank carriage is the component's own rule
    (:func:`sloads.mass_distribution.carriage_of`): spread on the wing and tail, a
    point on the fuselage.

    A typed tag rather than a butt-line heuristic: the taper cannot tell an
    engine from a spar by inspection (the ATR fixture carried "Engines (2)" as
    one row at the centreline). The v67 migration stamped every off-centreline
    WING row ``POINT`` once, for rows that already existed; every row since is
    typed on entry.
    """
    PANEL = "panel"
    POINT = "point"


class VdBasis(str, Enum):
    """Which regulatory route sets the design dive speed VD (F25-2).

    14 CFR 25.335(b) offers the two **disjunctively** ("VD must be selected so
    that VC/MC is not greater than 0.8 VD/MD, **or** so that the minimum speed
    margin ... is the greater of ..."); 23.335(b)(4) has the same structure. The
    speed-ratio floor ``VD >= 1.25*VC`` *is* the ``VC <= 0.8*VD`` ratio written
    the other way round, so the two members below are the regulation's two
    routes, not a house convention.

    ``MACH_MARGIN`` is available on the **Part 25 basis only** (design note 80
    D-80.8; it was category C's until #441): Part 25 requires category C, so the
    Appendix-A-oracle-locked FAR 23 path stays provably untouched. See
    ``reference/14CFR_25_335_design_airspeeds.md`` and
    ``reference/14CFR_MC_MD_speed_margin.md``.
    """
    SPEED_RATIO = "speed_ratio"    # VD >= 1.25*VC   (25.335(b) first route; the default)
    MACH_MARGIN = "mach_margin"    # MD >= MC + margin (25.335(b)(2) / 23.335(b)(4)(iii))


class CertificationBasis(str, Enum):
    """The certification basis a project's loads are built on (design note 80 D-80.1).

    A separate axis from the category (D-80.3): N, U and A are Part 23
    categories, and C is "chosen load factors, no 23.337 cap" on either basis.
    Read through ``Project.is_part25`` only (D-80.5); no module compares the raw
    field (guard G-80.3). Part 25 selects the Part 25 rows of
    :data:`sloads.basis.PART25_ROWS`; every other load is the Part 23 method.
    """
    PART23 = "part23"
    PART25 = "part25"


class TailType(str, Enum):
    """Empennage arrangement -- a **structural** classification (note 44 OR-134).

    It was a layout-sketch distinction until the oracle report began to read it.
    It is not one now, and the change is recorded here rather than left to be
    discovered: this field decides which load path the analysis models, and
    therefore whether a deliverable is printed at all.

    Consumers, each of which reads it through an owner in
    :mod:`sloads.tail_geometry` and never off the field directly:

    * ``configuration.tail_planform`` places the two surfaces relative to each
      other for the Configuration & Layout three-view;
    * ``tail_span`` transfers the horizontal tail's load onto the fin tip on a
      ``T_TAIL`` (plan 09 T7, ``is_t_tail``): the symmetric balancing set, the
      AC 23-9 induced rolling moment, and the 23.427(a) case as the fin
      condition ``HTAIL UNSYM`` (design note 51 §9); the balanced deck applies
      the induced moment at the fin tip;
    * the oracle report **withholds the vertical tail's spanwise loads** on a
      ``V_TAIL`` or a ``CRUCIFORM`` (OR-133, ``is_conventional_tail`` and
      ``is_t_tail``): there the vertical tail is additionally the supporting
      structure of the horizontal tail in the sense of 14 CFR 23.427(a), and
      none of that load path is carried. A ``T_TAIL`` carries it, and publishes
      (design note 51 D-51.11).

    SSOT row: ``CONVENTIONS.md`` section 7."""
    CONVENTIONAL = "conventional"
    T_TAIL = "t_tail"
    V_TAIL = "v_tail"
    CRUCIFORM = "cruciform"


class AnalysisKind(str, Enum):
    """Which analysis a weight/CG case is run for (decision G-3).

    One user-owned case list, each case tagged with the analyses it feeds, rather
    than one hard-coded list per analysis. Deliberately a **set** on ``CgCase`` so
    kinds can be added later (taxi, towing, jacking, gust-on-ground) without
    another schema fight; an empty set is an entry error, not a state (G-3c)."""
    FLIGHT = "flight"      # the V-n envelope, the balancing tail loads, SELECT
    GROUND = "ground"      # the landing / ground-handling families (23.471-23.511)


class GroundCaseRole(str, Enum):
    """The role a ``GROUND`` case plays in LANDLOAD's three-loading contract (G-3a).

    LANDLOAD indexes its three loadings **positionally** (``wl[19] = wcg[0]*wr``)
    and is oracle-locked to Appendix A p230, so the order is a contract, not a
    convention. Before G-3a it was recovered by matching names against
    ``validation.LANDING_CG_NAMES`` with a fall back to entry order -- a renamed
    case silently reordered the reaction table. The role makes it a field.

    Any further ``GROUND``-tagged case (a ramp loading, a second fuel state)
    carries no role: it is assembled and distributed but never fed to LANDLOAD, so
    the tag is free to grow while the oracle-locked module keeps its exact three."""
    AFT_MAX_LANDING = "aft_max_landing"
    FWD_MAX_LANDING = "fwd_max_landing"
    FWD_LIGHT = "fwd_light"


#: LANDLOAD's three roles, in the order ``landing_reactions`` consumes them.
GROUND_CASE_ROLE_ORDER = (
    GroundCaseRole.AFT_MAX_LANDING,
    GroundCaseRole.FWD_MAX_LANDING,
    GroundCaseRole.FWD_LIGHT,
)


class GearCarrier(str, Enum):
    """Which structure carries a landing-gear leg's reaction (decision G-2).

    Body-carried and wing-carried gear are different **load paths**, not different
    labels: a wing-carried reaction relieves or reverses inboard wing bending and
    only reaches the fuselage through the carry-through, so applying it to the
    body beam over-loads the fuselage *and* hides a real wing sizing case. There
    is deliberately **no default** -- a project that exports ground cases without
    it raises, the same refuse-rather-than-fall-back habit
    ``control_load_mode = "discrete"`` follows without hinge geometry."""
    BODY = "body"
    WING = "wing"


__all__ = [
    "GROUND_CASE_ROLE_ORDER",
    "AnalysisKind",
    "CertificationBasis",
    "EngineLayout",
    "EngineType",
    "EngineWeightType",
    "GearCarrier",
    "GearLeg",
    "GroundCaseRole",
    "MassComponent",
    "MassItemKind",
    "RotorDirection",
    "RotorType",
    "TailType",
    "VdBasis",
    "WingCarriage",
]
