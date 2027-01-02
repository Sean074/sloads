"""The one registry of input fields: where each is edited, and where it came from.

Design note 32 decision **OG-14** — *one registry, not two*. Two separate tables
were planned: OG-5's field-**origin** registry (is this field an input of a named
`.BAS` program, or capability sloads added?) and the 2026-08-16 GUI review's
field-**ownership** registry (GR-INPUT-2 / GR-GEOM-2 / GR-GEOM-4: which slice
owns a field, which page edits it, and is this quantity stored twice?). They
share a key — the input field path — and differ only in their value columns, so
they are built once, here.

Six columns, keyed by dotted field path:

    path │ slice │ page │ origin │ quantity │ owner-or-derived-from

``slice`` is derived from the path, never stored. The other four are declared,
and every declaration carries a ``basis`` string citing what settles it — an
origin claim with no citation is exactly the kind of assertion this project does
not accept in the calc layer, and the same rule applies here.

**What this registry is *for*, so its guards stay honest:**

* **G4 — totality.** Every input field reachable from an oracle page carries an
  origin. :func:`schema_paths` walks ``Project`` from its dataclass types (not
  from an example project, whose ``None`` slices would hide fields), so adding a
  field to ``models/inputs.py`` fails the guard until it is classified here.
  That is the point: the classification is a decision, and a new field must not
  inherit one by default.
* **G5 — the reduced input set is real.** With only ``origin=ORIGINAL`` fields
  populated, every oracle-page module still runs and every Appendix A oracle
  still passes. Until that gate exists the "oracle GUI asks less" claim is an
  assertion; :func:`original_paths` is what it runs against.
* **The duplicate-owner class** (the review's five instances, `CLAUDE.md` rule
  4). ``quantity`` names the *physical* quantity a field holds, so two fields
  holding one quantity are visible; ``derived_from`` names the owner for the
  copies. One owner per quantity, and every copy names its sync — two assertions
  over one table, replacing five independent defect reports.

Guard: ``tests/test_field_registry.py``. Consumer: ``scripts/generate_data_dict.py``
takes the per-field editing page from here rather than keeping its own
slice-level override table.
"""

from __future__ import annotations

import copy
import dataclasses
import typing
from enum import Enum
from functools import lru_cache
from typing import Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

from sloads import models as _models
from sloads.derived import refresh_derived
from sloads.models import Project

# --------------------------------------------------------------------------- #
# The schema walk
# --------------------------------------------------------------------------- #
#: `Project` attributes that are **not** input fields, each with the reason.
#: Result slices are computed outputs; the rest are document metadata or a
#: preference, none of which an origin classification is meaningful for.
#:
#: The three result slices are what :func:`reduce_to_oracle_inputs` drops
#: outright (review 2026-08-22 PB-3 -- before that the reduction never looked
#: at them, so a stored ``mass`` carried every gate while the oracle GUI wrote
#: none) and :mod:`sloads.derived` then rebuilds the ones the inputs derive.
RESULT_SLICES: Tuple[str, ...] = ("envelope", "mass", "loads")

NON_INPUT: Dict[str, str] = {
    "envelope": "result slice (WTENV output)",
    "mass": "result slice (WTONECG output; derived from weight.items, sloads.derived)",
    "loads": "result slice (per-module load cases)",
    "schema_version": "set by io.py, never by a user",
    "unit_system": "display preference, not airplane data (D-22)",
    "migration_notes": "transient: what the schema hop chain had to say, never persisted",
    "safety_factors": "governing SF table view, owned by sloads/safety_factors.py",
    "name": "document metadata",
    "engineer": "document metadata",
    "date": "document metadata",
    "revision": "document metadata",
    "checked_by": "document metadata",
    "approved_by": "document metadata",
    "description": "document metadata",
}

#: Marks a list-of-dataclass hop in a path: ``engines[].engine_weight_lb``.
LIST_MARKER = "[]"

#: ``str`` fields that carry a **code**, and the table of codes each accepts
#: (owned by ``models/inputs.py`` beside the field). The oracle form offers
#: these as a choice rather than free text, and every consumer normalises
#: through ``models.normalise_code`` (#63, PB-8). Guarded in
#: ``tests/test_selectors.py``: each path is a registered ``str`` field.
CODED_FIELDS: Dict[str, Mapping[str, str]] = {
    "speeds.category": _models.CATEGORIES,
    "geometry.landing_gear.main_gear.strut": _models.STRUT_TYPES,
    "geometry.landing_gear.nose_gear.strut": _models.STRUT_TYPES,
    "geometry.empennage.htail.stabiliser": _models.STABILISER_TYPES,
    "aero_coeffs.power_cases": _models.POWER_CASE_CHOICES,
    "weight.inertia_basis": _models.INERTIA_BASIS_CHOICES,
}

#: Fixed-vocabulary **row selectors** (#98, C210-46): ``str`` fields on list
#: records that pick which surface a row belongs to, offered as a choice like
#: :data:`CODED_FIELDS` -- but the values are surface *names*, stored lowercase
#: and refused by name by the consumers (``models.inputs.require_surface``),
#: not codes. The vocabularies are owned in ``models/inputs.py`` beside the
#: dataclasses; guarded in ``tests/test_selectors.py``.
ROW_SELECTOR_CHOICES: Dict[str, Tuple[str, ...]] = {
    "tab_loads.tabs[].surface": _models.TAB_SURFACES,
    "tail_mass[].surface": _models.TAIL_SURFACES,
}

#: Fields whose **declared default is a sentinel, not a value** (#98, C210-49):
#: the consumers refuse, assume-with-a-note or leave the free body open on the
#: default rather than compute with it, so "leave it at its default" -- the
#: whole basis of the OG-2/OG-5 reduction -- is not available for them. Each
#: entry cites the consumer that says so. The guard
#: ``tests/test_field_registry.py::test_a_sentinel_default_field_is_always_asked``
#: fails the build if one of these is ever filtered off its oracle page, which
#: is exactly how the gear block shipped hidden: an oracle-built project could
#: not export ground cases and the page did not say so.
SENTINEL_DEFAULTS: Dict[str, str] = {
    "geometry.landing_gear.main_gear.carrier":
        "None = not stated; export/lra_model.py assumes with a note and "
        "validation.py warns gear_carrier_unset (G-2)",
    "geometry.landing_gear.nose_gear.carrier":
        "None = not stated; export/lra_model.py assumes with a note and "
        "validation.py warns gear_carrier_unset (G-2)",
    "geometry.landing_gear.main_gear.attach":
        "(0,0,0) = not entered; export/lra_model.py omits the leg's node -- "
        "no ground case is deliverable (Step 10)",
    "geometry.landing_gear.nose_gear.attach":
        "(0,0,0) = not entered; export/lra_model.py omits the leg's node -- "
        "no ground case is deliverable (Step 10)",
    "geometry.landing_gear.main_gear.weight_lb":
        "0 = derive from the MAIN-tagged weight rows (#384), else not stated: "
        "gear_loads.leg_weight returns None and the report prints the inertia "
        "term blank (G-12a)",
    "geometry.landing_gear.nose_gear.weight_lb":
        "0 = derive from the NOSE-tagged weight rows (#384), else not stated: "
        "gear_loads.leg_weight returns None and the report prints the inertia "
        "term blank (G-12a)",
    "engines[].thrust_line_aft":
        "(0,0,0) = not stated; export/coordinates.engine_thrust_axis assumes "
        "the airplane's forward axis and every deliverable marks it ASSUMED "
        "(design note 53, D-53.3)",
    "engines[].thrust_line_fwd":
        "(0,0,0) = not stated; export/coordinates.engine_thrust_axis assumes "
        "the airplane's forward axis and every deliverable marks it ASSUMED "
        "(design note 53, D-53.3)",
}

#: ``Project`` attributes that are read-through **properties**, not stored
#: slices, mapped to the path their fields actually live at. ``workflow.py``
#: names them in ``requires`` (a step needs the rational h-tail inputs), and
#: ``DATA_DICTIONARY.md`` lists them as slices, so anything reasoning from a
#: slice name to a field path has to resolve them or conclude — wrongly — that
#: the fields are missing. Guarded in ``tests/test_field_registry.py``.
SLICE_ALIASES: Dict[str, str] = {
    "tail_loads": "geometry.empennage.htail",
    "vtail_loads": "geometry.empennage.vtail",
}


def resolve_slice(name: str) -> str:
    """A ``requires``/slice name as a field-path prefix, following aliases."""
    return SLICE_ALIASES.get(name, name)


def paths_under(name: str) -> Set[str]:
    """Registry paths belonging to a slice name (alias-aware)."""
    prefix = resolve_slice(name)
    return {
        e.path for e in REGISTRY
        if e.path == prefix or e.path.startswith(prefix + ".")
        or e.path.startswith(prefix + LIST_MARKER + ".")
    }


def _dataclasses_in(annotation) -> List[type]:
    """Every dataclass reachable through an annotation (unwrapping Optional/List)."""
    found: List[type] = []

    def walk(ann) -> None:
        if dataclasses.is_dataclass(ann) and isinstance(ann, type):
            found.append(ann)
        for arg in typing.get_args(ann):
            walk(arg)

    walk(annotation)
    return found


def _is_list_of(annotation, cls: type, in_list: bool = False) -> bool:
    """True when ``cls`` is reached through a List/Tuple, not held directly.

    Decides whether a path segment gets the ``[]`` marker: ``engines[].prop_cg``
    is one row standing for every engine, while ``speeds.mach_limit.*`` is a
    single nested object.
    """
    if annotation is cls:
        return in_list
    inside = in_list or typing.get_origin(annotation) in (list, tuple)
    return any(_is_list_of(arg, cls, inside) for arg in typing.get_args(annotation))


def _hints(cls: type) -> Dict[str, object]:
    """The resolved annotations of a dataclass, against **its own module**.

    Under ``from __future__ import annotations`` every annotation is a string;
    ``get_type_hints`` evaluates it in the globals of the module that wrote it,
    which is the only namespace guaranteed to hold every name it uses (the
    ``typing`` generics, sibling dataclasses, cross-package imports such as
    ``rigid_body.InertiaTensor``). A hand-built namespace over the ``models``
    package re-exports cannot promise that, and the silent fallback to the raw
    strings that papered over it left `DATA_DICTIONARY.md` with two tables
    (#409). A name that does not resolve is a defect in ``models/``: it raises.
    """
    return typing.get_type_hints(cls)


def _walk(cls: type, prefix: str, stack: Tuple[str, ...]) -> List[str]:
    """Leaf field paths under ``cls``, recursing into nested dataclasses.

    ``stack`` carries the dataclass names already open on this branch, so a
    self-referential model (a section holding sections) terminates at the
    revisit instead of recursing forever; the revisit itself is emitted as a
    leaf, because that is where the user's data stops being distinguishable.
    """
    out: List[str] = []
    hints = _hints(cls)
    for field in dataclasses.fields(cls):
        annotation = hints.get(field.name, field.type)
        path = prefix + field.name
        nested = [c for c in _dataclasses_in(annotation) if c.__name__ not in stack]
        if not nested:
            out.append(path)
            continue
        for child in nested:
            marker = LIST_MARKER + "." if _is_list_of(annotation, child) else "."
            out.extend(_walk(child, path + marker, stack + (child.__name__,)))
    return out


def schema_paths() -> Set[str]:
    """Every input field path on ``Project``, from the dataclass types.

    Type-based on purpose: walking an example project would silently omit every
    field under a slice that example leaves ``None``, so the totality gate would
    pass while ignoring whole subtrees.
    """
    paths: Set[str] = set()
    hints = _hints(Project)
    for field in dataclasses.fields(Project):
        if field.name in NON_INPUT:
            continue
        annotation = hints.get(field.name, field.type)
        nested = _dataclasses_in(annotation)
        if not nested:
            paths.add(field.name)
            continue
        for child in nested:
            marker = LIST_MARKER + "." if _is_list_of(annotation, child) else "."
            paths.update(_walk(child, field.name + marker, (child.__name__,)))
    return paths


def slice_of(path: str) -> str:
    """The ``Project`` slice a field path belongs to (its first segment)."""
    return path.split(".", 1)[0].split(LIST_MARKER, 1)[0]


def _locate(path: str) -> Optional[Tuple[type, "dataclasses.Field"]]:
    """The owning dataclass and ``dataclasses.Field`` a registry path names.

    The inverse of the walk :func:`schema_paths` does. The owner comes back with
    the field because a field's *type* can only be resolved against the class
    that declares it (``from __future__ import annotations`` makes
    ``Field.type`` a string), and both callers below need one or the other.
    """
    cls: object = Project
    segments = path.split(".")
    for i, segment in enumerate(segments):
        name = segment[: -len(LIST_MARKER)] if segment.endswith(LIST_MARKER) else segment
        if not dataclasses.is_dataclass(cls):
            return None
        found = {f.name: f for f in dataclasses.fields(cls)}.get(name)
        if found is None:
            return None
        if i == len(segments) - 1:
            return cls, found  # type: ignore[return-value]
        rest = ".".join(segments[i + 1:])
        for child in _dataclasses_in(_hints(cls).get(name, found.type)):  # type: ignore[arg-type]
            if any(f.name == rest.split(".", 1)[0].split(LIST_MARKER, 1)[0]
                   for f in dataclasses.fields(child)):
                cls = child
                break
        else:
            return None
    return None


def field_at(path: str) -> Optional["dataclasses.Field"]:
    """The ``dataclasses.Field`` a registry path names, or ``None``.

    Used to read a field's *declared default* — the one property of a field that
    decides whether the oracle GUI is able to omit it at all
    (:func:`structurally_required`).
    """
    located = _locate(path)
    return None if located is None else located[1]


def field_type(path: str) -> Optional[object]:
    """The **resolved** annotation of the field a registry path names.

    ``field_at(path).type`` is a *string* under ``from __future__ import
    annotations``, which is enough to read a default off but not enough to
    decide what widget a field needs. This resolves it against the same
    namespace the schema walk uses, so a caller gets ``Optional[float]`` or
    ``List[XYPoint]`` as a type object rather than as text to parse — which is
    what the oracle GUI's generic renderer builds every widget from (design
    note 32, OG-D).
    """
    located = _locate(path)
    if located is None:
        return None
    owner, field = located
    return _hints(owner).get(field.name, field.type)


# --------------------------------------------------------------------------- #
# The registry
# --------------------------------------------------------------------------- #
class Origin(Enum):
    """Which world a field belongs to (OG-5).

    ``ORIGINAL`` means the field is an input of a named ``.BAS`` program — the
    oracle GUI must offer it, because the original asked for it. ``SLOADS``
    means capability this replication added; the oracle GUI omits it and the
    field keeps its default, which is what makes the reduced input set real
    rather than cosmetic (gate G5).
    """

    ORIGINAL = "original"
    SLOADS = "sloads"


class Zero(Enum):
    """What a zero in a numeric input field means (design note 93, #537).

    The default of a physical input is ``0.0``, and until this column a zero
    that was present was a value whatever the field: a tail area of zero
    delivered a tail load of zero (P1 rule 9).
    """

    #: Zero is a real value: a waterline on the datum, sea level, no baggage.
    VALUE = "value"
    #: Zero is not entered: the field derives from its owner, or is optional.
    BLANK = "blank"
    #: Zero is never a value: refused by field at the delivery.
    NEVER = "never"
    #: Never zero once the record that holds it is entered: a rotor's diameter
    #: (the rotor row exists), a blade count (the engine has a propeller).
    NEVER_IF_ENTERED = "never if entered"


@dataclasses.dataclass(frozen=True)
class FieldEntry:
    """One input field's registry row."""

    path: str
    #: `sloads.workflow` step key of the page that edits this field.
    page: str
    origin: Origin
    #: What settles ``origin`` — a `.BAS` program name, a User's Guide section,
    #: an Appendix A echo print, or the sloads step/decision that added the
    #: field. Never empty: an unsourced classification is not a classification.
    basis: str
    #: The physical quantity held, when more than one field holds it. Empty
    #: means the field is the sole holder of its own quantity (the normal case).
    quantity: str = ""
    #: Where ``quantity`` really lives when this row is a copy — either a
    #: registry path (optionally followed by a parenthesised note on how the
    #: copy is kept in step) or :data:`EXTERNAL` + a description, for a quantity
    #: whose owner is not a single field: a list length, the weight database, a
    #: value derived from the planform. Empty means this row is the owner.
    derived_from: str = ""
    #: For a copy (``derived_from`` set): does the calc **honour** this copy, or
    #: does the owner's value govern regardless of what is stored here? (#36,
    #: CR-A-2.) The two render differently and the difference is not cosmetic:
    #:
    #: * ``True`` — an **override**. Some module reads this field verbatim, so a
    #:   value entered here takes effect and may legitimately differ from the
    #:   owner. It stays editable and is marked with the owner and its value;
    #:   disabling it would remove a capability, and silently substituting the
    #:   owner's value would change results.
    #: * ``False`` — **display-only**. The consumer resolves the owner instead
    #:   (typically from geometry), so anything entered here is ignored. It
    #:   renders disabled, showing the value that actually governs — which is the
    #:   whole wrong-belief defect this flag exists to end.
    #:
    #: Meaningless on an owner row, and asserted so by the registry guards.
    governs: bool = False
    #: How this copy resolves against its owner, in the user's words — used
    #: verbatim as the GUI's caption where the ``governs`` sentence would be
    #: wrong. Only a *conditionally* governing copy needs it: the weight
    #: estimate's horsepower is ignored in favour of the engine sum **unless**
    #: the override switch beside it is set, and neither plain sentence says
    #: that (#69). Empty everywhere else, where ``governs`` says it all.
    resolves: str = ""
    #: ``origin`` is ``SLOADS``, but the oracle input set needs the field anyway
    #: -- see :data:`SUPPLIED_RULE`. ``origin`` says who *asked* for a field;
    #: this says the oracle GUI cannot do without it, and the two differ exactly
    #: where this model carries as data something the original carried by
    #: position (which surface a planform describes, which of LANDLOAD's three
    #: loadings a CG case is). The oracle GUI's input set is therefore
    #: ``ORIGINAL | supplied`` (:func:`oracle_input_paths`), which is what gate
    #: G5 runs against.
    #:
    #: **Not "written without asking"**, which is what this said until #74: every
    #: supplied path is a rendered widget the user can see and change. Some are
    #: *seeded* with a meaningful default rather than left empty (``seed_name``
    #: on a surface, a CG case's role), which is where that reading came from --
    #: but seeding a field the user then edits is not writing it behind their
    #: back, and a mark that claimed otherwise invited a GUI that hid them.
    supplied: bool = False
    #: A collapsed override's own disagreement band (design note 69 D-69.10):
    #: the relative difference past which a typed value and its owner are
    #: warned apart on the page. ``0.0`` means the default,
    #: :data:`sloads.cross_check.CROSS_CHECK_REL` (the oracle's 0.1 %). Set
    #: only where the owner's own precedent states a wider band -- the control
    #: areas take the hinge-halves check's 1 % (``validation.py``), because the
    #: Appendix A airplane's printed inputs sit 0.2 % off the drawn planform
    #: and a warning on the oracle's own data calls the manual wrong.
    band: float = 0.0
    #: What a zero means, for a numeric field (design note 93); ``None`` on a
    #: text, flag, enum or list field, which has no zero to rule.
    zero: Optional[Zero] = None

    @property
    def slice(self) -> str:
        return slice_of(self.path)

    @property
    def is_owner(self) -> bool:
        return not self.derived_from

    @property
    def owner_path(self) -> str:
        """The registry path this row copies, or "" for an owner/external row."""
        if not self.derived_from or self.derived_from.startswith(EXTERNAL):
            return ""
        return self.derived_from.split(" (", 1)[0].strip()

    @property
    def owner_is_external(self) -> bool:
        return self.derived_from.startswith(EXTERNAL)

    @property
    def external_owner(self) -> str:
        """Where an external owner lives, in one phrase, or "" for a field owner.

        Split exactly as :attr:`owner_path` splits a field owner: the phrase up
        to the first " (", the parenthesis being the row's provenance note
        (which decision, which review instance) and not something to show a
        user. It is the phrase the GUI's mark names (#69), so it has to read as
        a place -- "the weight database", ``len(Project.engines)`` -- rather
        than as a citation.
        """
        if not self.owner_is_external:
            return ""
        return self.derived_from[len(EXTERNAL):].split(" (", 1)[0].strip()

    @property
    def display_only(self) -> bool:
        """A copy the consumer never reads: it renders disabled, showing the owner.

        The form's rule (``oracle_app.form._copy_note``) and the G5 journey's
        (a field no widget can write is not compared) are the one rule, here.

        An **external** owner qualifies only when its governing value can be
        resolved (:data:`EXTERNAL_VALUES`, #70). Without a number there is
        nothing to substitute into the widget, and one of these rows -- the
        weight estimate's horsepower -- is the fallback the analysis uses when
        its owner is empty; disabling it would make that fallback unenterable.
        """
        if not self.governs and self.owner_is_external:
            return self.path in EXTERNAL_VALUES
        return bool(self.owner_path) and not self.governs


#: ``derived_from`` prefix for a quantity owned outside the input-field set.
#: Several of the review's duplicate instances are this shape — the owner of
#: "engine count" is ``len(Project.engines)``, of "engine mass" the weight
#: database — so the registry has to be able to say *owned, but not by a field*
#: rather than either inventing an owner row or dropping the duplicate from view.
EXTERNAL = "external: "


def _speeds_wing_area(project: Project, _record: object = None) -> Optional[float]:
    """The planform area STRSPEED resolves for ``speeds.wing_area_sqft``."""
    from sloads.derived_geometry import planform_area_sqft

    surface = getattr(getattr(project, "speeds", None), "wing_surface", None) or "wing"
    try:
        return planform_area_sqft(project, surface)
    # refusal: a half-entered planform has no governing area yet
    except ValueError:
        # A half-entered planform. Narrowed from (ValueError, ZeroDivisionError,
        # StopIteration) when #71 gave every planform sweep one precondition and
        # a named refusal -- the broad catch was there because the calc could
        # still divide by zero, and it no longer can. A mark must not be the
        # thing that takes the page down, so it answers "no governing value yet"
        # and the widget stays live.
        return None


#: ``{path: resolver}`` for the copies whose owner is an expression rather than a
#: field, but whose governing value can still be computed and shown (#70, PB-17).
#:
#: :attr:`FieldEntry.owner_path` is a dotted path the GUI reads with ``getattr``;
#: an external owner has none, so before #70 such a row could only be captioned,
#: never valued -- and the one row that *did* show a number was pointed at a
#: neighbouring field with a different value. A resolver here is the same
#: function the calc calls, so the two cannot drift; a row with no resolver stays
#: caption-only and editable. Guarded by
#: ``tests/test_field_registry.py::test_every_external_resolver_names_a_registry_row``.
def _mtow(project: Project, _record: object = None) -> Optional[float]:
    from sloads.cg_cases import max_takeoff_weight

    return max_takeoff_weight(project, required=False) or None


def _wing_ref_value(attr: str):
    def resolver(project: Project, _record: object = None) -> Optional[float]:
        from sloads.derived_geometry import wing_reference

        ref = wing_reference(project)
        return None if ref is None else getattr(ref, attr)
    return resolver


def _fuselage_bound(pick) -> "typing.Callable[..., Optional[float]]":
    def resolver(project: Project, _record: object = None) -> Optional[float]:
        fus = project.geometry.fuselage if project.geometry is not None else None
        if fus is None or not fus.sections:
            return None
        return pick([s.x for s in fus.sections])
    return resolver


def _clmax(attr: str):
    def resolver(project: Project, _record: object = None) -> Optional[float]:
        aero = project.aero_coeffs
        return (getattr(aero, attr) or None) if aero is not None else None
    return resolver


def _paired_surface(project: Project, record: object):
    name = getattr(record, "name", "") if record is not None else ""
    geom = project.geometry
    return geom.by_name(name) if geom is not None and name else None


def _planform_taper(project: Project, record: object = None) -> Optional[float]:
    from sloads.derived_geometry import taper_ratio_from_planform

    surf = _paired_surface(project, record)
    return None if surf is None else taper_ratio_from_planform(surf)


def _planform_tip(project: Project, record: object = None) -> Optional[float]:
    from sloads.derived_geometry import tip_ratio_from_planform

    surf = _paired_surface(project, record)
    return None if surf is None else tip_ratio_from_planform(surf)


def _wing_ar(project: Project, _record: object = None) -> Optional[float]:
    from sloads.derived_geometry import wing_aspect_ratio

    return wing_aspect_ratio(project)


def _wing_lift_slope(project: Project, _record: object = None) -> Optional[float]:
    from sloads.modules.select import wing_lift_slope_per_rad

    return wing_lift_slope_per_rad(project)


def _aileron_down(project: Project, _record: object = None) -> Optional[float]:
    ail = project.aileron_loads
    return (ail.down_deflection_deg or None) if ail is not None else None


def _gust_at_vf(project: Project, _record: object = None) -> Optional[float]:
    from sloads.modules.flight_envelope import gust_at_vf

    return gust_at_vf(project)


def _limnz(project: Project, _record: object = None) -> Optional[float]:
    from sloads.models import MissingInputError
    from sloads.modules.structural_speeds import design_speed_values

    if project.speeds is None:
        return None
    try:
        return design_speed_values(project, project.speeds).n or None
    # refusal: no derivable n1 leaves LIMNZ's mark blank; STRSPEED names why
    except (MissingInputError, ValueError):
        return None


def _outline_length(project: Project, _record: object = None) -> Optional[float]:
    """The outline's own length -- what a blank LF derives (design note 69
    D-69.4, ``derived_geometry.airplane_length_in``)."""
    from sloads.derived_geometry import fuselage_summary

    fus = project.geometry.fuselage if project.geometry is not None else None
    if fus is None:
        return None
    summary = fuselage_summary(fus)
    return summary[0] if summary else None


def _control_area(name: str, pick):
    """A resolver over the drawn control's areas (design note 69 D-69.6/7/8):
    ``pick`` chooses the one-side area or a hinge half, which is ``None`` with
    no hinge line -- the caption then says the owner cannot answer yet."""
    def resolver(project: Project, _record: object = None) -> Optional[float]:
        from sloads.tail_geometry import control_surface_areas

        try:
            areas = control_surface_areas(project, name)
        # refusal: an unintegrable control leaves the mark blank; the page names why
        except ValueError:
            return None
        return None if areas is None else pick(areas)
    return resolver


def _elevator_area(project: Project, _record: object = None) -> Optional[float]:
    ti = project.tail_loads
    if ti is None:
        return None
    total = ti.elevator_fwd_hinge_sqft + ti.elevator_aft_hinge_sqft
    return total or None


def _rudder_area(project: Project, _record: object = None) -> Optional[float]:
    vt = project.vtail_loads
    if vt is None:
        return None
    total = vt.rudder_fwd_hinge_sqft + vt.rudder_aft_hinge_sqft
    return total or None


def _spar_station(rear: bool) -> "typing.Callable[..., Optional[float]]":
    """Resolver factory for the two carry-through stations (note 50 OR-123).

    ``record`` is the ``SurfaceInput`` row the widget is rendering, which is what
    the estimator needs -- the station is that surface's own root chord, not the
    wing's. Delegates to ``derived_geometry.default_spar_station``, the one owner
    of the expression, so the caption shows the number the analysis will use.
    """
    def resolve(_project: Project, record: object = None) -> Optional[float]:
        from sloads.derived_geometry import default_spar_station

        return default_spar_station(record, rear=rear)  # type: ignore[arg-type]

    return resolve


def _wing_span(project: Project, _record: object = None) -> Optional[float]:
    from sloads.derived_geometry import wing_span_in

    return wing_span_in(project)


def _side_gust_izz(project: Project, _record: object = None) -> Optional[float]:
    from sloads.airplane_inertia import is_distributed
    from sloads.modules.select import default_side_gust_izz

    # On the distributed basis the field is not read, so no one value stands behind it.
    return None if is_distributed(project) else default_side_gust_izz(project)


def _derived_panel_weight(project: Project, _record: object = None) -> Optional[float]:
    from sloads.mass_distribution import derived_panel_weight

    return derived_panel_weight(project) or None


def _select_wing_weight(project: Project, _record: object = None) -> Optional[float]:
    from sloads.cg_cases import max_takeoff_weight
    from sloads.modules.select import WING_WEIGHT_STAND_IN_FRACTION, derived_wing_weight

    derived = derived_wing_weight(project)
    if derived is not None:
        return derived
    mtow = max_takeoff_weight(project, required=False)
    return WING_WEIGHT_STAND_IN_FRACTION * mtow if mtow else None


def _engine_count(project: Project, _record: object = None) -> Optional[int]:
    """The engine list's length (#385): what a blank WTESTIMA count derives."""
    return len(project.engines) or None


def _leg_weight_from_rows(leg_name: str):
    """The gear-tagged rows' weight for one leg (#384): the same derivation
    ``gear_loads.leg_weight`` runs when the typed value is blank."""
    def resolver(project: Project, _record: object = None) -> Optional[float]:
        from sloads.gear_loads import derived_leg_weight

        return derived_leg_weight(project, leg_name)
    return resolver


def _mass_row(project: Project, record: object, selector_attr: str):
    from sloads.models import same_name

    selector = getattr(record, selector_attr, "") if record is not None else ""
    weight = project.weight
    if not selector or weight is None:
        return None
    return next((r for r in weight.items if same_name(r.name, selector)), None)


def _mass_row_value(selector_attr: str, pick):
    def resolver(project: Project, record: object = None):
        row = _mass_row(project, record, selector_attr)
        return None if row is None else pick(row)
    return resolver


EXTERNAL_VALUES: Dict[str, "typing.Callable[..., object]"] = {
    "speeds.wing_area_sqft": _speeds_wing_area,
    # The note 36 collapsed set (OV-9/OV-11): each resolver is the same
    # derivation the calc's ``value or derive(project)`` calls, so the number
    # the caption shows is the number a blank field uses. A resolver may take
    # the row instance as ``record`` when the path is a ``[]`` row.
    "weight.envelope.gross_weight": _mtow,
    "speeds.weight_lb": _mtow,            # design note 71 D-71.2
    "weight.envelope.mac": _wing_ref_value("mac"),
    "weight.envelope.xlemac": _wing_ref_value("xlemac"),
    "weight.envelope.fuselage_nose_x": _fuselage_bound(min),
    "weight.envelope.fuselage_tail_x": _fuselage_bound(max),
    "aero_coeffs.cruise.stall_cl": _clmax("clmax_clean"),
    "aero_coeffs.cruise.neg_stall_cl": _clmax("clmax_clean_neg"),
    "aero_coeffs.flaps_down.stall_cl": _clmax("clmax_flap"),
    "aero.surfaces[].taper_ratio": _planform_taper,
    "aero.surfaces[].tip_ratio": _planform_tip,
    "geometry.empennage.htail.aspect_ratio_wing": _wing_ar,
    "geometry.empennage.htail.wing_lift_slope_per_rad": _wing_lift_slope,
    "select_input.full_down_aileron_deg": _aileron_down,
    "flap_loads.gust_load_factor": _gust_at_vf,
    "engines[].limit_load_factor": _limnz,
    # #384: a leg's weight derives from the rows tagged for it; typed overrides.
    "geometry.landing_gear.main_gear.weight_lb": _leg_weight_from_rows("main"),
    "geometry.landing_gear.nose_gear.weight_lb": _leg_weight_from_rows("nose"),
    "engines[].engine_weight_lb": _mass_row_value("engine_mass_item", lambda r: r.weight_lb),
    "engines[].engine_cg": _mass_row_value("engine_mass_item", lambda r: (r.x, r.y, r.z)),
    "engines[].prop_weight_lb": _mass_row_value("prop_mass_item", lambda r: r.weight_lb),
    "engines[].prop_cg": _mass_row_value("prop_mass_item", lambda r: (r.x, r.y, r.z)),
    # The #95 additions (C210-3/5/22/25): the SELECT copies and derivable
    # geometry the C210 build was asked to type by hand.
    # Design note 69: LF derives from the outline length (D-69.4); the wing
    # controls' areas from the drawn aileron and flap (D-69.7/D-69.8), the
    # halves only where the aileron carries a hinge line.
    "geometry.fuselage.airplane_length_in": _outline_length,
    "aileron_loads.area_fwd_hinge_sqft": _control_area("aileron", lambda a: a.fwd_sqft),
    "aileron_loads.area_aft_hinge_sqft": _control_area("aileron", lambda a: a.aft_sqft),
    "flap_loads.flap_area_one_side_sqft": _control_area("flap", lambda a: a.one_side_sqft),
    # The wing panel weight (note 63 D-63.2): the derived value a blank
    # override runs on, so the page shows the number WINGINER integrates.
    "wing_mass.panel_weight_override_lb": _derived_panel_weight,
    "geometry.empennage.htail.elevator_area_sqft": _elevator_area,
    "geometry.empennage.vtail.rudder_area_sqft": _rudder_area,
    "geometry.empennage.vtail.wing_span_in": _wing_span,
    "geometry.empennage.vtail.izz_slugft2": _side_gust_izz,
    "select_input.wing_weight_lb": _select_wing_weight,
    # #385: the WTESTIMA engine count derives from the engine list.
    "weight.estimation.engine_count": _engine_count,
    # note 50 OR-123: blank derives the station from the root chord, typed
    # overrides it. The resolver takes the surface row as ``record``.
    "geometry.surfaces[].front_spar_x_in": _spar_station(rear=False),
    "geometry.surfaces[].rear_spar_x_in": _spar_station(rear=True),
}

#: The paths whose calc contract is note 36's **falsy-means-derive /
#: typed-means-override** (OV-1). Enumerated once, here, and guarded by
#: OV-11's drift test: every member carries a non-empty ``derived_from`` and a
#: resolver above, and the GUI renders the resolver's value beside the field.
#: One resolver-backed row is **not** an override and stands outside the set:
#: ``speeds.wing_area_sqft`` (the consumer resolves the planform; the widget
#: goes live only when there is none).
_NOT_COLLAPSED: Tuple[str, ...] = ("speeds.wing_area_sqft",)
COLLAPSED_OVERRIDES: Tuple[str, ...] = tuple(
    path for path in EXTERNAL_VALUES if path not in _NOT_COLLAPSED)


def external_value(path: str, project: Project, record: object = None):
    """The governing value behind an external copy, or ``None`` if there is none.

    ``record`` is the row instance for a ``[]`` path (which engine, which aero
    surface); scalar-path resolvers ignore it. A fuel tank still being entered is left
    out (:func:`sloads.fuel_tanks.usable`): this value is shown beside a field, on the
    page where that tank is corrected, and the analyses refuse the tank themselves.
    """
    from sloads.fuel_tanks import usable

    resolver = EXTERNAL_VALUES.get(path)
    return None if resolver is None else resolver(usable(project), record)


#: Page-section titles that follow the **quantity**, not the dataclass (#95,
#: C210-6/22). The oracle form groups widgets by record prefix, so a wing
#: quantity that *lives* on a tail record for SELECT's convenience rendered
#: under a "Htail" heading -- and the owner read it as tail data. A path here
#: renders in its own titled section (still on its record: the caption keeps
#: the schema path) on whatever page its registry row names; paths sharing one
#: (page, record) must share one title (guarded in
#: ``tests/test_field_registry.py``).
DISPLAY_GROUPS: Dict[str, str] = {
    # Design note 71: the moved rows join the titled sections their records
    # already render in (D-69.5's one Fuselage section, D-69.13's Engines
    # section); a second, untitled group would render the record twice.
    "geometry.fuselage.beam_waterline_z": "Fuselage",
    "engines[].engine_mass_item": "Engines",
    "engines[].prop_mass_item": "Engines",
    # Design note 71: the mass quantities that moved to the weight page keep
    # their slices and gain a titled section each (D-71.5, D-71.6, D-71.8).
    "geometry.empennage.vtail.izz_slugft2": "Yaw inertia (SELECT 23.443)",
    "wing_mass.panel_weight_override_lb": "Wing mass",
    "wing_mass.tip_root_density_ratio": "Wing mass",
    "wing_mass.inboard_rib_y": "Wing mass",
    "fuselage_mass.stations[].x": "Fuselage mass stations",
    "fuselage_mass.stations[].weight_lb": "Fuselage mass stations",
    "fuselage_mass.stations[].y": "Fuselage mass stations",
    "fuselage_mass.stations[].z": "Fuselage mass stations",
    "fuselage_mass.stations_are_override": "Fuselage mass stations",
    # The control-load fields on ``geometry.surfaces[]`` take no title: a titled
    # path on a *list* record splits the list into two groups and renders the
    # table twice (the duplicate-key failure the #383 gate caught); they render
    # inside each surface's row beside its hinge line, which is where a reader
    # of that surface looks for them.
    "geometry.empennage.htail.aspect_ratio_wing":
        "Wing aerodynamics (SELECT tail balance)",
    "geometry.empennage.htail.wing_lift_slope_per_rad":
        "Wing aerodynamics (SELECT tail balance)",
    "geometry.empennage.htail.wing_zero_lift_cruise_deg":
        "Wing aerodynamics (SELECT tail balance)",
    "geometry.empennage.htail.wing_zero_lift_enroute_deg":
        "Wing aerodynamics (SELECT tail balance)",
    "geometry.empennage.htail.wing_zero_lift_landing_deg":
        "Wing aerodynamics (SELECT tail balance)",
    "select_input.basic_airfoil_cm":
        "Wing section pitching moment (SELECT roll torsion)",
    # #374: the aileron record on the Geometry page is titled with what
    # consumes it -- the whole record, since splitting one record into two
    # sections renders its add/remove controls twice. The SELECT override is
    # a separate record, so it takes its own title directly below.
    "aileron_loads.area_aft_hinge_sqft":
        "Aileron planform and travel (AILERON 23.455 loads; ADEG also the roll-torsion default)",
    "aileron_loads.area_fwd_hinge_sqft":
        "Aileron planform and travel (AILERON 23.455 loads; ADEG also the roll-torsion default)",
    "aileron_loads.up_deflection_deg":
        "Aileron planform and travel (AILERON 23.455 loads; ADEG also the roll-torsion default)",
    "aileron_loads.down_deflection_deg":
        "Aileron planform and travel (AILERON 23.455 loads; ADEG also the roll-torsion default)",
    "select_input.full_down_aileron_deg":
        "Steady-roll torsion aileron override (SELECT 23.349(b) only)",
    "select_input.wing_weight_lb":
        "Wing weight (SELECT fuselage conditions)",
    # Design note 69 D-69.5: the outline record's two scalars and its
    # sections[] table are one Fuselage section (two prefixes, one title; the
    # renderer merges adjacent groups sharing a title, owner ruling Q3).
    "geometry.fuselage.body_drag_waterline_z": "Fuselage",
    "geometry.fuselage.airplane_length_in": "Fuselage",
    "geometry.fuselage.sections[].x": "Fuselage",
    "geometry.fuselage.sections[].width": "Fuselage",
    "geometry.fuselage.sections[].height": "Fuselage",
    "geometry.fuselage.sections[].z_centre": "Fuselage",
    # D-69.13 (#380): the arrangement and every engine's location, one section.
    "engine_layout": "Engines",
    "engines[].mounted_on": "Engines",
    "engines[].engine_cg": "Engines",
    "engines[].prop_cg": "Engines",
    "engines[].thrust_line_fwd": "Engines",
    "engines[].thrust_line_aft": "Engines",
    "engines[].prop_diameter_in": "Engines",
    # Design note 80 D-80.9: the basis is entered once, on the page that holds
    # the category, the axis it is read beside (Part 25 requires C).
    "certification_basis": "Certification basis",
}


#: ``{list prefix: page key}`` -- the page that adds and deletes a list's rows,
#: for a list whose fields render on more than one page (design note 69
#: D-69.14, #380). Every other page renders the rows it edits and no row
#: controls, so an engine exists where it is placed. A list with no entry is
#: owned by the one page its fields are on, as before.
LIST_ROW_OWNER: Dict[str, str] = {
    "engines[]": "configuration_layout",
}


def _weight_items_seed(project: Project) -> object:
    from sloads.modules.weight_estimate import seed_plan

    return seed_plan(project)


def _cg_cases_seed(project: Project) -> object:
    from sloads.cg_cases import seed_plan

    return seed_plan(project)


#: The fields of a nested record whose value design note 25's semantics fix,
#: rendered as a stated caption rather than offered as widgets (#387, review
#: B4): ``path -> what it is fixed at, and why``. A ballast row is by
#: definition a discretionary fuselage mass that is not fuel and rides no
#: wing; ten of its fourteen fields were offered as editable while the
#: loading search solved them. The registry still carries the rows (the page
#: definition is the registry, ``tests/test_oracle_gui.py``); the form reads
#: this map to say the value instead of asking for it.
FIXED_NESTED_FIELDS: Dict[str, str] = {
    "weight.cg_cases[].loading.ballast.kind": "discretionary -- ballast is useful load, never empty weight",
    "weight.cg_cases[].loading.ballast.component": "fuselage -- the body carries it (D-25c)",
    "weight.cg_cases[].loading.ballast.consumable": "no -- ballast is not burned",
    "weight.cg_cases[].loading.ballast.usable_fuel": "no -- ballast is not fuel",
    "weight.cg_cases[].loading.ballast.wing_fraction": "0 -- none of it rides the wing",
    "weight.cg_cases[].loading.ballast.carriage": "blank, unless entered -- the body carries ballast as a point",
    "weight.cg_cases[].loading.ballast.gear": "none -- ballast is not a gear leg",
    "weight.cg_cases[].loading.ballast.tank": "none -- ballast is not fuel",
    "weight.cg_cases[].loading.ballast.required_crew": "no -- ballast is not crew",
}


#: ``{list prefix: plan}`` -- list tables whose rows a program the project has
#: already run can propose (note 57 D-57.7, #78). The plan is built *before*
#: the click and states what the
#: click will do, so the offer is never a button whose caption explains the
#: damage afterwards. The plan owns the merge/refuse/replace answer
#: (``weight_estimate.SEED_CONTRACT``), not the page rendering it.
TABLE_SEEDS: Dict[str, "typing.Callable[[Project], typing.Any]"] = {
    "weight.items[]": _weight_items_seed,
    # #387: the WTENV corner cases and the roled landing cases (note 57 D-57.7's
    # contract: adds, never deletes, the plan stated before the click).
    "weight.cg_cases[]": _cg_cases_seed,
}


#: When a ``SLOADS`` field may be marked :attr:`FieldEntry.supplied` (G5).
#:
#: A judgement call here would quietly become "whatever made the gate pass", so
#: the mark is **earned**, one of two ways, and the ``basis`` says which:
#:
#: 1. **Structurally required** — the field has no declared default, so the
#:    record cannot be constructed without it. A ``SurfaceInput`` has no
#:    ``name``-less form; omitting it is not "keep the default", it is "have no
#:    surface". Guarded both ways in ``tests/test_field_registry.py``.
#: 2. **Demonstrably load-bearing** — omitting it changes an oracle-page result
#:    on a shipped example. That demonstration is gate G5 itself
#:    (``tests/test_oracle_inputs.py``), so the mark is never speculative.
#:
#: A ``SLOADS`` field meeting neither stays plain: the oracle GUI leaves it at
#: its default and nothing moves. That is the reduction OG-2/OG-5 promised.
SUPPLIED_RULE = "structurally required (no default), or demonstrably load-bearing (G5)"


def _E(path: str, page: str, origin: Origin, basis: str,
       quantity: str = "", derived_from: str = "", supplied: bool = False,
       governs: bool = False, resolves: str = "", band: float = 0.0,
       zero: Optional[Zero] = None) -> FieldEntry:
    # Keywords, not position: ``governs`` sits before ``supplied`` on the
    # dataclass, and a positional call here would have bound one to the other.
    return FieldEntry(path=path, page=page, origin=origin, basis=basis, band=band,
                      quantity=quantity, derived_from=derived_from, zero=zero,
                      governs=governs, supplied=supplied, resolves=resolves)


_ORIG = Origin.ORIGINAL
_SLDS = Origin.SLOADS
_VALUE, _BLANK, _NEVER, _IF_ENTERED = (Zero.VALUE, Zero.BLANK, Zero.NEVER,
                                       Zero.NEVER_IF_ENTERED)

# Editing-page keys, short so a 323-row table stays one row per line.
_GEO = "configuration_layout"
#: The Beam Model page -- not an analysis step, the one non-step page whose
#: form renders registry rows (note 67 D-67.3, ``workflow.NON_STEP_PAGES``).
_BEAM = "beam_model"
_WT = "weight_mass"
_SPD = "structural_speeds"
_AERO = "aero_coefficients"
_VN = "flight_envelope"
_WING = "wing_loads"
_FUS = "fuselage_loads"
_AIL = "aileron_loads"
_FLAP = "flap_loads"
_TAB = "tab_loads"
_ENG = "engine_mount"
_OEI = "one_engine_out"
_LAND = "landing_loads"

# --------------------------------------------------------------------------- #
# How `origin` was decided, so the table can be audited rather than trusted
# --------------------------------------------------------------------------- #
# Three kinds of in-repo evidence settle it, strongest first. Each row's
# ``basis`` says which one applies.
#
#  1. **A `.BAS` variable name in the field's own comment** (`models/inputs.py`):
#     SAAFT, DELTA, NG, D0..D4, ENGWT, TREAD, BLPROP... These are McMaster's
#     identifiers carried over at porting time, so the field *is* an input of
#     that program. Unambiguous.
#  2. **`PROGRAM_SPEC.md`'s per-module "Reads:"**, which restates UG Table 2.2.
#     Where it says a module's *only* upstream input is X (AILERON), fields
#     outside X are additions however plausible they look.
#  3. **A sloads step / decision tag** in the comment or class docstring — Step
#     C5/D5/E1/G1/G4/M2-6/M2-10, F25-2, L-7, plan 09, decision D-22/D-25, G-14.
#     A field the replication added carries the item that added it.
#
# Two standing rulings cover classes rather than rows:
#
#  * **Surface / set selectors are `sloads`** — `aileron_loads.surface`,
#    `speeds.wing_surface`, `aero_coeffs.*.name` and friends exist because this
#    model carries N surfaces where the original carried a fixed one. A **page
#    scalar** the oracle GUI resolves positionally and never asks (the flap page
#    means the flap). The ones it must still *write* to make a well-formed model
#    carry ``supplied=True`` (see :data:`SUPPLIED_RULE`) — building G5 showed
#    "never asks" and "never sets" are not the same claim, and the table was
#    only making the first one. The ruling stops at a **list row** (#98,
#    C210-46): a page cannot resolve which surface *each row* of
#    `tab_loads.tabs[]`, `tail_mass[]` or `aero.surfaces[]` belongs to, so
#    hiding the row's selector hardcodes it — every tab silently became an
#    h-tail tab. Row selectors are rendered (``supplied=True``, demonstrated
#    load-bearing in ``tests/test_oracle_inputs.py``), and the guard
#    ``tests/test_field_registry.py::test_a_list_row_selector_is_always_asked``
#    keeps the boundary.
#    The ruling covers selectors this model **created**; it does not cover a mode
#    the original program itself branched on. `engines[].engine_type` looks like
#    a selector and is not one: ENGLOADS ran a reciprocating and a turbine
#    branch, and every field of both (`ENGTORQ`, `CRUZTORQ`, `DT`, `CYL`) is
#    already `ORIGINAL` here — so the switch that chooses between them is too.
#  * **`origin` is about who *asked*, not who *computes*.** A field the original
#    entered directly and sloads now derives stays `ORIGINAL` and carries
#    ``derived_from`` (note 32, OG-7: an entered scalar wins and is marked). The
#    oracle GUI must still offer it; that is the whole point of OG-7.


#: The basis every field of an entered loading's ballast row shares (#290).
_BALLAST_BASIS = (
    "a ballast row of an entered loading (decision D-25b/D-25d): real stress or "
    "flight-test ballast the case carries, a full weight item of its own")

REGISTRY: Tuple[FieldEntry, ...] = (
    # ----------------------------------------------------------------- #
    # geometry -- WINGGEOM (configuration_layout)
    # ----------------------------------------------------------------- #
    # Corrected building G5 (2026-08-19). This block read "the polyline planform
    # model is this replication's, so the oracle GUI offers `parametric` and
    # never the polylines" -- which `models/inputs.py` contradicts in its own
    # docstring: the edge polylines are entered "exactly as the original program
    # prompts for them" and `elements` *is* WINGGEOM.BAS's `H`. The oracle GUI
    # offers both, as the original did; `parametric` is not a substitute for the
    # planform, and no parametric->polyline builder is needed after all.
    _E("geometry.surfaces[].name", _GEO, _SLDS, "surface selector (standing ruling); "
       "structurally required -- SurfaceInput has no name-less form. Every downstream program "
       "reads the surface named `wing` (matched ignoring case), so the first row is seeded "
       "`wing`; `htail` / `vtail` / `aileron` / `flap` name the others", supplied=True),
    _E("geometry.surfaces[].leading_edge", _GEO, _ORIG,
       "WINGGEOM planform, '(X, Y) points ... exactly as the original program prompts for them'"),
    _E("geometry.surfaces[].trailing_edge", _GEO, _ORIG,
       "WINGGEOM planform, '(X, Y) points ... exactly as the original program prompts for them'"),
    _E("geometry.surfaces[].elements", _GEO, _ORIG,
       "WINGGEOM.BAS H, the strip count (Appendix A wing uses 20)", zero=_VALUE),
    _E("geometry.surfaces[].symmetric", _GEO, _SLDS,
       "mirrored vs single-side surface; the original kept one *GEOM.INP per surface, so the "
       "surface's identity carried this. Load-bearing (G5): omitting it doubles the ga6 aileron",
       supplied=True),
    # The wing carry-through, entered as a fuselage station (note 50 OR-121).
    # ``supplied`` is OR-103's mark, moved here from the chord fractions these
    # replaced: without it the oracle GUI cannot offer the field and
    # ``reduce_to_oracle_inputs`` strips it, so every fitting load the oracle
    # report can print comes from the estimator whatever the project holds --
    # which is OR-97's finding. Demonstrated load-bearing by G-OR-76.
    _E("geometry.surfaces[].front_spar_x_in", _GEO, _SLDS,
       "wing carry-through front spar station, Ref 1 Ch 15 p103 (M4-1; note 50 OR-121). "
       "Load-bearing (G5): entering it moves the fuselage fitting loads",
       derived_from=EXTERNAL + "20 % of the centreline root chord "
       "(constants.DEFAULT_FRONT_SPAR_PCT, note 50 OR-122)", governs=True, supplied=True, zero=_BLANK),
    _E("geometry.surfaces[].rear_spar_x_in", _GEO, _SLDS,
       "wing carry-through rear spar station, Ref 1 Ch 15 p103 (M4-1; note 50 OR-121). "
       "Load-bearing (G5): entering it moves the fuselage fitting loads",
       derived_from=EXTERNAL + "60 % of the centreline root chord "
       "(constants.DEFAULT_REAR_SPAR_PCT, note 50 OR-122)", governs=True, supplied=True, zero=_BLANK),
    # G5-demonstrated 2026-09-07, found building note 44 section 17: unsupplied
    # this reset to DEFAULT_REF_AXIS_PCT before the oracle report read it, so
    # the document stated its torsion about 25% chord while the decks, the CSVs
    # and every other consumer used the entered 40% -- root Myy 60.8 -> 34.5
    # lb-in on ga6_normal's h-tail, 4141.7 -> 3645.3 on concept_regional_jet,
    # and every applied-load X in Appendices D and E 3-6 in adrift of the deck
    # card it claims to be the same load as. All seven examples enter it.
    _E("geometry.surfaces[].ref_axis_pct", _GEO, _SLDS,
       "loads reference axis, R-7c; the axis every distributed tail and wing "
       "torsion is stated about (G5, 2026-09-07)", supplied=True, zero=_BLANK),
    _E("geometry.surfaces[].sob_y_in", _GEO, _SLDS,
       "side-of-body station: where the carry-through ends and the beam model's cantilever begins, a station the "
       "original suite never had to mesh (BM-1)", zero=_BLANK),
    _E("geometry.surfaces[].tip_cap_width_in", _GEO, _SLDS,
       "rounded tip-cap width, note 36 OV-4 (C210-31): the planform rounding the polylines "
       "cannot carry; aero.surfaces[].tip_ratio falsy-derives from it / semi-span", zero=_VALUE),
    _E("geometry.surfaces[].hinge_line", _GEO, _SLDS,
       "control-surface aerodynamic hinge axis, note 54 D-54.1 (#25 step 2): the boundary "
       "line the blank hinge-area scalars (SEFWDHL/SEAFTHL, SRFWDHL/SRAFTHL, SAFWD/SAAFT) "
       "derive from (tail_geometry.control_hinge_areas); empty = not entered, the scalars "
       "stay typed. Load-bearing (G5, design note 69 D-69.17, 2026-10-16): atr42_300, "
       "baron_58 and concept_regional_jet enter their elevator and rudder with it and "
       "type no scalar, so omitting it leaves every tail hinge area at 0",
       supplied=True),
    _E("geometry.surfaces[].control_load_mode", _GEO, _SLDS,
       "how a control surface's own load enters its parent in the beam model: "
       "smeared (in the parent's spanwise distribution) or discrete (hinge reactions "
       "plus an actuator load at the stations below); plan 09 T-4, note 56's bridge; "
       "on the control surface's own row since v80 (design note 71 D-71.9)"),
    _E("geometry.surfaces[].hinges_span_in", _GEO, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the "
       "sbeam beam model -- the hinge stations along the span from the root; the original "
       "suite printed loads and built no structural model (note 56)"),
    _E("geometry.surfaces[].actuator_span_in", _GEO, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the "
       "sbeam beam model -- the actuator's span station; the original suite printed loads "
       "and built no structural model (note 56)", zero=_VALUE),
    # ----------------------------------------------------------------- #
    # geometry.fuselage -- the body outline and its two scalars
    # (design note 69 D-69.4/D-69.5: the Fuselage section, before Engines
    # and Parametric; registry order is page order)
    # ----------------------------------------------------------------- #
    _E("geometry.fuselage.body_drag_waterline_z", _GEO, _SLDS,
       "body-drag line: the waterline sloads applies fuselage drag at when it balances the airplane as a free body, "
       "which the suite never formed (Step G4). 0 derives the wing reference plane, marked ASSUMED "
       "(derived_geometry.body_drag_waterline, note 24 D-1); it also defaults the section centre line "
       "where z_centre is blank. On geometry.parametric until v77 (D-69.4)", zero=_VALUE),
    _E("geometry.fuselage.airplane_length_in", _GEO, _ORIG,
       "SELECT LF (Iyy and default IZZ); blank derives the outline's own length, a typed value "
       "governs and is marked (design note 69 D-69.4; on geometry.empennage until v77)",
       "airplane length",
       derived_from=EXTERNAL + "the fuselage outline's length, last section station minus first "
       "(derived_geometry.airplane_length_in over fuselage_summary; a typed LF governs)",
       governs=True, zero=_BLANK),
    # The outline itself is sloads (Step G1), but a section cannot be constructed
    # without all three, so a project that has one at all has these (G5 rule 1).
    _E("geometry.fuselage.sections[].x", _GEO, _SLDS,
       "body outline model, Step G1; structurally required", supplied=True, zero=_VALUE),
    _E("geometry.fuselage.sections[].width", _GEO, _SLDS,
       "body outline model, Step G1; structurally required", supplied=True, zero=_VALUE),
    _E("geometry.fuselage.sections[].height", _GEO, _SLDS,
       "body outline model, Step G1; structurally required", supplied=True, zero=_VALUE),
    _E("geometry.fuselage.sections[].z_centre", _GEO, _SLDS,
       "body outline model: the section's waterline centre, which sloads needs to place fuselage mass and drag in "
       "three dimensions (Step G1)", zero=_BLANK),

    # ----------------------------------------------------------------- #
    # geometry.tanks -- where the fuel is (design note 86 D-86.14, #111)
    # ----------------------------------------------------------------- #
    _E("geometry.tanks[].name", _GEO, _SLDS,
       "a fuel tank, named by the fuel rows of the weight page that are in it; the original "
       "suite hung fuel as one concentrated weight and had no tank (design note 86 D-86.14)",
       supplied=True),
    _E("geometry.tanks[].carrier", _GEO, _SLDS,
       "the member that carries the tank, wing or fuselage; it says which of the ends below "
       "are read (D-86.14)"),
    _E("geometry.tanks[].inboard_y_in", _GEO, _SLDS,
       "wing tank: the butt line of its inboard end, one side; the entry is a left and right "
       "pair (D-86.14)", zero=_VALUE),
    _E("geometry.tanks[].outboard_y_in", _GEO, _SLDS,
       "wing tank: the butt line of its outboard end (D-86.14). A dry bay is the gap between "
       "two tanks", zero=_VALUE),
    _E("geometry.tanks[].front_chord_frac", _GEO, _SLDS,
       "wing tank: its forward wall as a fraction of the local chord, often the front spar "
       "(D-86.14)", zero=_VALUE),
    _E("geometry.tanks[].rear_chord_frac", _GEO, _SLDS,
       "wing tank: its aft wall as a fraction of the local chord (D-86.14)", zero=_VALUE),
    _E("geometry.tanks[].forward_x_in", _GEO, _SLDS,
       "fuselage tank: the station of its forward end; the fuel is spread evenly from here to "
       "its aft end (D-86.14)", zero=_VALUE),
    _E("geometry.tanks[].aft_x_in", _GEO, _SLDS,
       "fuselage tank: the station of its aft end, where the evenly spread fuel stops (D-86.14)", zero=_VALUE),
    _E("geometry.tanks[].capacity_lb", _GEO, _SLDS,
       "the fuel weight the tank holds, both sides together, which the rows in it may not "
       "exceed; blank is not checked, and said so (D-86.17)", zero=_VALUE),
    _E("geometry.tanks[].extents_assumed", _GEO, _SLDS,
       "marks tank ends that are an estimate, so every stamped file says ASSUMED "
       "(design note 86 Q7)"),

    # ----------------------------------------------------------------- #
    # Engines -- the arrangement and every engine's location (design note 69
    # D-69.13, #380). The rest of ``engines[]`` stays on Engine Mount below;
    # Geometry owns the list's rows (LIST_ROW_OWNER, D-69.14).
    # ----------------------------------------------------------------- #
    # C210-44 (owner directive): layout is Step C5 *configuration*, not a
    # mount-load input -- its one calc consumer is WINGGEOM's engine stations --
    # so it renders on the Geometry page. The page set is registry-derived, so
    # the move is this tag; the Engine Mount page's layout-consistency message
    # resolves the owning page from this entry and follows automatically.
    _E("engine_layout", _GEO, _SLDS,
       "multi-engine layout constraint, Step C5 -- the arrangement the entered engines already "
       "describe, where the original ran one program per fixed layout. Load-bearing (G5): "
       "omitting it moves the twins' nacelle geometry", supplied=True),
    _E("engines[].mounted_on", _GEO, _SLDS,
       "which structure carries the engine, fuselage or wing, so sloads can route the mount loads into the right beam; "
       "the suite took mount loads and carried them nowhere (Step C5)"),
    _E("engines[].engine_cg", _GEO, _ORIG, "ENGLOADS XENG/YENG/ZENG", "engine station",
       EXTERNAL + "the weight database (decision D-25 mass SSOT; review N1 instance 5: regional jet 130 in apart)",
       governs=True),
    _E("engines[].prop_cg", _GEO, _ORIG, "ENGLOADS XPROP/YPROP/ZPROP", "propeller station",
       EXTERNAL + "the weight database (the prop_mass_item row; note 36 OV-7, C210-41)",
       governs=True),
    # All three are ``supplied``: without them the oracle projection strips the
    # fields, and OR-21 makes the report a function of that projection -- so a
    # thrust line the user entered would be invisible to the very section that
    # exists to resolve loads about it, and a counter-rotating engine's report
    # would state the wrong rotation. The two points are also sentinel defaults
    # (registered above): absent means assumed-with-a-note, which is exactly the
    # class #98 refuses to filter off an oracle page.
    # G-53.7 -- stated where entered. The one thing a reader cannot check on a
    # results page is which way round "clockwise" was meant, and which axis a
    # moment was resolved about, so the row the value is entered against says
    # both. It was a caption on the retired front-end's engine page until #270;
    # here the field's own provenance line carries it, which is the statement's
    # one owner in the surviving GUI (the figure's ASSUMED marker is
    # ``derived_geometry.thrust_line_label``'s, on the three-view).
    _E("engines[].thrust_line_fwd", _GEO, _SLDS,
       "thrust line, forward point (design note 53, D-53.1). Enter both points "
       "or neither -- one point does not define a line, and a half-entered pair "
       "is read as no line at all. G5: omitted, every engine-mount moment "
       "resolves about the ASSUMED forward axis rather than the entered line, "
       "and the three-view marks the line it drew ASSUMED", supplied=True),
    _E("engines[].thrust_line_aft", _GEO, _SLDS,
       "thrust line, aft point (design note 53, D-53.1). Enter both points or "
       "neither -- one point does not define a line, and a half-entered pair is "
       "read as no line at all. G5: omitted, every engine-mount moment resolves "
       "about the ASSUMED forward axis rather than the entered line, and the "
       "three-view marks the line it drew ASSUMED", supplied=True),
    _E("engines[].prop_diameter_in", _GEO, _ORIG,
       "ENGLOADS PROPDIA; geometry (D-69.13): it places the disc in the three-view "
       "and the propeller ground clearance", zero=_VALUE),

    # ----------------------------------------------------------------- #
    # geometry.parametric -- what the polylines cannot carry (D-69.2/D-69.5)
    # ----------------------------------------------------------------- #
    _E("geometry.parametric.dihedral_deg", _GEO, _ORIG, "WINGGEOM geometric dihedral", zero=_VALUE),
    _E("geometry.parametric.root_waterline_z", _GEO, _ORIG, "WINGGEOM root-chord waterline", zero=_VALUE),
    _E("geometry.parametric.datum_x", _GEO, _ORIG, "WINGGEOM nose datum reference", zero=_VALUE),
    _E("geometry.parametric.h_tail_z", _GEO, _ORIG, "h-tail waterline offset (Ch 9; places load stations, #236)",
       zero=_VALUE),
    _E("geometry.parametric.htail_dihedral_deg", _GEO, _SLDS,
       "declared stabilizer dihedral, note 54 D-54.8: no load reads it yet (physics "
       "deferred, AC 23-9 par 4b is the promoting number); exists so note 51's "
       "T-tail dihedral guard has an input to fire on", zero=_VALUE),
    # Was "layout sketch only" until note 44 OR-134. It is not: the oracle
    # report withholds the vertical tail's spanwise loads on any value other
    # than CONVENTIONAL (OR-133), so the document is a function of this field --
    # and the document is a function of the *reduced* project (OR-43). Left
    # unsupplied it was reset to CONVENTIONAL before the report ever saw it, and
    # every airplane read as a conventional tail. Load-bearing under
    # SUPPLIED_RULE, therefore rendered.
    _E("geometry.parametric.tail_type", _GEO, _SLDS,
       "empennage arrangement, Step G1; decides the h-tail/fin load path "
       "(tail_span T7 tip transfer) and whether the report publishes the "
       "vertical tail's spanwise loads (note 44 OR-133/OR-134). G5-demonstrated "
       "2026-09-07: unsupplied it reset to CONVENTIONAL before the report read "
       "it, and the ATR's Appendix E printed 40 rows of loads OR-133 "
       "withholds -- the reduction moved a deliverable, not a sketch",
       supplied=True),

    # geometry.empennage.htail -- SELECT's rational h-tail inputs (Ch 9)
    _E("geometry.empennage.htail.aspect_ratio_htail", _GEO, _ORIG, "SELECT ARHT", zero=_NEVER),
    _E("geometry.empennage.htail.aspect_ratio_wing", _AERO, _ORIG, "SELECT ARW (downwash); "
       "a wing quantity, edited with the wing aero data (#95, C210-6 display group)",
       "wing planform aspect ratio",
       EXTERNAL + "the wing planform AR (derived_geometry.wing_aspect_ratio, the OV-5 "
       "consolidated owner; note 36 OV-2, C210-36)",
       governs=True, zero=_BLANK),
    _E("geometry.empennage.htail.htail_area_sqft", _GEO, _ORIG, "SELECT ST", zero=_NEVER),
    _E("geometry.empennage.htail.htail_semispan_in", _GEO, _ORIG, "SELECT BLHTAIL", zero=_NEVER),
    _E("geometry.empennage.htail.elevator_area_sqft", _GEO, _ORIG,
       "SELECT SE; blank derives as SEFWDHL + SEAFTHL -- one owner for the "
       "elevator-area triple (#95, C210-5)",
       derived_from=EXTERNAL + "its own hinge halves, SEFWDHL + SEAFTHL "
       "(select.derived_elevator_area; a typed SE that disagrees warns, "
       "validation.elevator_area_mismatch)",
       governs=True, zero=_BLANK),
    _E("geometry.empennage.htail.elevator_aft_hinge_sqft", _GEO, _ORIG, "SELECT SEAFTHL", zero=_VALUE),
    _E("geometry.empennage.htail.elevator_fwd_hinge_sqft", _GEO, _ORIG, "SELECT SEFWDHL", zero=_VALUE),
    _E("geometry.empennage.htail.elevator_te_down_deg", _GEO, _ORIG, "SELECT EDN", zero=_NEVER),
    _E("geometry.empennage.htail.elevator_te_up_deg", _GEO, _ORIG, "SELECT EUP", zero=_NEVER),
    _E("geometry.empennage.htail.elevator_effectiveness", _GEO, _ORIG, "SELECT dalpha/ddelta_e", zero=_VALUE),
    _E("geometry.empennage.htail.tail_incidence_deg", _GEO, _ORIG, "SELECT IT", zero=_VALUE),
    _E("geometry.empennage.htail.wing_lift_slope_per_rad", _AERO, _ORIG, "SELECT AW; "
       "a wing quantity, edited with the wing aero data (#95, C210-6 display group)",
       "wing lift-curve slope",
       EXTERNAL + "the cruise aero set's C1 x 57.3 (select.wing_lift_slope_per_rad; "
       "note 36 OV-2, C210-36)",
       governs=True, zero=_BLANK),
    _E("geometry.empennage.htail.wing_zero_lift_cruise_deg", _AERO, _ORIG,
       "SELECT IW (cruise); read by no calculation: IW cancels out of the tail angle of attack "
       "(select.py), so no load depends on it; wing aero, #95 C210-6 display group", zero=_VALUE),
    _E("geometry.empennage.htail.wing_zero_lift_enroute_deg", _AERO, _ORIG,
       "SELECT IW (enroute); read by no calculation: IW cancels out of the tail angle of attack "
       "(select.py), so no load depends on it; wing aero, #95 C210-6 display group", zero=_VALUE),
    _E("geometry.empennage.htail.wing_zero_lift_landing_deg", _AERO, _ORIG,
       "SELECT IW (landing); read by no calculation: IW cancels out of the tail angle of attack "
       "(select.py), so no load depends on it; wing aero, #95 C210-6 display group", zero=_VALUE),
    _E("geometry.empennage.htail.xt25", _GEO, _ORIG, "SELECT 25% tail MAC station", zero=_NEVER),
    _E("geometry.empennage.htail.xt50", _GEO, _ORIG, "SELECT 50% tail MAC station", zero=_NEVER),
    # Feasibility limits (design note 73, #404): the balance is checked against
    # them and never solved with them, so no delivered load reads one.
    _E("geometry.empennage.htail.stabiliser", _GEO, _SLDS,
       "what carries the trim in the elevator-authority check (D-73.4, sconfig aero.stabiliser): "
       "SELECT solved any elevator angle the CG moment needed and checked none (#404)"),
    _E("geometry.empennage.htail.stabiliser_incidence_nu_deg", _GEO, _SLDS,
       "the movable stabiliser's most nose-up (LE-down) trim incidence (D-73.5); required unless F (fixed)",
          zero=_BLANK),
    _E("geometry.empennage.htail.stabiliser_incidence_nd_deg", _GEO, _SLDS,
       "the movable stabiliser's most nose-down (LE-up) trim incidence (D-73.5); required unless F (fixed)",
          zero=_BLANK),
    _E("geometry.empennage.htail.tail_stall_alpha_deg", _GEO, _SLDS,
       "the h-tail stalling angle the balanced tail alpha is checked against, as a magnitude "
       "(D-73.3; default Torenbeek p326, -0.25 rad typical)", zero=_VALUE),
    _E("geometry.empennage.htail.clh_max", _GEO, _SLDS,
       "the h-tail lift-coefficient limit, as a magnitude (D-73.3); blank -> Roskam Pt VII p44 by "
       "stabiliser type, as sconfig aero.clh_max", zero=_BLANK),

    # geometry.empennage.vtail -- SELECT's rational v-tail inputs (Ch 9)
    _E("geometry.empennage.vtail.aspect_ratio_vtail", _GEO, _ORIG, "SELECT ARVT", zero=_NEVER),
    _E("geometry.empennage.vtail.vtail_area_sqft", _GEO, _ORIG, "SELECT SV", zero=_NEVER),
    _E("geometry.empennage.vtail.vtail_mac_in", _GEO, _ORIG, "SELECT VMAC", zero=_NEVER),
    _E("geometry.empennage.vtail.vtail_span_in", _GEO, _ORIG, "SELECT BLHTAIL (v-tail span)",
       zero=_NEVER),
    _E("geometry.empennage.vtail.rudder_area_sqft", _GEO, _ORIG,
       "SELECT SR; blank derives as SRFWDHL + SRAFTHL -- one owner for the "
       "rudder-area triple (#95, C210-5)",
       derived_from=EXTERNAL + "its own hinge halves, SRFWDHL + SRAFTHL "
       "(select.derived_rudder_area; a typed SR that disagrees warns, "
       "validation.rudder_area_mismatch)",
       governs=True, zero=_BLANK),
    _E("geometry.empennage.vtail.rudder_aft_hinge_sqft", _GEO, _ORIG, "SELECT SRAFTHL", zero=_VALUE),
    _E("geometry.empennage.vtail.rudder_fwd_hinge_sqft", _GEO, _ORIG, "SELECT SRFWDHL", zero=_VALUE),
    _E("geometry.empennage.vtail.rudder_deflection_deg", _GEO, _ORIG, "SELECT RD", zero=_NEVER),
    _E("geometry.empennage.vtail.rudder_large_deflection_factor", _GEO, _ORIG, "SELECT EFV (subr 10000)",
       zero=_NEVER),
    _E("geometry.empennage.vtail.vtail_stall_alpha_deg", _GEO, _SLDS,
       "the fin stalling angle, as a magnitude, entered only (D-73.6, owner ruling Q3): blank -> the fin "
       "is not checked and the report says so; #353 found a delivered 23.367 case past a plausible stall",
          zero=_BLANK),
    _E("geometry.empennage.vtail.wing_span_in", _GEO, _ORIG,
       "SELECT B; blank derives from the WINGGEOM wing planform's own span "
       "(#95, C210-3 -- the C210 build typed 440 in against the integrator's 441)",
       "wing planform span",
       EXTERNAL + "the wing planform span (derived_geometry.wing_span_in, the "
       "WINGGEOM strip integral's span; select.effective_vtail_inputs)",
       governs=True, zero=_BLANK),
    # ``geometry.empennage.vtail.gross_weight_lb`` (SELECT GW) deleted at v80: the
    # fin's design weight is MTOW, read from its one owner (design note 71 D-71.4).
    _E("geometry.empennage.vtail.izz_slugft2", _WT, _ORIG,
       "SELECT IZZ, read only when weight.inertia_basis is rod_estimate (0 -> the "
       "SELECT.BAS rods); on distributed each payload case's own inertia is always "
       "calculated and an entered value is named by validation (design note 86, #487)",
       derived_from=EXTERNAL + "on rod_estimate, the program's own IZZ, two slender "
       "rods over the span and airplane length (select.default_side_gust_izz, "
       "SELECT.BAS 8884); not read on distributed",
       governs=True, zero=_BLANK),
    _E("geometry.empennage.vtail.xv25", _GEO, _ORIG, "SELECT 25% v-tail MAC station", zero=_NEVER),
    _E("geometry.empennage.vtail.xv50", _GEO, _ORIG, "ONENGOUT camber-load station", zero=_NEVER),
    _E("geometry.empennage.vtail.vtail_root_waterline_z", _GEO, _SLDS,
       "v-tail root waterline: where the fin meets the body, needed to build the tail's beam span; the original suite "
       "took tail loads with no tail geometry (plan 09, tail_span)", zero=_VALUE),

    # Aileron/flap planform geometry -- C210-37 (owner: "very similar
    # information" to the empennage forms). The rows keep their slices
    # (``aileron_loads``/``flap_loads`` -- the single-consumer pattern, no
    # schema move) but render on the Geometry page beside the empennage forms;
    # the load pages keep their per-page condition inputs (flap NG and the
    # slipstream band). Placed here so the sections sit with the other
    # planform forms in registry order.
    # Collapsed overrides of the drawn aileron (design note 69 D-69.7): each
    # half derives only where the ``aileron`` surface carries a hinge_line (the
    # split needs it); typed, the pair is warned apart from the drawn area past
    # the 1 % band (D-69.10, the hinge-halves precedent in validation.py).
    _E("aileron_loads.area_aft_hinge_sqft", _GEO, _ORIG,
       "AILERON SAAFT; blank derives from the aileron surface's hinge split "
       "(design note 69 D-69.7)", "aileron area aft of the hinge",
       derived_from=EXTERNAL + "the drawn aileron aft of its hinge_line "
       "(tail_geometry.control_surface_areas; aileron.aileron_hinge_areas)",
       governs=True, band=0.01, zero=_BLANK),
    _E("aileron_loads.area_fwd_hinge_sqft", _GEO, _ORIG,
       "AILERON SAFWD; blank derives from the aileron surface's hinge split "
       "(design note 69 D-69.7)", "aileron area forward of the hinge",
       derived_from=EXTERNAL + "the drawn aileron forward of its hinge_line "
       "(tail_geometry.control_surface_areas; aileron.aileron_hinge_areas)",
       governs=True, band=0.01, zero=_BLANK),
    # The aileron travel, all three deflections in one place (#374): the
    # SELECT DN override sat alone on the Aileron page, where the only
    # deflection widget was the one the aileron pressures never read.
    _E("aileron_loads.up_deflection_deg", _GEO, _ORIG, "AILERON AUPDEG. Drives the "
       "AILERON up-aileron load and pressure (23.455, deflection scheduled to VC/VD "
       "per CAM 3.222)", zero=_NEVER),
    _E("aileron_loads.down_deflection_deg", _GEO, _ORIG, "AILERON ADEG. Drives the "
       "AILERON down-aileron load and pressure (23.455, deflection scheduled to "
       "VC/VD per CAM 3.222), and is the default full-down deflection for the "
       "SELECT/ROLLING 23.349(b) steady-roll wing torsion when the SELECT field "
       "below is blank",
       "full-down aileron deflection", zero=_NEVER),
    _E("select_input.full_down_aileron_deg", _GEO, _ORIG, "SELECT full-down "
       "aileron DN, Ch 9. Used only by the SELECT/ROLLING 23.349(b) steady-roll "
       "wing torsion -- never by the aileron loads, which read ADEG above. Leave "
       "blank to follow ADEG; a typed value overrides the roll torsion only "
       "(#95, C210-22; #374)",
       "full-down aileron deflection",
       "aileron_loads.down_deflection_deg (blank derives from the AILERON travel; "
       "note 36 OV-2, C210-38 -- a typed disagreement warns, aileron_deflection_mismatch)",
       governs=True, zero=_BLANK),
    # A collapsed override of the drawn flap (design note 69 D-69.8); E is
    # not derived -- parked with its number (D-69.9, 02_parked.md).
    _E("flap_loads.flap_area_one_side_sqft", _GEO, _ORIG,
       "FLAPLOAD SF; blank derives from the flap surface's one-side area "
       "(design note 69 D-69.8)", "flap area, one side",
       derived_from=EXTERNAL + "the drawn flap's one-side planform area "
       "(tail_geometry.control_surface_areas; flap.flap_area_one_side_sqft)",
       governs=True, band=0.01, zero=_BLANK),
    _E("flap_loads.flap_chord_ratio", _GEO, _ORIG, "FLAPLOAD E", zero=_NEVER),
    _E("flap_loads.flap_deflection_deg", _GEO, _ORIG, "FLAPLOAD DELTA", zero=_NEVER),

    # geometry.landing_gear -- the G6b single source
    _E("geometry.landing_gear.tread_in", _GEO, _ORIG, "LANDLOAD TREAD", zero=_NEVER),
    _E("geometry.landing_gear.main_gear.attach", _GEO, _SLDS,
       "trunnion node, gear free body Step 10; load-bearing (G5, #98, C210-49): without it "
       "the leg's node is omitted from the free-free model and no ground case is delivered",
       supplied=True),
    _E("geometry.landing_gear.main_gear.axle_static", _GEO, _ORIG, "LANDLOAD static axle station"),
    _E("geometry.landing_gear.main_gear.axle_compressed", _GEO, _ORIG, "LANDLOAD compressed axle station"),
    _E("geometry.landing_gear.main_gear.axle_extended", _GEO, _ORIG, "LANDLOAD extended axle reference"),
    _E("geometry.landing_gear.main_gear.rolling_radius_in", _GEO, _ORIG, "LANDLOAD RM", zero=_NEVER),
    _E("geometry.landing_gear.main_gear.strut", _GEO, _ORIG, "LGFACTOR oleo/spring selector"),
    _E("geometry.landing_gear.main_gear.carrier", _GEO, _SLDS,
       "BODY|WING carrier, decision G-2; load-bearing (G5, #98, C210-49): None = not stated, "
       "the export assumes and warns rather than routes",
       supplied=True),
    _E("geometry.landing_gear.main_gear.weight_lb", _GEO, _SLDS,
       "leg weight, decision G-12a; load-bearing (G5, #98, C210-49): 0 derives half the "
       "MAIN-tagged weight rows' total (#384), and with none tagged the gear report's "
       "free body stays open (no inertia term)", "main leg mass",
       EXTERNAL + "the weight database (the rows tagged gear = main; half their total "
       "is one leg; #384)",
       supplied=True, governs=True, zero=_BLANK),
    _E("geometry.landing_gear.nose_gear.attach", _GEO, _SLDS,
       "trunnion node, gear free body Step 10; load-bearing (G5, #98, C210-49): without it "
       "the leg's node is omitted from the free-free model and no ground case is delivered",
       supplied=True),
    _E("geometry.landing_gear.nose_gear.axle_static", _GEO, _ORIG, "LANDLOAD static axle station"),
    _E("geometry.landing_gear.nose_gear.axle_compressed", _GEO, _ORIG, "LANDLOAD compressed axle station"),
    _E("geometry.landing_gear.nose_gear.axle_extended", _GEO, _ORIG, "LANDLOAD extended axle reference"),
    _E("geometry.landing_gear.nose_gear.rolling_radius_in", _GEO, _ORIG, "LANDLOAD RN", zero=_NEVER),
    _E("geometry.landing_gear.nose_gear.strut", _GEO, _ORIG, "LGFACTOR oleo/spring selector"),
    _E("geometry.landing_gear.nose_gear.carrier", _GEO, _SLDS,
       "BODY|WING carrier, decision G-2; load-bearing (G5, #98, C210-49): None = not stated, "
       "the export assumes and warns rather than routes",
       supplied=True),
    _E("geometry.landing_gear.nose_gear.weight_lb", _GEO, _SLDS,
       "leg weight, decision G-12a; load-bearing (G5, #98, C210-49): 0 derives the "
       "NOSE-tagged weight rows' total (#384), and with none tagged the gear report's "
       "free body stays open (no inertia term)", "nose leg mass",
       EXTERNAL + "the weight database (the rows tagged gear = nose; #384)",
       supplied=True, governs=True, zero=_BLANK),

    # ----------------------------------------------------------------- #
    # weight -- WTESTIMA / WTONECG / WTENV (weight_mass)
    # ----------------------------------------------------------------- #
    _E("weight.max_takeoff_weight_lb", _WT, _ORIG, "MTOW, every module's design weight", "max take-off weight",
       zero=_BLANK),
    _E("weight.max_landing_weight_lb", _WT, _ORIG, "MLW, LANDLOAD design landing weight", zero=_BLANK),
    _E("weight.inertia_basis", _WT, _SLDS,
       "where the checked manoeuvre (23.423(b)), side gust (23.443(c)) and engine-out (23.367) "
       "tail loads take the airplane's pitch and yaw inertia: 'distributed' (each payload "
       "case's own, from the distributed mass model) or 'rod_estimate' (the original program's; "
       "design note 86 D-86.9, #487)"),
    _E("weight.max_zero_fuel_weight_lb", _WT, _SLDS,
       "MZFW, the Part 25 zero-fuel design weight (25.321; design note 63 D-63.5): stored "
       "since v67, 0 = not entered; when entered the flight-case seed adds mzfw aft / "
       "mzfw fwd / full fuel aft with their loadings (#292). The original suite had no "
       "zero-fuel design weight", zero=_BLANK),
    _E("weight.estimation.airplane", _WT, _ORIG, "WTESTIMA airplane class"),
    _E("weight.estimation.engine_count", _WT, _ORIG, "WTESTIMA NOENGS; 0 -> the engine list's "
       "length (#385, note 36 OV-1): the count was typed beside the list with a caption "
       "asking the user to keep the two in step", "engine count",
       EXTERNAL + "len(Project.engines) (review N1 instance 3: concept_heavy 2 vs 0, which "
       "keeps its typed 2 as the override of an empty list)",
       governs=True, zero=_BLANK),
    _E("weight.estimation.max_continuous_hp", _WT, _ORIG, "WTESTIMA HP", "max continuous power",
       EXTERNAL + "sum of engines[].max_cont_hp (unless overridden -- see resolves)",
       resolves="The estimate correlates against the engine list's combined "
                "max-continuous power, not this field, unless the override "
                "switch beside it is set (or no engine states a rating).", zero=_BLANK),
    _E("weight.estimation.override_max_continuous_hp", _WT, _SLDS,
       "override switch: lets the horsepower entered here govern instead of the sum over the engine rows, a derivation "
       "sloads added and the original suite had no engine table for (#69)"),
    _E("weight.estimation.seats", _WT, _ORIG, "WTESTIMA SEATS", zero=_VALUE),
    _E("weight.estimation.crew", _WT, _SLDS,
       "crew aboard: sloads checks the FAR 23 seat limit against it and builds the loading from it; the original suite "
       "took a weight and asked nothing about who was in the airplane (Step E1)", zero=_VALUE),
    _E("weight.estimation.baggage_lb", _WT, _ORIG, "WTESTIMA BAG", zero=_VALUE),
    _E("weight.estimation.cruise_hours", _WT, _ORIG, "WTESTIMA HOURS", zero=_VALUE),
    _E("weight.estimation.pressurized", _WT, _ORIG, 'WTESTIMA P$ = "P"'),
    _E("weight.estimation.engine_weight_type", _WT, _ORIG,
       "WTESTIMA.BAS lines 230-290 installed-weight correlation, 'the two-letter codes of the "
       "original program' (RF/RT/TC/TP/LC) -- corrected from SLOADS building G5"),
    _E("weight.items[].name", _WT, _ORIG, "WTONECG item name"),
    _E("weight.items[].weight_lb", _WT, _ORIG, "WTONECG item weight", zero=_VALUE),
    _E("weight.items[].x", _WT, _ORIG, "WTONECG item station", zero=_VALUE),
    _E("weight.items[].y", _WT, _ORIG, "WTONECG item butt line", zero=_VALUE),
    _E("weight.items[].z", _WT, _ORIG, "WTONECG item waterline", zero=_VALUE),
    # Corrected building G5: these four were SLOADS, and Appendix A p137 settles
    # it. The item's own inertia is stored "in lb-in^2 (the units the original
    # data base stores)" and is added to WTONECG's parallel-axis transfer --
    # without it ga6's IXX comes out 66.7 slug-ft^2 against the printed 1201.527,
    # so the oracle the suite already passes *depends* on these being entered.
    _E("weight.items[].ixx", _WT, _ORIG, "WTONECG item inertia, 'the units the original data "
       "base stores'; Appendix A p137 IXX 1201.527 needs it", zero=_VALUE),
    _E("weight.items[].iyy", _WT, _ORIG, "WTONECG item inertia; Appendix A p137 IYY 2058.209", zero=_VALUE),
    _E("weight.items[].izz", _WT, _ORIG, "WTONECG item inertia; Appendix A p137 IZZ 3022.766", zero=_VALUE),
    _E("weight.items[].kind", _WT, _ORIG,
       "'Mirrors the data-base partition of WTONECG.BAS (empty / minimum-flight / discretionary)'; "
       "WTENV's discretionary envelope and Appendix A's 78 lb aft ballast need it"),
    _E("weight.items[].component", _WT, _SLDS,
       "component tag, plan 09 T-3. The original carried this by position -- BODYLOAD "
       "took its own fuselage item list -- so the tag is how the same question is asked "
       "here. Load-bearing (G5, review 2026-08-22 PB-2): untagged, the wing panel sits "
       "on the fuselage beam at 9 % of peak BODYLOAD shear", supplied=True),
    _E("weight.items[].consumable", _WT, _SLDS,
       "marks the item consumable so sloads can build fuel-burn loading states from the weight database; the original "
       "suite took one weight statement and no loading model (decision D-25)"),
    _E("weight.items[].usable_fuel", _WT, _SLDS,
       "marks fuel the engines can draw, wherever it sits, so the operating empty "
       "weight can leave it out (design note 67 D-67.10); the original suite wrote "
       "no mass model, so it never had to say which rows of the database were fuel"),
    _E("weight.items[].required_crew", _WT, _SLDS,
       "marks the required minimum crew (23.25(b)(2), 170 lb each) so a database "
       "with no crew in its minimum flight weight is warned (design note 75); the "
       "original suite's weight statement named its rows and never checked them"),
    _E("weight.items[].wing_fraction", _WT, _SLDS,
       "wing/body split of one row (plan 11, note 29 WF-2): `component` at finer grain, the "
       "same which-beam question BODYLOAD asked by position. Load-bearing (G5, #62): the "
       "DHC-8 fuel row is 86 % wing, and dropped it rides the fuselage beam whole",
       supplied=True, zero=_VALUE),
    _E("weight.items[].gear", _WT, _SLDS,
       "which landing-gear leg the row is part of (#384): MAIN rows are the pair, NOSE "
       "rows the one leg, and the Geometry page's leg weight derives from them when it "
       "is blank (gear_loads.leg_weight, G-12a). The original suite typed the leg's "
       "mass nowhere; a typed tag rather than a name match (note 63 OV-1)"),
    _E("weight.items[].carriage", _WT, _SLDS,
       "how the member that carries the row carries it (design note 63 D-63.3, design note "
       "86 D-86.6): blank is spread on the wing and tail and a point on the fuselage; PANEL "
       "on a fuselage row spreads it along the body outline (tag the shell, not the people "
       "or equipment). On the wing PANEL is "
       "spread by WINGINER's taper, POINT is a WINGINER concentrated mass at the row's own "
       "station -- the WINGINER `concentrated[]` entry the original asked for, now a tag on "
       "the one mass row instead of a second list. Load-bearing (G5): the Baron's engines, "
       "gear and fuel are POINT rows, and as PANEL they would be smeared along the span",
       supplied=True),
    _E("weight.items[].tank", _WT, _SLDS,
       "the fuel tank (Geometry page) this row's fuel is in: the tank gives the row its "
       "station and butt line and spreads it along the wing or body, and the row keeps its "
       "waterline (design note 86 D-86.15). Blank is a point where entered, as the original "
       "suite's one concentrated weight was"),
    _E("weight.envelope.gross_weight", _WT, _ORIG, "WTENV gross weight", "max take-off weight",
       "weight.max_takeoff_weight_lb (blank derives from the MTOW SSOT, note 36 OV-2; C210-13)",
       governs=True, zero=_BLANK),
    _E("weight.envelope.mac", _WT, _ORIG, "WTENV MAC", "wing MAC",
       EXTERNAL + "derived_geometry from the planform (Optional override here)",
       governs=True, zero=_BLANK),
    _E("weight.envelope.xlemac", _WT, _ORIG, "WTENV LEMAC station", "wing XLEMAC",
       EXTERNAL + "derived_geometry from the planform (Optional override here; the mac_reference "
       "pair, note 36 / C210-13)",
       governs=True, zero=_BLANK),
    _E("weight.envelope.fwd_gross_pct_mac", _WT, _ORIG, "WTENV forward gross CG limit", zero=_NEVER),
    _E("weight.envelope.aft_gross_pct_mac", _WT, _ORIG, "WTENV aft gross CG limit", zero=_NEVER),
    _E("weight.envelope.fwd_regardless_pct_mac", _WT, _ORIG, "WTENV forward-regardless CG limit", zero=_NEVER),
    _E("weight.envelope.fwd_regardless_weight", _WT, _ORIG, "WTENV forward-regardless weight", zero=_NEVER),
    _E("weight.envelope.fuselage_nose_x", _WT, _ORIG, "WTENV nose station", "fuselage nose station",
       EXTERNAL + "the fuselage outline (all-or-nothing pair with tail_x, weight_envelope."
       "_fuselage_extent; note 36 / C210-13)",
       governs=True, zero=_BLANK),
    _E("weight.envelope.fuselage_tail_x", _WT, _ORIG, "WTENV tail station", "fuselage tail station",
       EXTERNAL + "the fuselage outline (all-or-nothing pair with nose_x, weight_envelope."
       "_fuselage_extent; note 36 / C210-13)",
       governs=True, zero=_BLANK),
    _E("weight.envelope.wing_surface", _WT, _SLDS,
       "names which surface of sloads' multi-surface planform this step reads; the original suite had one wing and "
       "needed no selector (standing ruling)"),
    # The *grid* is Step D5's consolidation, but the cases themselves are not:
    # "the four corners of the WTENV weight-cg envelope (FLTLOADS.BAS prompts for
    # four per configuration)". So the numbers are ORIGINAL and only the columns
    # carrying what the original expressed positionally are sloads' (G5).
    _E("weight.cg_cases[].name", _WT, _SLDS,
       "case selector, Step D5; structurally required", supplied=True),
    _E("weight.cg_cases[].role", _WT, _SLDS,
       "LANDLOAD's three loadings (UG fig 18.2), positional in the original, a column here (G-3a). "
       "Load-bearing (G5): without it LANDLOAD has no GROUND cases and does not run. "
       "The role only assigns the case to its slot -- nothing checks the numbers "
       "against the tag, so a heavy-aft case tagged fwd_light is consumed in the "
       "light-forward slot without complaint (#94, C210-14)", supplied=True),
    _E("weight.cg_cases[].weight_lb", _WT, _ORIG, "FLTLOADS.BAS prompts for four CG cases", zero=_NEVER),
    _E("weight.cg_cases[].xcg", _WT, _ORIG, "FLTLOADS.BAS CG station of the case", zero=_VALUE),
    _E("weight.cg_cases[].zcg", _WT, _ORIG, "FLTLOADS.BAS CG waterline of the case", zero=_VALUE),
    _E("weight.cg_cases[].analyses", _WT, _SLDS,
       "which analyses use this case, Step D5 -- the original recorded it by which program's screen "
       "the case was typed into. Load-bearing (G5): the default {FLIGHT} loses every ground case",
       supplied=True),
    # The case's loading (decision D-25; the mass state of every inertia load,
    # design note 63 D-63.1). A record inside a list row, entered on the case
    # itself since #290 (D-63.9); the JSON alone before that.
    _E("weight.cg_cases[].loading.aboard", _WT, _SLDS,
       "which discretionary weight items are aboard for this case (decision D-25b): the "
       "loading is the mass state every inertia load reads (design note 63 D-63.1), and "
       "the original suite had no such statement -- FLTLOADS took a weight and a CG"),
    _E("weight.cg_cases[].loading.fractions", _WT, _SLDS,
       "how full each consumable or part-filled discretionary row aboard is, (0, 1] "
       "(decision D-25b, design note 63 D-63.5): a part-full tank keeps its station, "
       "a clipped hold keeps its place; 1 is whole and is not written"),
    _E("weight.cg_cases[].loading.ballast.name", _WT, _SLDS, _BALLAST_BASIS + " -- its name"),
    _E("weight.cg_cases[].loading.ballast.weight_lb", _WT, _SLDS, _BALLAST_BASIS + " -- its weight", zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.x", _WT, _SLDS, _BALLAST_BASIS + " -- its station", zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.y", _WT, _SLDS, _BALLAST_BASIS + " -- its butt line", zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.z", _WT, _SLDS,
       _BALLAST_BASIS + " -- its waterline, required because the case's zcg is checked against it (D-25a)",
          zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.ixx", _WT, _SLDS, _BALLAST_BASIS + " -- its own roll inertia", zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.iyy", _WT, _SLDS, _BALLAST_BASIS + " -- its own pitch inertia",
       zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.izz", _WT, _SLDS, _BALLAST_BASIS + " -- its own yaw inertia", zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.kind", _WT, _SLDS,
       _BALLAST_BASIS + " -- its kind, which must be discretionary (D-25 semantics 3)"),
    _E("weight.cg_cases[].loading.ballast.component", _WT, _SLDS,
       _BALLAST_BASIS + " -- the component that carries it, the fuselage as a rule"),
    _E("weight.cg_cases[].loading.ballast.consumable", _WT, _SLDS,
       _BALLAST_BASIS + " -- whether it burns off, which ballast does not"),
    _E("weight.cg_cases[].loading.ballast.usable_fuel", _WT, _SLDS,
       _BALLAST_BASIS + " -- whether it is usable fuel, which ballast is not "
       "(design note 67 D-67.10)"),
    _E("weight.cg_cases[].loading.ballast.wing_fraction", _WT, _SLDS,
       _BALLAST_BASIS + " -- the share of it the wing carries (design note 29 WF-3)", zero=_VALUE),
    _E("weight.cg_cases[].loading.ballast.carriage", _WT, _SLDS,
       _BALLAST_BASIS + " -- PANEL or POINT on the wing (design note 63 D-63.3)"),
    _E("weight.cg_cases[].loading.ballast.gear", _WT, _SLDS,
       _BALLAST_BASIS + " -- which gear leg it is part of, which ballast never is (#384)"),
    _E("weight.cg_cases[].loading.ballast.required_crew", _WT, _SLDS,
       _BALLAST_BASIS + " -- whether it is required crew, which ballast never is (design note 75)"),

    # ----------------------------------------------------------------- #
    # speeds -- STRSPEED + MACHLIM (structural_speeds)
    # ----------------------------------------------------------------- #
    _E("speeds.category", _SPD, _ORIG, "STRSPEED category, UG Table 7.1"),
    _E("weight.cg_cases[].loading.ballast.tank", _WT, _SLDS,
       "the ballast row is a weight-database row like any other, so it carries the fuel-tank "
       "name too; ballast is not fuel and names none (design note 86 D-86.15)"),
    _E("certification_basis", _SPD, _SLDS,
       "the certification basis (design note 80): part25 adds the Part 25 rows sloads builds "
       "(sloads.basis.PART25_ROWS) and every deliverable states which; the FAR 23 suite this GUI "
       "replicates has no such choice"),
    _E("speeds.weight_lb", _SPD, _ORIG, "STRSPEED design weight W; 0 -> MTOW (design note 71 "
       "D-71.2, note 36 OV-1); a typed value governs and is warned "
       "(mtow_representation_drift)", "max take-off weight",
       "weight.max_takeoff_weight_lb (MTOW SSOT G-14; the collapsed override of it since "
       "v80 -- until then STRSPEED read this copy verbatim, note 33 DS-6/2.3)",
       governs=True, zero=_BLANK),
    # The one conditionally-governing copy (#36, corrected by #70 / PB-17). STRSPEED
    # resolves the ``speeds.wing_surface`` **planform** and reaches this field only
    # when the geometry carries no such surface. The owner named here was
    # ``geometry.parametric.wing_area_sqft`` -- a different quantity, which the
    # disabled widget then displayed: 500.0 against the 497.75 STRSPEED used on
    # concept_regional_jet, and unrelated numbers on a hand-typed project. The owner
    # is not a field at all, so it is external, and the value shown comes from the
    # same resolver the calc calls (:data:`EXTERNAL_VALUES`).
    _E("speeds.wing_area_sqft", _SPD, _ORIG, "STRSPEED S (W/S)", "wing reference area",
       EXTERNAL + "wing planform (the WINGGEOM integral over speeds.wing_surface -- #70)",
       resolves="STRSPEED integrates that planform whenever the surface exists, "
                "and reads this field only when it does not -- so it is disabled "
                "while there is a planform, and live when there is none.", zero=_BLANK),
    _E("speeds.wing_surface", _SPD, _SLDS,
       "names which surface of sloads' multi-surface planform this step reads; the original suite had one wing and "
       "needed no selector (standing ruling)"),
    _E("speeds.vh_kt", _SPD, _ORIG, "STRSPEED VH, max level speed", zero=_BLANK),
    _E("speeds.shoulder_altitude_ft", _SPD, _ORIG,
       "STRSPEED MC/MD altitude; MACHLIM first row (one home since v55, #52)", zero=_VALUE),
    # The chosen speeds are optional overrides of computed regulatory minimums
    # (#94, C210-16): enter a value if you have one; blank uses the computed
    # minimum, and a value below the minimum is overridden (raised) to it.
    _E("speeds.chosen_vc", _SPD, _ORIG,
       "STRSPEED chosen VC, Appendix A p159 -- blank uses the computed 23.335(a) "
       "minimum; a value below the minimum is raised to it", zero=_BLANK),
    _E("speeds.chosen_vd", _SPD, _ORIG,
       "STRSPEED chosen VD, Appendix A p159 -- blank uses the computed 23.335(b) "
       "minimum; a value below the minimum is raised to it", zero=_BLANK),
    _E("speeds.chosen_va", _SPD, _ORIG,
       "STRSPEED chosen VA, Appendix A p159 -- blank uses the computed 23.335(c) "
       "minimum (VS*sqrt(n)); a value below the minimum is raised to it", zero=_BLANK),
    _E("speeds.chosen_vf", _SPD, _ORIG,
       "STRSPEED chosen VF, Appendix A p159 -- the 23.345 *design* wing-flap speed "
       "(>= max(1.4*VS, 1.8*VSF)), the structural speed for flaps-extended cases, "
       "not the operating placard VFE (which must be <= VF). Blank uses the "
       "computed minimum; a value below it is raised", zero=_BLANK),
    _E("speeds.chosen_n", _SPD, _ORIG, "STRSPEED chosen n, Appendix A p159", zero=_BLANK),
    _E("speeds.chosen_nneg", _SPD, _ORIG, "STRSPEED chosen negative n, Appendix A p159", zero=_BLANK),
    _E("speeds.mach_limit.max_operating_altitude_ft", _SPD, _ORIG, "MACHLIM ceiling", zero=_VALUE),
    _E("speeds.mach_limit.increment_ft", _SPD, _ORIG, "MACHLIM altitude step", zero=_NEVER),
    _E("speeds.occupants", _SPD, _SLDS,
       "occupants: sloads checks FAR 23 applicability (the nine-seat limit) from it; the original suite assumed the "
       "category and asked nothing (Step E1)", zero=_BLANK),
    _E("speeds.vd_basis", _SPD, _SLDS,
       "chooses which 25.335(b) route sets VD -- a Part 25 supplemental case sloads offers, for which the FAR 23 suite "
       "has no rule (F25-2)"),
    _E("speeds.mach_margin_min", _SPD, _SLDS,
       "the minimum Mach margin 25.335(b)(2) requires: a Part 25 supplemental input, outside the FAR 23 suite's speed "
       "rules entirely (F25-2)", zero=_BLANK),
    _E("speeds.mach_margin_basis", _SPD, _SLDS,
       "states which rational analysis the Mach margin rests on, as 25.335(b)(2) requires; Part 25 supplemental, "
       "unknown to the FAR 23 suite (F25-2)"),
    _E("speeds.vb_kt", _SPD, _SLDS,
       "rough-air speed VB under 25.335(d) -- a Part 25 supplemental speed the FAR 23 suite does not define (F25-2); "
       "ordering check only: warned at or above VC, and read by no load calculation",
          zero=_BLANK),
    _E("speeds.no_yellow_arc", _SPD, _SLDS,
       "suppresses the yellow arc on the placard sloads generates; the original suite printed the speeds and no "
       "placard to mark (M2-10)"),
    _E("speeds.target_vne", _SPD, _SLDS,
       "an operational target speed sloads compares the computed placard against and reports advisory only -- it sets "
       "no load; the original suite printed the computed speeds alone (M2-10)", zero=_BLANK),
    _E("speeds.target_vno", _SPD, _SLDS,
       "an operational target speed sloads compares the computed placard against and reports advisory only -- it sets "
       "no load; the original suite printed the computed speeds alone (M2-10)", zero=_BLANK),
    _E("speeds.target_vmo", _SPD, _SLDS,
       "an operational target speed sloads compares the computed placard against and reports advisory only -- it sets "
       "no load; the original suite printed the computed speeds alone (M2-10)", zero=_BLANK),
    _E("speeds.target_mmo", _SPD, _SLDS,
       "an operational target speed sloads compares the computed placard against and reports advisory only -- it sets "
       "no load; the original suite printed the computed speeds alone (M2-10)", zero=_BLANK),
    _E("speeds.target_vfe", _SPD, _SLDS,
       "an operational target speed sloads compares the computed placard against and reports advisory only -- it sets "
       "no load; the original suite printed the computed speeds alone (M2-10)", zero=_BLANK),

    # ----------------------------------------------------------------- #
    # aero_coeffs -- FLTLOADS coefficient sets (aero_coefficients)
    # ----------------------------------------------------------------- #
    _E("aero_coeffs.clmax_clean", _AERO, _ORIG, "STRSPEED/FLTLOADS CLmax, UG p7-5",
       "clean positive stall CL", zero=_NEVER),
    _E("aero_coeffs.clmax_clean_neg", _AERO, _ORIG, "FLTLOADS negative stall line",
       "clean negative stall CL", zero=_VALUE),
    _E("aero_coeffs.clmax_flap", _AERO, _ORIG, "STRSPEED/FLTLOADS flapped CLmax, UG p7-5",
       "flapped positive stall CL", zero=_BLANK),
    _E("aero_coeffs.cruise.name", _AERO, _SLDS,
       "set selector (standing ruling); structurally required", supplied=True),
    _E("aero_coeffs.cruise.lift", _AERO, _ORIG, "FLTLOADS C0..C4"),
    _E("aero_coeffs.cruise.drag", _AERO, _ORIG, "FLTLOADS D0..D4"),
    _E("aero_coeffs.cruise.moment", _AERO, _ORIG, "FLTLOADS M0..M4"),
    # The per-set stall CLs are the FLTLOADS balance clamp; blank inherits the
    # CLmax trio through ``normalize()``'s fill-through -- shipped mechanism,
    # registered here (note 36, OV-3; the C210-15 ruling). Enter one only to
    # reproduce a deck that clamps at a different value (ga6: 1.41 vs 1.4068).
    _E("aero_coeffs.cruise.stall_cl", _AERO, _ORIG, "FLTLOADS set stall CL",
       "clean positive stall CL",
       "aero_coeffs.clmax_clean (blank inherits via normalize(); note 36 OV-3, C210-15)",
       governs=True, zero=_NEVER),
    _E("aero_coeffs.cruise.neg_stall_cl", _AERO, _ORIG, "FLTLOADS set negative stall CL",
       "clean negative stall CL",
       "aero_coeffs.clmax_clean_neg (blank inherits via normalize(); note 36 OV-3, C210-15)",
       governs=True, zero=_NEVER),
    _E("aero_coeffs.cruise.flaps_down", _AERO, _ORIG, "FLTLOADS configuration flag"),
    _E("aero_coeffs.flaps_down.name", _AERO, _SLDS,
       "set selector (standing ruling); structurally required", supplied=True),
    _E("aero_coeffs.flaps_down.lift", _AERO, _ORIG, "FLTLOADS C0..C4"),
    _E("aero_coeffs.flaps_down.drag", _AERO, _ORIG, "FLTLOADS D0..D4"),
    _E("aero_coeffs.flaps_down.moment", _AERO, _ORIG, "FLTLOADS M0..M4"),
    _E("aero_coeffs.flaps_down.stall_cl", _AERO, _ORIG, "FLTLOADS set stall CL",
       "flapped positive stall CL",
       "aero_coeffs.clmax_flap (blank inherits via normalize(); note 36 OV-3, C210-15)",
       governs=True, zero=_NEVER),
    # flaps_down.neg_stall_cl stays a plain row (note 36 OV-3): there is no
    # clmax_flap_neg for it to inherit from -- the documented #81 gap, which
    # validation warns about rather than guessing.
    _E("aero_coeffs.flaps_down.neg_stall_cl", _AERO, _ORIG, "FLTLOADS set negative stall CL", zero=_VALUE),
    _E("aero_coeffs.flaps_down.flaps_down", _AERO, _ORIG, "FLTLOADS configuration flag"),
    _E("aero_coeffs.fuselage_moment.enabled", _AERO, _SLDS,
       "the Munk slender-body pitching-moment increment sloads adds when it balances the whole airplane; the suite's "
       "tail balance carried no body moment (Step G4)"),
    _E("aero_coeffs.fuselage_moment.d_cm_dalpha", _AERO, _SLDS,
       "the Munk slender-body pitching-moment increment sloads adds when it balances the whole airplane; the suite's "
       "tail balance carried no body moment (Step G4)", zero=_VALUE),
    _E("aero_coeffs.power_cases", _AERO, _SLDS,
       "the power states the flight cases are delivered in -- 'off' (zero thrust, the suite's only state) or "
       "'off_and_on' (each flaps-up V-n point also re-balanced at rated maximum-continuous thrust, 14 CFR "
       "25.321(b); design note 21 P-18, #226)"),
    _E("aero_coeffs.lateral_body_aero.enabled", _AERO, _SLDS,
       "lumped lateral body aerodynamics -- side force and yawing moment per sideslip -- for sloads' own lateral "
       "balance, which the original suite did not form (L-7)"),
    _E("aero_coeffs.lateral_body_aero.cy_beta", _AERO, _SLDS,
       "lumped lateral body aerodynamics -- side force and yawing moment per sideslip -- for sloads' own lateral "
       "balance, which the original suite did not form (L-7)", zero=_BLANK),
    _E("aero_coeffs.lateral_body_aero.cn_beta", _AERO, _SLDS,
       "lumped lateral body aerodynamics -- side force and yawing moment per sideslip -- for sloads' own lateral "
       "balance, which the original suite did not form (L-7)", zero=_BLANK),

    # ----------------------------------------------------------------- #
    # flight_loads -- FLTLOADS (flight_envelope); the M2-6 derived copies
    # ----------------------------------------------------------------- #
    _E("flight_loads.altitudes_ft", _VN, _ORIG,
       "FLTLOADS envelope altitudes -- the cruise set balances at every entry; "
       "the flaps-down envelope runs at sea level only (FLTLOADS.BAS line 3000)"),
    # Not "the gust/manoeuvre matrix", which is what this row said until PB-22:
    # ``mn`` is the Mach number the aero coefficients were *measured* at (~0.1;
    # FLTLOADS.BAS line 138, ``FlightLoadsInput``), and the help tooltip is
    # built from this string, so the one field on the page whose name gives no
    # clue was the one field whose help named a different quantity.
    _E("flight_loads.mn", _VN, _ORIG,
       "FLTLOADS coefficient Mach number — the Mach the aero-coefficient sets "
       "were obtained at (typically ~0.1), not a design Mach", zero=_VALUE),
    # The h-tail centre-of-pressure fuselage stations (#94, C210-20): flaps up
    # the CP sits well forward on the tail, flaps down it moves aft. The page
    # shows a computed suggestion from the empennage record beside the fields
    # (oracle_app.form.GROUP_NOTES); the user still types the value.
    _E("flight_loads.xtc", _VN, _ORIG,
       "FLTLOADS tail CP, cruise -- h-tail centre-of-pressure fuselage station, "
       "flaps up (cruise/clean): CP well forward on the tail, ~5% of tail MAC", zero=_VALUE),
    _E("flight_loads.xtf", _VN, _ORIG,
       "FLTLOADS tail CP, flapped -- h-tail centre-of-pressure fuselage station, "
       "flaps down (VF/landing): CP moves aft, ~25% of tail MAC", zero=_VALUE),

    # select_input -- SELECT beyond the V-n matrix. All three rows moved off
    # the V-n page to the page their *quantity* belongs to (#95, C210-22
    # display groups): the section cm with the aero data, the wing weight with
    # the weight data. The full-down aileron sits with the aileron travel on
    # the Geometry page (#374), not here.
    _E("select_input.basic_airfoil_cm", _AERO, _ORIG, "SELECT basic airfoil CM, Ch 9 "
       "(the bare section cm at zero aileron for the 23.349(b) roll torsion -- "
       "not the airplane-less-tail M0 beside it; #95, C210-22)", zero=_VALUE),
    _E("select_input.wing_weight_lb", _WT, _ORIG, "SELECT wing weight, Ch 9; a weight "
       "quantity, edited with the weight data (#95, C210-22 -- the 0 -> 0.09*MTOW "
       "fallback was undisclosed on the page)",
       derived_from=EXTERNAL + "the weight data base's wing group empty weight -- the "
       "EMPTY-kind rows the wing reacts, both sides (select.derived_wing_weight, "
       "#385) -- else the Ch 9 statistical stand-in 0.09 x MTOW when no row is "
       "wing-carried; ga6_normal types the stand-in (306 lb) because Appendix A's "
       "fuselage conditions are computed with it",
       governs=True, zero=_BLANK),

    # ----------------------------------------------------------------- #
    # aero -- AIRLOADS/AIRLOAD4/TAU per-surface inputs (wing_loads)
    # ----------------------------------------------------------------- #
    _E("aero.surfaces[].name", _WING, _SLDS,
       "row selector -- pairs the row with its geometry planform; load-bearing (G5, #98): "
       "an unmatched name leaves the surface on its seeded defaults (note 36 OV-8)",
       supplied=True),
    _E("aero.surfaces[].section_slope", _WING, _ORIG,
       "AIRLOADS mo -- the 2-D airfoil *section* lift-curve slope per degree "
       "(typical 0.105-0.110), NOT the aero page's C1: C1 is the 3-D "
       "airplane-less-tail slope, already reduced for finite AR, so entering it "
       "here double-counts the aspect-ratio reduction (#94, C210-28)", zero=_NEVER),
    _E("aero.surfaces[].profile_drag", _WING, _ORIG, "AIRLOADS CDO(Y)"),
    _E("aero.surfaces[].section_cm", _WING, _ORIG, "AIRLOADS CM(Y)"),
    _E("aero.surfaces[].twist", _WING, _ORIG, "AIRLOADS zero-lift angle(Y)"),
    _E("aero.surfaces[].taper_ratio", _WING, _ORIG, "TAU taper ratio", "surface taper ratio",
       EXTERNAL + "the paired planform's tip/centreline chord (derived_geometry."
       "taper_ratio_from_planform; note 36 OV-2, C210-31 owner directive)",
       governs=True, zero=_BLANK),
    _E("aero.surfaces[].tip_ratio", _WING, _ORIG, "TAU rounded-tip ratio", "surface rounded-tip ratio",
       EXTERNAL + "the paired surface's tip_cap_width_in / semi-span (derived_geometry."
       "tip_ratio_from_planform; note 36 OV-4)",
       governs=True, zero=_BLANK),
    _E("aero.surfaces[].tau", _WING, _ORIG, "TAU output, enterable as an override", zero=_VALUE),
    _E("aero.surfaces[].target_cl", _WING, _ORIG, "AIRLOADS evaluation CL", zero=_NEVER),
    _E("aero.surfaces[].sweep_deg", _WING, _ORIG, "AIRLOAD4 sweepback", zero=_VALUE),
    _E("aero.surfaces[].design_mach", _WING, _ORIG, "AIRLOAD4 high-Mach branch", zero=_VALUE),
    # The landing run's own three tables (design note 89 D-89.1, #491).
    _E("aero.surfaces[].flaps_down.profile_drag", _WING, _ORIG,
       "AIRLOADS CDO(Y), landing configuration (Ref 1 p. 49; Appendix A p. 175)"),
    _E("aero.surfaces[].flaps_down.section_cm", _WING, _ORIG,
       "AIRLOADS CM(Y), landing configuration (Ref 1 p. 49; Appendix A p. 175)"),
    _E("aero.surfaces[].flaps_down.twist", _WING, _ORIG,
       "AIRLOADS zero-lift angle(Y), landing configuration (Ref 1 p. 51; Appendix A p. 173)"),

    # wing_mass -- WINGINER (wing_loads)
    _E("wing_mass.surface", _WING, _SLDS,
       "names which surface of sloads' multi-surface planform this step reads; the original suite had one wing and "
       "needed no selector (standing ruling)"),
    _E("wing_mass.panel_weight_override_lb", _WT, _ORIG, "WINGINER panel weight",
       "wing panel weight",
       EXTERNAL + "half the WING-tagged PANEL items of weight.items "
       "(mass_distribution.derived_panel_weight; design note 63 D-63.2 -- the original "
       "entered the panel weight, sloads derives it from the one mass model)",
       governs=True,
       resolves="WINGINER integrates the derived value whenever this is blank, and "
                "this field verbatim when it is set -- note 50's OV-1 override shape, "
                "so it stays live and is never disabled.", zero=_BLANK),
    _E("wing_mass.inboard_rib_y", _WT, _ORIG, "WINGINER inboard rib station", zero=_VALUE),
    _E("wing_mass.tip_root_density_ratio", _WT, _ORIG, "WINGINER tip/root density ratio", zero=_VALUE),
    _E("wing_mass.cases[].name", _WING, _ORIG,
       "WINGINER.BAS 1660-1710 case name: the label of a wing condition SELECT "
       "picked (PHAA, TORS, ACRL). 0 rows = every SELECT wing condition; entered "
       "rows keep only the conditions they name (design note 63 D-63.7). The load "
       "factors, CL and speed are the V-n point's and are not entered (design "
       "note 92 D-92.7)"),
    _E("wing_mass.cases[].unbal_moment", _WING, _ORIG, "WINGINER.BAS 1660-1710 unbalanced moment", zero=_BLANK),
    _E("wing_mass.cases[].cg", _WING, _SLDS,
       "the mass state the case's inertia is built from -- a FLIGHT weight/CG case whose "
       "loading supplies WINGINER's panel and point masses (design note 63 D-63.6); blank "
       "resolves to the referenced V-n point's CG case, then to the selected condition of "
       "the same label. The original distributed one project-wide mass list at every case"),

    # fuselage_mass -- NETLOADS / Ch 15 (fuselage_loads)
    _E("geometry.fuselage.beam_waterline_z", _GEO, _ORIG,
       "Ch 15 reference waterline -- **the fuselage LRA waterline the exported "
       "beam model runs on** (owner, 2026-09-07; `derived_geometry.fuselage_lra`, "
       "section-centre line as the fallback). ``fuselage_mass.ref_waterline`` "
       "until v80 (design note 71 D-71.7): where the body beam sits is geometry, "
       "entered with the outline it belongs to. The Ch 15 vertical solve still "
       "ignores it: this places the beam, it does not load it", zero=_VALUE),
    _E("fuselage_mass.stations[].x", _WT, _ORIG, "Ch 15 station", zero=_VALUE),
    _E("fuselage_mass.stations[].weight_lb", _WT, _ORIG, "Ch 15 station weight", zero=_VALUE),
    _E("fuselage_mass.stations[].y", _WT, _SLDS,
       "butt line the station's lumped mass acts at (v62) -- blank derives from "
       "the item database's own weight-weighted centroid; where the mass is, not "
       "where the beam is", zero=_VALUE),
    _E("fuselage_mass.stations[].z", _WT, _SLDS,
       "waterline the station's lumped mass acts at (v62) -- blank derives from "
       "the item database's own weight-weighted centroid; distinct from "
       "geometry.fuselage.beam_waterline_z, which places the beam that carries it", zero=_VALUE),
    _E("fuselage_mass.stations_are_override", _WT, _SLDS,
       "override switch: lets the fuselage stations entered here govern instead of the weight database's own "
       "centroids, a derivation sloads added (v62)"),

    # ----------------------------------------------------------------- #
    # Control-surface pages. The span-station fields are NOT .BAS inputs:
    # PROGRAM_SPEC says AILERON's only upstream input per UG Table 2.2 is the
    # deflections + areas; the stations feed the sbeam control-surface bridge.
    # ----------------------------------------------------------------- #
    _E("aileron_loads.surface", _AIL, _SLDS,
       "names which surface of sloads' multi-surface planform this step reads; the original suite had one wing and "
       "needed no selector (standing ruling)"),
    _E("aileron_loads.inboard_y_in", _AIL, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)", zero=_BLANK),
    _E("aileron_loads.outboard_y_in", _AIL, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)", zero=_BLANK),
    _E("aileron_loads.hinges_span_in", _AIL, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)"),
    _E("aileron_loads.actuator_span_in", _AIL, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)", zero=_VALUE),
    _E("flap_loads.surface", _FLAP, _SLDS,
       "names which surface of sloads' multi-surface planform this step reads; the original suite had one wing and "
       "needed no selector (standing ruling)"),
    _E("flap_loads.gust_load_factor", _FLAP, _ORIG, "FLAPLOAD NG",
       "flaps-extended gust load factor",
       EXTERNAL + "the flight envelope's GUST VF corner factor (flight_envelope.gust_at_vf, "
       "bit-for-bit the envelope's own number; note 36 OV-6, C210-39 owner directive)",
       governs=True, zero=_BLANK),
    # Both place the 23.457(b) slipstream band; the term that uses the band is
    # driven by the engine record, so the basis says so where it is entered (#83).
    _E("flap_loads.nacelle_frontal_area_sqft", _FLAP, _ORIG,
       "FLAPLOAD AF (slipstream band; the slipstream needs an engine record's "
       "power + propeller diameter, entered on Engine Mount Loads)", zero=_VALUE),
    _E("flap_loads.engine_butt_line_in", _FLAP, _ORIG,
       "FLAPLOAD BLPROP (slipstream band; the slipstream needs an engine record's "
       "power + propeller diameter, entered on Engine Mount Loads)", zero=_VALUE),
    _E("flap_loads.inboard_y_in", _FLAP, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)", zero=_BLANK),
    _E("flap_loads.outboard_y_in", _FLAP, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)", zero=_BLANK),
    _E("flap_loads.hinges_span_in", _FLAP, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)"),
    _E("flap_loads.actuator_span_in", _FLAP, _SLDS,
       "control-surface geometry sloads needs to bridge hinge and actuator loads onto the sbeam beam model; the "
       "original suite printed loads and built no structural model (note 56)", zero=_VALUE),
    _E("tab_loads.tabs[].surface", _TAB, _SLDS,
       "row selector -- host surface; load-bearing (G5, #98, C210-46): picks the case-ID "
       "band, the exported component tag and the BL-vs-WL reading of station_in",
       supplied=True),
    _E("tab_loads.tabs[].area_sqft", _TAB, _ORIG, "TABLOADS STAB", zero=_IF_ENTERED),
    _E("tab_loads.tabs[].mac_in", _TAB, _ORIG, "TABLOADS MACTAB", zero=_IF_ENTERED),
    _E("tab_loads.tabs[].airfoil_chord_in", _TAB, _ORIG, "TABLOADS CAIRFOIL", zero=_IF_ENTERED),
    _E("tab_loads.tabs[].deflection_deg", _TAB, _ORIG, "TABLOADS DELTATAB", zero=_IF_ENTERED),
    _E("tab_loads.tabs[].station_in", _TAB, _ORIG, "TABLOADS BL/WL of the tab MAC", zero=_VALUE),

    # ----------------------------------------------------------------- #
    # engines -- ENGLOADS (engine_mount)
    # ----------------------------------------------------------------- #
    _E("engines[].engine_designation", _ENG, _ORIG, "ENGLOADS engine designation"),
    _E("engines[].engine_type", _ENG, _ORIG,
       "ENGLOADS reciprocating/turbine branch; every field of both branches (ENGTORQ, CRUZTORQ, "
       "DT, CYL) is ORIGINAL here, so the switch between them is -- corrected building G5"),
    # The location fields -- mounted_on, engine_cg, prop_cg, the thrust line
    # and prop_diameter_in -- render on the Geometry page's Engines section
    # (design note 69 D-69.13, #380) and are declared there, in page order.
    # ``prop_direction`` is a sense, not a place, so it stays here (G-53.7's
    # provenance line carries the sign convention where it is entered).
    _E("engines[].prop_direction", _ENG, _SLDS,
       "propeller rotation: positive is clockwise seen from the pilot's seat "
       "(design note 53, D-53.4). A propeller turning clockwise from the seat "
       "delivers a counter-clockwise reaction torque to the airframe. G5: "
       "omitted, a counter-clockwise engine's every torque is published with "
       "the wrong sign", supplied=True),
    _E("engines[].engine_weight_lb", _ENG, _ORIG, "ENGLOADS ENGWT", "engine mass",
       EXTERNAL + "the weight database (decision D-25 mass SSOT; review N1 instance 5: regional jet 300 lb apart)",
       governs=True, zero=_BLANK),
    _E("engines[].hub_weight_lb", _ENG, _ORIG, "ENGLOADS HUBWT", zero=_VALUE),
    _E("engines[].prop_weight_lb", _ENG, _ORIG, "ENGLOADS PROPWT", "propeller mass",
       EXTERNAL + "the weight database (the prop_mass_item row; note 36 OV-7, C210-41)",
       governs=True, zero=_BLANK),
    _E("engines[].engine_mass_item", _GEO, _SLDS,
       "weight-database row selector, note 36 OV-7 (the D-25 mass SSOT linkage, stated where "
       "it is consumed; blank = no derivation, a name matching no row is refused). "
       "Load-bearing (G5) since v80 (design note 71 D-71.3): every fixture's engine weight "
       "derives from the row, so without the link ENGLOADS has no engine mass",
       supplied=True),
    _E("engines[].prop_mass_item", _GEO, _SLDS,
       "weight-database row selector, note 36 OV-7 (the propeller half of the linkage). "
       "Load-bearing (G5) since v80 (design note 71 D-71.3): the propeller weight derives "
       "from the row", supplied=True),
    _E("engines[].prop_designation", _ENG, _ORIG, "ENGLOADS propeller designation"),
    _E("engines[].prop_blades", _ENG, _ORIG, "ENGLOADS NOBLADES", zero=_IF_ENTERED),
    _E("engines[].prop_inertia", _ENG, _SLDS,
       "measured propeller polar inertia, overriding the value sloads estimates from weight and diameter; the original "
       "suite asked for neither (Step C5)", zero=_BLANK),
    _E("engines[].cylinders", _ENG, _ORIG, "ENGLOADS CYL", zero=_BLANK),
    _E("engines[].takeoff_hp", _ENG, _ORIG, "ENGLOADS TOHP", zero=_BLANK),
    _E("engines[].takeoff_rpm", _ENG, _ORIG, "ENGLOADS TORPM", zero=_VALUE),
    _E("engines[].max_cont_hp", _ENG, _ORIG, "ENGLOADS MAXCONTHP", zero=_BLANK),
    _E("engines[].max_cont_rpm", _ENG, _ORIG, "ENGLOADS CONTRPM", zero=_VALUE),
    _E("engines[].max_engine_torque", _ENG, _ORIG, "ENGLOADS ENGTORQ", zero=_BLANK),
    _E("engines[].cruise_torque", _ENG, _ORIG, "ENGLOADS CRUZTORQ", zero=_BLANK),
    _E("engines[].stop_time_s", _ENG, _ORIG, "ENGLOADS DT (sudden stoppage)", zero=_BLANK),
    _E("engines[].limit_load_factor", _ENG, _ORIG, "ENGLOADS LIMNZ", "limit manoeuvre load factor",
       EXTERNAL + "the FAR 23.337 limit computed from speeds (review N1 instance 4)",
       governs=True, zero=_BLANK),
    _E("engines[].max_accel_torque", _ENG, _SLDS,
       "maximum accelerating torque for the 25.361(a)(3)(ii) engine-torque case, a Part 25 supplemental case sloads "
       "offers and the FAR 23 suite does not carry (F25-2)", zero=_BLANK),
    _E("engines[].thrust_lb", _ENG, _SLDS,
       "hub thrust, carried so sloads can put a thrust line into the balanced free body; the original suite's mount "
       "case took none (note 21 carve-out)", zero=_BLANK),
    _E("engines[].design_pitch_rate_rad_s", _ENG, _SLDS,
       "the real pitch or yaw rate a concept design is sized to, for the 25.371 gyroscopic case; the FAR 23 suite "
       "prescribed a rate and asked for none", zero=_BLANK),
    _E("engines[].design_yaw_rate_rad_s", _ENG, _SLDS,
       "the real pitch or yaw rate a concept design is sized to, for the 25.371 gyroscopic case; the FAR 23 suite "
       "prescribed a rate and asked for none", zero=_BLANK),
    _E("engines[].windmill_drag_cd", _ENG, _SLDS,
       "the windmilling propeller's disc drag coefficient, from the maker's data or the 23.367(a)(3) history "
       "(design note 66 D-66.12a). Delivered as the failed engine's hub drag in the balanced one-engine-out cases; "
       "blank delivers ONENGOUT's Glauert term, the manual's upper bound (C_D,disc 0.50), stated as that bound. "
       "The ONENGOUT march reads it too (owner ruling 2026-10-04). Must be positive (refused otherwise); "
       "above the bound it is delivered and warned (#343)", zero=_BLANK),
    _E("engines[].feather_travel_time_s", _ENG, _SLDS,
       "the propeller's blade travel time to feather (design note 74 D-74.3): entered, the pilot starts the "
       "feather 2 s after the failure (23.367(b), owner assumption) and the drag ramps to Torenbeek's feathered "
       "G-83 drag over this time on the 23.367(a)(1) and low-end cases; blank, no feather", zero=_BLANK),
    _E("engines[].rotors[].rotor_type", _ENG, _SLDS,
       "turbine rotor model, Step C9; read by no calculation: every rotor is modelled alike"),
    _E("engines[].rotors[].weight_lb", _ENG, _SLDS, "turbine rotor model, Step C9", zero=_IF_ENTERED),
    _E("engines[].rotors[].diameter_in", _ENG, _SLDS, "turbine rotor model, Step C9", zero=_IF_ENTERED),
    _E("engines[].rotors[].inertia", _ENG, _SLDS, "turbine rotor model, Step C9", zero=_BLANK),
    _E("engines[].rotors[].max_rpm", _ENG, _SLDS,
       "turbine rotor model, Step C9 -- signed, clockwise from the pilot's seat positive: "
       "the one owner of the rotor's spin sense (#332)", zero=_IF_ENTERED),

    # one_engine_out -- ONENGOUT (one_engine_out)
    _E("one_engine_out.failed_engine_index", _OEI, _SLDS,
       "the engine the single-case history view marches and the applicability test examines; every engine's "
       "failure is delivered (note 44 OR-173), so no delivered load depends on it. ONENGOUT assumed one "
       "critical engine and needed no index (Step C5)", zero=_VALUE),
    _E("one_engine_out.thrust_decay_time_s", _OEI, _ORIG, "ONENGOUT TIME2DECAY", zero=_VALUE),
    _E("one_engine_out.windmill_drag_time_s", _OEI, _ORIG, "ONENGOUT TIME2DRAG", zero=_VALUE),
    _E("one_engine_out.rudder_travel_time_s", _OEI, _ORIG, "ONENGOUT INCTIMERUD", zero=_VALUE),
    _E("one_engine_out.time_step_s", _OEI, _ORIG, "ONENGOUT DT (integration step)", zero=_NEVER),
    _E("one_engine_out.mech_failure_decay_time_s", _OEI, _SLDS,
       "the 23.367(a)(2) mechanical failure's thrust decay (design note 74 D-74.5, Lomax p151 0.02-0.10 s): "
       "ONENGOUT reused the fuel-flow decay for both cases", zero=_VALUE),
    _E("one_engine_out.use_takeoff_power", _OEI, _ORIG, "ONENGOUT MAXHP selector"),
    _E("one_engine_out.speeds_kt", _OEI, _ORIG, "ONENGOUT evaluation speeds"),
    _E("one_engine_out.altitude_ft", _OEI, _ORIG, "ONENGOUT altitude (VC and VD; the manual's shoulder point)",
       zero=_BLANK),
    _E("one_engine_out.vmc_kt", _OEI, _SLDS,
       "the minimum control speed, cited to the AFM or TCDS, that 23.367(a) starts both failure cases at: "
       "ONENGOUT took whatever speeds it was typed and the manual let Vs stand in for VMC, which holds only "
       "when Vs is at or above VMC (#333)", zero=_BLANK),
    _E("one_engine_out.takeoff_altitude_ft", _OEI, _SLDS,
       "the altitude the low-end (VMC or VS) case is flown at: VMC is a take-off condition, where ONENGOUT "
       "ran every speed at one altitude (#333)", zero=_VALUE),
    _E("one_engine_out.izz_slugft2", _OEI, _ORIG,
       "ONENGOUT IZZ, read only when weight.inertia_basis is rod_estimate (0 -> from mass)", zero=_VALUE),
    _E("one_engine_out.xcg_in", _OEI, _ORIG, "ONENGOUT XCG (0 -> from mass)", zero=_VALUE),

    # ----------------------------------------------------------------- #
    # landing -- LGFACTOR + LANDLOAD (landing_loads). **No gear-geometry block**:
    # it used to duplicate geometry.landing_gear wholesale, resolved at run time
    # onto an effective input copy. Note 33 (DS-1) removed the copies from
    # ``LandingInput`` outright, which is what OG-8 asked for -- one owner before
    # either copy reaches a page -- so the seventeen rows that stood here are the
    # ``geometry.landing_gear.*`` rows and nothing else.
    # ----------------------------------------------------------------- #
    _E("landing.lift_factor", _LAND, _ORIG, "LGFACTOR L", zero=_VALUE),
    # Replaced ``landing.gear_load_factor`` (note 37, LF-1/LF-12): the governing
    # airplane load factor N, entered where LANDLOAD runs at a rounded design
    # value (2.5 + 0.667 = 3.167 on p230); NLG = N - L is derived, never entered.
    # ``SLOADS``, honestly: LGFACTOR.BAS had an NLG override, never an N input.
    # The oracle GUI carries it regardless (C210-15), and the mark is earned:
    # demonstrably load-bearing (G5) -- omit it on ga6 and the p230 K/gamma/
    # reaction table moves off the oracle (the energy NLG 3.097 vs the printed 2.5).
    _E("landing.airplane_load_factor", _LAND, _SLDS,
       "governing N; None -> LGFACTOR energy value (demonstrably load-bearing, G5: "
       "ga6 p230 reproduces only at N 3.167)", supplied=True, zero=_BLANK),
    _E("landing.strut_stroke_in", _LAND, _ORIG, "LGFACTOR SSTRUT", zero=_VALUE),
    _E("landing.tire_od_in", _LAND, _ORIG, "LGFACTOR OD", zero=_NEVER),
    _E("landing.hub_diameter_in", _LAND, _ORIG, "LGFACTOR ID", zero=_NEVER),
    _E("landing.tail_down_angle_deg", _LAND, _ORIG, "LANDLOAD GRA(3)", zero=_VALUE),

    # tail_mass -- the empennage surface-mass override (plan 09 T-3)
    _E("tail_mass[].surface", _WT, _SLDS,
       "row selector -- which tail surface the row describes; load-bearing (G5, #98): an "
       "unmatched row is refused by name where it used to be silently inert",
       supplied=True),
    _E("tail_mass[].panel_weight_lb", _WT, _SLDS,
       "empennage distributed inertia -- sloads spreads tail panel mass along the beam model, where the original suite "
       "took a single tail weight (plan 09 T-3)", zero=_VALUE),
    _E("tail_mass[].weight_is_override", _WT, _SLDS,
       "empennage distributed inertia -- sloads spreads tail panel mass along the beam model, where the original suite "
       "took a single tail weight (plan 09 T-3)"),
    # The control-load fields moved to the control surface's geometry row at
    # v80 (design note 71 D-71.9): see ``geometry.surfaces[].control_load_mode``.

    # --- The LRA beam mesh (note 56 D-56.4) -------------------------------- #
    # On the Beam Model page (note 67 D-67.3), beside the drawing of the mesh it
    # sets. It sat on Geometry from D-56.4 until then, because the export page
    # was retiring and Geometry was the nearest page that survived; the
    # reasoning that it is a discretisation of the airframe's own beam
    # geometry, decided from nothing the load model states, is unchanged. Only
    # the LRA exporter reads it, so the counts and the picture of what they do
    # are now one page.
    _E("lra_mesh.wing_grids", _BEAM, _SLDS,
       "LRA beam mesh: nodes per wing side, side of body -> tip (note 56 "
       "D-56.4). Blank = the default 20", zero=_BLANK),
    _E("lra_mesh.fuselage_grids", _BEAM, _SLDS,
       "LRA beam mesh: nodes per fuselage cantilever, i.e. each side of the "
       "carry-through (note 56 D-56.4). Blank = the default 12", zero=_BLANK),
    _E("lra_mesh.htail_grids", _BEAM, _SLDS,
       "LRA beam mesh: nodes per h-tail side (note 56 D-56.4). Blank = the "
       "default 12", zero=_BLANK),
    _E("lra_mesh.vtail_grids", _BEAM, _SLDS,
       "LRA beam mesh: nodes on the fin, root -> tip (note 56 D-56.4). "
       "Blank = the default 10", zero=_BLANK),
)

BY_PATH: Dict[str, FieldEntry] = {e.path: e for e in REGISTRY}


def entry(path: str) -> Optional[FieldEntry]:
    return BY_PATH.get(path)


def is_numeric(path: str) -> bool:
    """Whether the field at ``path`` holds one number (``float``, ``int`` or an
    ``Optional`` of either): the fields a zero is ruled for."""
    hint = field_type(path)
    if typing.get_origin(hint) is typing.Union:
        inner = [a for a in typing.get_args(hint) if a is not type(None)]
        hint = inner[0] if len(inner) == 1 else None
    return hint in (float, int)


#: When the record that holds a ``NEVER_IF_ENTERED`` field is entered, where the
#: row's existence does not say it. A list row (a rotor, a tab) is entered by
#: existing and needs no line here.
_ENTERED: Dict[str, "typing.Callable[[object], bool]"] = {
    # A jet's engine row has no propeller and no blades.
    "engines[].prop_blades": lambda eng: getattr(eng, "prop_diameter_in", 0.0) > 0.0,
}


def _values_at(node: object, segments: Sequence[str]) -> "typing.Iterator[Tuple[object, object]]":
    """``(record, value)`` for every value a registry path reaches under ``node``;
    a slice the project lacks reaches none."""
    if node is None:
        return
    name, rest = segments[0], segments[1:]
    many = name.endswith(LIST_MARKER)
    child = getattr(node, name[: -len(LIST_MARKER)] if many else name, None)
    if not rest:
        if not many:
            yield node, child
        return
    for member in (child or []) if many else [child]:
        yield from _values_at(member, rest)


def _drawn_tail_paths(project: Project) -> Set[str]:
    """The tail fields the drawn tail supplies when the typed one is blank.

    Design note 54 D-54.1 is the older rule and it stands: a blank tail area,
    aspect ratio, chord or MAC station derives from the entered boundary lines
    (``select.effective_tail_inputs``). No load is delivered from such a zero,
    so it is not refused; with no tail drawn it is.
    """
    from .models.inputs import HTAIL_BOUNDARY_DERIVED, VTAIL_BOUNDARY_DERIVED
    from .tail_geometry import HTAIL, VTAIL, boundary_derived_scalars

    out: Set[str] = set()
    for component, record, fields in (
            (HTAIL, "geometry.empennage.htail", HTAIL_BOUNDARY_DERIVED),
            (VTAIL, "geometry.empennage.vtail", VTAIL_BOUNDARY_DERIVED)):
        try:
            drawn = boundary_derived_scalars(project, component)
        # refusal: an outline that does not integrate supplies nothing; it is refused by name where read
        except ValueError:
            continue
        out.update(f"{record}.{name}" for name in fields if drawn.get(name))
    return out


def zero_refusals(project: Project) -> List[Tuple[FieldEntry, str]]:
    """Each field that holds a zero which is never a value, with its sentence
    (design note 93 D-93.2). The sentence starts with the field's path; a field
    of a list is named once however many rows hold the zero. A blank tail field
    the drawn tail supplies is not one (:func:`_drawn_tail_paths`)."""
    out: List[Tuple[FieldEntry, str]] = []
    drawn: Optional[Set[str]] = None
    for row in REGISTRY:
        if row.zero not in (Zero.NEVER, Zero.NEVER_IF_ENTERED):
            continue
        entered = _ENTERED.get(row.path) if row.zero is Zero.NEVER_IF_ENTERED else None
        for record, value in _values_at(project, row.path.split(".")):
            if value is None or isinstance(value, bool) or value != 0:
                continue
            if entered is not None and not entered(record):
                continue
            if drawn is None:
                drawn = _drawn_tail_paths(project)
            if row.path in drawn:
                continue
            out.append((row, f"{row.path}: it holds 0, which is never a value of this "
                             "field. Enter it"))
            break
    return out


def refuse_never_zero(project: Project) -> None:
    """Refuse a delivery from a zero that is never a value (D-93.3): the issue
    package, the LRA deck, the printed report and ``sloads assess`` call this.
    A page's module does not; the page carries the warning (D-93.4)."""
    found = zero_refusals(project)
    if found:
        raise ValueError("; ".join(sentence for _, sentence in found))


def original_paths() -> Set[str]:
    """Field paths the oracle GUI *asks* for — the original suite's own inputs."""
    return {e.path for e in REGISTRY if e.origin is Origin.ORIGINAL}


def supplied_paths() -> Set[str]:
    """`SLOADS` field paths the oracle input set needs (:data:`SUPPLIED_RULE`)."""
    return {e.path for e in REGISTRY if e.supplied}


def display_only_paths() -> Set[str]:
    """Field paths that render disabled in the oracle GUI (:attr:`FieldEntry.display_only`)."""
    return {e.path for e in REGISTRY if e.display_only}


def oracle_input_paths() -> Set[str]:
    """The **original-suite tier**: the fields the FAR 23 LOADS programs asked for.

    Until #266 this was also a statement about the front-end -- *everything a
    project made by the oracle GUI carries* -- because the GUI rendered this set
    and nothing else. Design note 57 D-57.2 ends that: the GUI now renders every
    registry path, in two marked tiers, so the set no longer bounds what the GUI
    can write and a docstring saying it did would be false.

    What it still bounds, and what gate G5 was always really testing, is the
    **tier**: with only these fields populated, every oracle-page module still
    runs and every Appendix A oracle still passes (:func:`reduce_to_oracle_inputs`,
    ``tests/test_oracle_inputs.py``). That claim is a property of the original
    suite's own input set, not of a Streamlit page, and it survives the merge
    unchanged -- which is why the function keeps its name and its callers.
    """
    return original_paths() | supplied_paths()


class Tier(Enum):
    """Which tier of the surviving GUI a registry path renders in (#266, D-57.2).

    The one classifier: :mod:`oracle_app.form` marks a widget from it, and the
    guards walk it. Three values, because "not an original-suite input" is not
    one answer but two -- a field the GUI renders under a mark, and a field the
    GUI cannot render at all and says so.
    """

    #: An input of the original suite, or a `SLOADS` field its input set needs
    #: (:data:`SUPPLIED_RULE`). Renders exactly as it did before #266.
    SUITE = "suite"
    #: Capability sloads added. Renders, marked, with its ``basis`` stated.
    EXTENSION = "extension"
    #: Renders nowhere: its record is a list inside a list row, which no widget
    #: can address. Entered through the JSON editor; see :data:`JSON_ONLY_RECORDS`.
    JSON_ONLY = "json_only"


#: Records the GUI cannot build, each with the reason — note 57 gate 3's second
#: clause, *"or carries a documented JSON-only classification with a reason"*.
#:
#: The reason is structural, not a preference: the record's path crosses a
#: ``[]`` hop *and then a second list*, so addressing it means naming which
#: row's list, and :func:`~oracle_app.form.rows_at` has no way to say that --
#: it returns a list detached from the project, and a widget there would take
#: an edit and drop it. These are entered in the Project JSON Editor (D-57.3),
#: which is why that row was sequenced first. A *record* inside a list row --
#: a CG case's ``loading`` -- is addressed through the row it sits on since
#: #290 (design note 63 D-63.9, :func:`oracle_app.form.render_nested`), so it
#: is no longer in this class; the class held three entries until then.
#:
#: Declared here rather than in the GUI because it is registry knowledge: *which
#: fields this project can offer a widget for* is a property of the schema's
#: shape, and the guard in ``tests/test_field_registry.py`` requires a new one
#: to be declared with its reason rather than silently joining the class.
JSON_ONLY_RECORDS: Dict[str, str] = {
    "engines[].rotors[]":
        "a list inside a list row -- the rotor set of one engine. Entered in "
        "the Project JSON Editor until a nested-row shape exists.",
}


def json_only_paths() -> Set[str]:
    """Field paths on a :data:`JSON_ONLY_RECORDS` record."""
    return {e.path for e in REGISTRY if record_of(e.path) in JSON_ONLY_RECORDS}


def extension_paths() -> Set[str]:
    """The **extension tier**: capability sloads added, rendered under a mark.

    The complement of :func:`oracle_input_paths` less the records no widget can
    address. A field is in exactly one of the three tiers and the arithmetic is
    here rather than in three places that must agree.
    """
    return ({e.path for e in REGISTRY} - oracle_input_paths()) - json_only_paths()


def tier_of(path: str) -> Optional[Tier]:
    """``path``'s tier, or ``None`` if the registry does not carry it."""
    if path not in BY_PATH:
        return None
    if path in oracle_input_paths():
        return Tier.SUITE
    return Tier.JSON_ONLY if record_of(path) in JSON_ONLY_RECORDS else Tier.EXTENSION


@lru_cache(maxsize=None)
def structurally_required() -> FrozenSet[str]:
    """Field paths whose dataclass declares no default, so the record needs them.

    Not a judgement — read off ``dataclasses.fields``. Every one of these must be
    ``ORIGINAL`` or ``supplied``, because "omit it" is not available: there is no
    default to fall back to, only the absence of the whole record. The guard is
    in ``tests/test_field_registry.py``; without it the rule holds today only by
    accident, and a ``default_factory=list`` added to ``SurfaceInput`` one
    afternoon would quietly delete the wing from the oracle GUI's input set.
    """
    required = set()
    for path in schema_paths():
        field = field_at(path)
        if field is None:
            continue
        if (field.default is dataclasses.MISSING
                and field.default_factory is dataclasses.MISSING):
            required.add(path)
    return frozenset(required)


class FieldClass(Enum):
    """What a value supplied in a project file does (design note 82 D-82.3).

    The published schema's ``x-class``. Derived, never declared: every answer is
    read off the dataclass or this registry.
    """

    #: The dataclass declares no default: the record cannot be built without it.
    REQUIRED = "required"
    #: Entered by the user. Its default is a default, not "safe to omit": 0 or
    #: blank often means *not entered*.
    INPUT = "input"
    #: Blank takes the owner's value; an entered value governs.
    OVERRIDE = "override"
    #: The owner's value always governs, whatever is stored here.
    IGNORED = "ignored"
    #: A result slice, written by sloads.
    READ_ONLY = "read-only"


def field_class(path: str) -> Optional[FieldClass]:
    """``path``'s class, or ``None`` if neither the registry nor
    :data:`RESULT_SLICES` carries it."""
    if path in RESULT_SLICES:
        return FieldClass.READ_ONLY
    row = BY_PATH.get(path)
    if row is None:
        return None
    if path in structurally_required():
        return FieldClass.REQUIRED
    if row.display_only:
        return FieldClass.IGNORED
    return FieldClass.OVERRIDE if row.derived_from else FieldClass.INPUT


def record_of(path: str) -> str:
    """The dotted prefix of the record a field sits on (``""`` at ``Project`` level)."""
    return path.rsplit(".", 1)[0] if "." in path else ""


def omitted_records() -> Set[str]:
    """Record prefixes the oracle GUI never creates at all.

    A ``Rotor`` row is every bit as absent as a defaulted scalar when the second
    front-end does not offer turbine rotors: no field of the record is in its
    input set, so no such row exists to have required fields. This is what keeps
    :func:`structurally_required`'s guard from demanding a decision about a
    record nobody builds — omission happens at record level as well as at field
    level, and only the guard would confuse the two.
    """
    keep = oracle_input_paths()
    rows: Dict[str, List[FieldEntry]] = {}
    for e in REGISTRY:
        rows.setdefault(record_of(e.path), []).append(e)
    # A record is omitted only when **nothing under it** is in the input set:
    # its own fields and the rows of the records nested in it. ``fuselage_mass``
    # is the case (design note 71 D-71.7): once its one original scalar moved
    # to the geometry slice, its own fields were all extension tier while its
    # ``stations[]`` rows stayed original -- and a reduction that reset the
    # record dropped the Ch 15 station table the suite asked for (#383).
    return {rec for rec, group in rows.items()
            if rec and not any(r.path in keep for r in REGISTRY
                               if record_of(r.path) == rec or r.path.startswith(rec + "."))}


#: Fields the reduction **keeps** although they are neither original-suite nor
#: ``supplied`` (#221), keyed by a registry path or a record prefix, each with
#: its reason. The ground is not :data:`SUPPLIED_RULE`'s: no Appendix A oracle
#: moves without them, but resetting one changes what the project *states* --
#: the mass state each case runs at -- so a document built from the reduction
#: would describe a different airplane from the one the analysis and the deck
#: carry. They stay out of :func:`oracle_input_paths` (the GUI tiers and the
#: supplied-set dial are untouched). Guard: ``tests/test_oracle_inputs.py``
#: holds every case's mass state equal on the full and reduced fixtures.
KEPT_BY_REDUCTION: Dict[str, str] = {
    "weight.inertia_basis":
        "whose inertia the tail loads use: reset, the Appendix A airplane leaves the rod "
        "estimate its printed loads were made with (#487)",
    "weight.items[].consumable":
        "the fuel flag: reset, every tank reads as payload, the per-case fuel "
        "falls to zero and no loading has a zero-fuel state (#221: 9,874 lb -> 0 "
        "at MTOW on the ATR fixture)",
    "weight.items[].tank":
        "the tank the fuel is in: reset, the fuel goes back to a point at its entered "
        "station, so the CG and the wing loads are another airplane's (#111)",
    "geometry.tanks[]":
        "the tanks those rows name: dropped, every row that names one is refused",
    "weight.cg_cases[].loading":
        "the entered loading, the authoritative mass state of its case (D-25a, "
        "design note 63 D-63.1): dropped, the case is searched instead and the "
        "search adds ballast the airplane does not carry (#221: 1,669 lb on "
        "the ATR fixture's full fuel aft)",
}


def kept_paths() -> Set[str]:
    """Registry paths :data:`KEPT_BY_REDUCTION` names, record prefixes expanded. A
    ``supplied`` one is left out: the oracle input set holds it already."""
    return {e.path for e in REGISTRY
            if not e.supplied and any(e.path == key or e.path.startswith(key + ".")
                   for key in KEPT_BY_REDUCTION)}


def reduce_to_oracle_inputs(project: Project) -> Project:
    """A deep copy of ``project`` holding only what the oracle GUI would have set.

    Every field outside :func:`oracle_input_paths` is returned to the default its
    dataclass declares — which is precisely OG-13's promise from the other side:
    *"fields it does not expose keep their defaults."* This is gate G5's
    mechanism (``tests/test_oracle_inputs.py``), and it is here rather than in
    the test because it is registry knowledge: what the second front-end writes
    is a property of the table, not of one test's convenience.

    Structurally required fields (no declared default) are left as they are; the
    guard above makes that a rule rather than an accident.

    Three things go, not one (review 2026-08-22 PB-3): every field outside the
    input set, every **record** the GUI never creates (:func:`omitted_records`
    -- a turbine-rotor row with its required fields intact is not "reduced"),
    and the stored :data:`RESULT_SLICES`. What the GUI *would* have written on
    its own is then put back by :func:`sloads.derived.refresh_derived`, the
    same call the form makes after a persist, so the reduced project carries a
    ``mass`` slice exactly when a typed one would.

    What goes excludes :data:`KEPT_BY_REDUCTION` (#221): those fields, and the
    records holding them, survive, so the projection states each case's own
    mass state.
    """
    kept = kept_paths()
    omitted = {rec for rec in omitted_records()
               if not any(p == rec or p.startswith(rec + ".") for p in kept)}
    reduced = copy.deepcopy(project)
    _reduce(reduced, "", oracle_input_paths() | kept, omitted)
    for name in RESULT_SLICES:
        _reset(reduced, next(f for f in dataclasses.fields(reduced) if f.name == name))
    refresh_derived(reduced)
    return reduced


def _reset(obj: object, field: "dataclasses.Field[object]") -> None:
    """``obj.<field>`` back to its declared default, if it declares one."""
    if field.default is not dataclasses.MISSING:
        setattr(obj, field.name, copy.deepcopy(field.default))
    elif field.default_factory is not dataclasses.MISSING:
        setattr(obj, field.name, field.default_factory())
    # no default: structurally required, guarded above


def _reduce(obj: object, prefix: str, keep: Set[str], omitted: Set[str]) -> None:
    for field in dataclasses.fields(obj):  # type: ignore[arg-type]
        path = prefix + field.name
        value = getattr(obj, field.name)
        if path in BY_PATH:
            if path not in keep and value is not None:
                _reset(obj, field)
            continue
        if dataclasses.is_dataclass(value) and not isinstance(value, type):
            if path in omitted:
                _reset(obj, field)
            else:
                _reduce(value, path + ".", keep, omitted)
        elif isinstance(value, list) and value and dataclasses.is_dataclass(value[0]):
            if path + LIST_MARKER in omitted:
                _reset(obj, field)
            else:
                for item in value:
                    _reduce(item, path + LIST_MARKER + ".", keep, omitted)


def quantities() -> Dict[str, List[FieldEntry]]:
    """Declared quantity -> every field holding it (owner first)."""
    grouped: Dict[str, List[FieldEntry]] = {}
    for e in REGISTRY:
        if e.quantity:
            grouped.setdefault(e.quantity, []).append(e)
    for rows in grouped.values():
        rows.sort(key=lambda e: (not e.is_owner, e.path))
    return grouped


def untagged() -> Set[str]:
    """Schema fields with no registry row — what gate G4 fails on."""
    return schema_paths() - set(BY_PATH)


def stale() -> Set[str]:
    """Registry rows naming a field the schema no longer has."""
    return set(BY_PATH) - schema_paths()


def entering_step(slice_name: str, after: Optional[str] = None) -> Optional[str]:
    """The workflow step whose form enters ``slice_name``, or ``None``.

    The registry is what knows this: every input row names the ``page`` — a
    workflow step key — it is entered on, so "which page fills this slice"
    needs no second list to drift from. A slice split across pages answers with
    the **earliest** in workflow order, which is the one a user reaches first
    and so the one a "fill this first" pointer must name (#69) — unless
    ``after`` names a step, when it answers with the earliest page **after**
    that step: the later page a dependency statement is about. The
    ``engines`` slice is the case (design note 69 D-69.13): its locations are
    entered on Geometry and its powerplant data on Engine Mount, and the Flap
    page's slipstream reads the power, which is the later of the two.

    ``None`` for a slice no form enters (a result slice, or one derived only),
    or none after ``after``.
    """
    from sloads import workflow as wf  # local: workflow must not import upward

    pages = {e.page for e in REGISTRY if e.slice == slice_name}
    # Walked in workflow order rather than picked with a keyed ``min``: the
    # order is the answer, and a keyed built-in pick is what
    # ``tests/test_platform_stability.py`` exists to keep out of this package.
    passed = after is None
    for step in wf.STEPS:
        if passed and step.key in pages:
            return step.key
        if step.key == after:
            passed = True
    return None


# --------------------------------------------------------------------------- #
# Counts a keystroke can blow up (note 67 D-67.12, #244)
# --------------------------------------------------------------------------- #
#: The most rows a list's row counter takes. One mistyped digit committed 4,501
#: weight items in the 2026-09-08 GUI review (G4); 500 is fourteen times the
#: largest shipped table (``baron_58``'s 36 items) and still a table a person
#: could have meant.
ROW_COUNT_CAP = 500

#: An increase larger than this, in one edit, waits for a named click. Above
#: every batch a user types by hand, below every accident with a held key.
COUNT_CONFIRM_JUMP = 10


class CountRule(typing.NamedTuple):
    """The range an integer count may take, and what blank means."""

    floor: int
    cap: int
    #: The count a blank field stands for, or ``None`` where blank is not allowed.
    default: Optional[int]


def _lra_count_rules() -> Dict[str, CountRule]:
    from sloads.models.inputs import LRA_DEFAULT_GRIDS, LRA_GRID_BOUNDS

    floor, cap = LRA_GRID_BOUNDS
    return {f"lra_mesh.{member}_grids": CountRule(floor, cap, default)
            for member, default in LRA_DEFAULT_GRIDS.items()}


#: Integer fields rendered through the bounded count widget, by registry path.
#: The LRA mesh counts, whose bounds are the exporter's own
#: (``models.inputs.LRA_GRID_BOUNDS``), so the widget cannot enter what the
#: exporter would refuse.
COUNT_RULES: Dict[str, CountRule] = _lra_count_rules()
