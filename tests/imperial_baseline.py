"""The Imperial-output baseline: every deliverable channel, every example, digested.

M4-20 changed how every deliverable is written. Its central promise (decision
D-21) is that **Imperial output is unchanged** but for its new in-band unit
statement — a promise that is worth exactly as much as the test behind it.

This module builds the artifact set once, so the generator and the guard cannot
drift apart:

* :func:`artifacts` renders every channel for one example, in Imperial, with no
  header stamp (the stamp carries a tool version and would make the digest
  depend on the build rather than on the numbers).
* :func:`digests` reduces each to a SHA-256, and ``fixtures_imperial/digests.json``
  freezes them.

Digests rather than full copies: the examples across ~10 channels each are
megabytes of near-identical CSV, and the question a guard has to answer is binary
("did any Imperial byte move?"). When one fails, regenerate locally and diff the
two renders — the frozen file tells you *that* it moved, and ``git diff`` on the
regenerated fixture tells you which channel.

Regenerate deliberately, never reflexively::

    .venv/bin/python tests/imperial_baseline.py     # rewrites the fixture

A regeneration that would drop a frozen channel (a deck refused, a slice gone)
is refused with the refusal named; ``--allow-dropped`` says the drop is meant.

A regeneration is a claim that the change to Imperial output is intended. Say so
in the commit and in ``CHANGELOG.md``.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Dict, List

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "fixtures_imperial", "digests.json")

#: Every shipped example — the GA single the oracle is locked to, the twins, and
#: the two concept-mode configurations that exceed the FAR 23 caps.
#: (``cessna_210`` and ``dhc8_dash8`` retired to unmaintained parking, #264;
#: ``baron_58`` added 2026-09-11 — it postdated this list and was never
#: pinned, so the closure-locked twin's delivered bytes went unguarded. The
#: tie to ``examples/`` is now structural:
#: ``test_deliverable_units.py::test_the_baseline_pins_every_bundled_example``
#: fails when a fixture is added or removed without a deliberate regeneration.)
EXAMPLES = (
    "atr42_300.project.json",
    "baron_58.project.json",
    "concept_heavy.project.json",
    "concept_regional_jet.project.json",
    "ga6_normal.project.json",
)


#: The refusals :func:`_try` met while building one example, in order: each
#: ``"<builder>: <message>"``. Kept so that a channel missing against the
#: frozen digests is reported with the refusal that dropped it (#529 F1): an
#: example whose deck is refused loses its ``sbeam/lra_model`` channel, and the
#: guard must say that loudly rather than as a bare set difference.
_REFUSALS: Dict[str, List[str]] = {}
_building: List[str] = []


def _try(fn, *args, **kwargs):
    """Render a channel, or skip it — an example that lacks a slice has no artifact.

    Only the two stated refusals skip (#303): a missing input slice and an LRA
    model that cannot be built. Anything else -- a ``NonFiniteValue`` from
    ``format_value``, a ``KeyError`` -- is a defect, and swallowing it dropped
    the channel from the digest set without a word. A skip is recorded in
    :data:`_REFUSALS`; :func:`missing_channels` reports it beside any frozen
    channel the build no longer produces, and :func:`write_fixture` refuses to
    freeze such a build.
    """
    from sloads.export.lra_model import LraRefusal
    from sloads.models import MissingInputError

    try:
        return fn(*args, **kwargs)
    except (MissingInputError, LraRefusal) as exc:
        if _building:
            name = getattr(fn, "__name__", repr(fn))
            _REFUSALS.setdefault(_building[-1], []).append(
                f"{name}: {type(exc).__name__}: {exc}")
        return None


#: One bundle per example per test process (#308): ``artifacts`` is pure -- it
#: loads the example from disk and renders it -- and seven test files rebuilt
#: it from scratch per test, the largest single share of the suite's time.
_CACHE: Dict[str, Dict[str, str]] = {}


def artifacts(example: str) -> Dict[str, str]:
    """``{channel: text}`` for one example, rendered in Imperial with no stamp.

    Built once per example per process and handed out as a **copy**, so a test
    that edits the dict cannot change what the next one reads. The texts are
    strings, immutable, so a shallow copy is the whole isolation.
    """
    if example not in _CACHE:
        _CACHE[example] = _build_artifacts(example)
    return dict(_CACHE[example])


def _build_artifacts(example: str) -> Dict[str, str]:
    """The uncached build :func:`artifacts` memoises, its refusals recorded."""
    _REFUSALS[example] = []
    _building.append(example)
    try:
        return _render(example)
    finally:
        _building.pop()


def missing_channels(example: str, current: Dict[str, str],
                     frozen: Dict[str, Dict[str, str]]) -> List[str]:
    """One line per channel the frozen digests hold and ``current`` lacks,
    each with the refusals the build met (#529 F1). Empty when none is missing."""
    gone = sorted(set(frozen.get(example, {})) - set(current))
    if not gone:
        return []
    why = _REFUSALS.get(example) or ["no refusal recorded"]
    return [f"{example}: frozen channel {c} is not produced; the build met: "
            + " | ".join(why) for c in gone]


def _render(example: str) -> Dict[str, str]:
    """Every channel of one example (see :func:`artifacts`)."""
    from sloads import io, registry
    from sloads.report import applied as ap
    from sloads.export.balanced_deck import balanced_deck
    from sloads.modules.aileron import build_aileron
    from sloads.modules.balance import build_balanced_cases
    from sloads.modules.body_loads import build_body_loads
    from sloads.modules.flap import build_flap
    from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
    from sloads.modules.tab import build_tabs
    from sloads.modules.tail_span import build_tail_span
    from sloads.modules.taildist import build_tail_chordwise
    from sloads.report import module_text_report
    from sloads.report import tables as rt

    project = io.load_project(os.path.join(_ROOT, "examples", example))
    out: Dict[str, str] = {}

    # Human channel: one load-case CSV and one text report per module -- the
    # baseline exists to represent what ``cli.py`` builds, LIMIT on every
    # surface since note 49 OR-116.
    module_results = registry.run_all_modules(project)
    for mr in module_results:
        out[f"csv/{mr.module}"] = io.load_cases_csv(mr)
        out[f"txt/{mr.module}"] = module_text_report(mr.module, mr.conditions)

    # Solver channel: the component deliverables, exactly as the Export page
    # builds them (wing results transferred to the loads reference axis first).
    net = _try(build_net_loads, project)
    wing = loads_ref_axis_results(project, net.wing_net) if net is not None else None
    body = _try(build_body_loads, project)
    tail = _try(build_tail_chordwise, project)
    control = []
    for build in (build_aileron, build_flap, build_tabs):
        control += (_try(build, project) or [])

    # Note 56 D-56.2 deleted ten of the channels this baseline used to render
    # -- the wing span CSV, wing cards, wing stick deck, body span/fitting/cards,
    # tail chordwise and cards, and both control-surface files -- together with
    # the two spanwise tail decks below them. What replaces them is the applied
    # load set per component, which is the row set every one of those decks was
    # written from, so the *loads* under digest are unchanged even though the
    # channel names and the byte counts are not.
    if wing:
        text = _try(ap.applied_load_csv, wing, project=project)
        if text:
            out["sbeam/wing_applied"] = text
    if body:
        text = _try(ap.applied_load_csv, body, component="fuselage",
                    project=project)
        if text:
            out["sbeam/body_applied"] = text

    # Spanwise empennage (plan 09 T4). Per surface, because each has its own axis
    # map and its own GID band -- a shared channel would hide a swap between them.
    spans = _try(build_tail_span, project) or {}
    for component in ("htail", "vtail"):
        results = spans.get(component) or []
        if not results:
            continue
        text = _try(ap.applied_load_csv, results, component=component,
                    project=project)
        if text:
            out[f"sbeam/{component}_applied"] = text

    # The gear and engine applied sets -- the two of the six this baseline never
    # rendered. They are what Appendix F and the engine's applied appendix print
    # and what #245 will pack into the package's ``data/``; until then they reach
    # no bundle, which is exactly why nothing noticed their bytes moving. Four of
    # six pinned is not a baseline of the applied channel, and the file with the
    # most cases in it (all 33 of LANDLOAD's) was one of the two missing (#241).
    # Neither takes a results argument: both are read off the project.
    for component in ("landing_gear", "engine"):
        text = _try(ap.applied_load_csv, None, component=component,
                    project=project)
        if text:
            out[f"sbeam/{component}_applied"] = text

    # The assembled full-span deck. It stopped being a shipped artifact at note
    # 56 D-56.8, and it keeps its channel anyway -- the one non-deliverable this
    # baseline renders, stated here rather than left to be discovered. It is the
    # load set at each load's own true position, and gate 13
    # (``test_the_transferred_set_has_the_balanced_decks_resultant``) checks the
    # LRA's re-aggregated set against its resultant. An anchor that can move
    # without anything noticing is not an anchor, which is the same argument
    # that added this channel at B8a-2 when the deck did ship: the 6-DOF rewrite
    # had moved every closure card in it and no digest noticed.
    deck = _try(balanced_deck, project)
    if deck:
        out["sbeam/balanced_deck"] = deck

    # The LRA beam model (step 12) -- the third deliverable. Absent on the two
    # fixtures with no fuselage data, where the exporter refuses by design
    # (LraRefusal is a ValueError, so _try records the refusal as absence).
    from sloads.export.lra_model import lra_model_bdf

    deck = _try(lra_model_bdf, project)
    if deck:
        out["sbeam/lra_model"] = deck

    # The CONM2 mass model -- the second deliverable, and until note 56 D-56.6
    # the one this baseline still did not cover. D-56.6 moved every CONM2 onto
    # its own GRID at the item's CG and deleted the deck's placeholder beam,
    # which rewrote the artifact end to end, and no digest channel moved --
    # because none existed. Exactly the hole the balanced deck's channel was
    # added to close, one artifact over. Both forms are rendered: the fragment
    # is what a recipient splices, the check deck is what a GPWG reads.
    from sloads.export.mass_cards import conm2_fragment, mass_check_deck

    # The OEW mass set (note 67 D-67.9) is a third view of the same database,
    # written beside the deck by the Beam Model page and the CLI's ``oew``
    # target -- new bytes, so its channel is new rather than moved (gate 10).
    from sloads.export.lra_mass import lra_mass_fragment
    from sloads.export.mass_cards import oew_fragment

    for name, build in (("mass_model", conm2_fragment),
                        ("mass_check", mass_check_deck),
                        ("oew_mass", oew_fragment),
                        # The distributed mass on the LRA grids (note 86).
                        ("lra_mass", lra_mass_fragment)):
        deck = _try(build, project)
        if deck:
            out[f"sbeam/{name}"] = deck

    # The index's assembled deck-number column is filled from the assembled
    # deck's own cases (design note 17), so the baseline builds them here too --
    # a column no channel renders is a column no digest can protect.
    balanced = _try(build_balanced_cases, project, []) or []
    # Deck-exported results first (see ``case_index_rows_from``): first-seen
    # defines a row's flight condition, and the row states the condition its
    # cards were computed at.
    index = _try(rt.case_index_csv_from,
                 wing or [], body or [], tail or [], control,
                 *(mr.conditions for mr in module_results),
                 assembled=balanced)
    if index:
        out["case_index"] = index
    # The gear load report (G-12) -- four of the five examples produce one, and
    # the fifth has no gear geometry at all, so its absence here is the coverage
    # statement rather than a gap.
    gear = _try(rt.gear_report_csv, project)
    if gear:
        out["gear_report"] = gear
    return out


def digests() -> Dict[str, Dict[str, str]]:
    """``{example: {channel: sha256}}`` across every example."""
    return {
        example: {
            channel: hashlib.sha256(text.encode("utf-8")).hexdigest()
            for channel, text in sorted(artifacts(example).items())
        }
        for example in EXAMPLES
    }


def load_fixture() -> Dict[str, Dict[str, str]]:
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)


def write_fixture(allow_dropped: bool = False) -> None:
    """Freeze the current digests -- refused when a frozen channel would be
    dropped (#529 F1), unless ``allow_dropped`` says the drop is intended: a
    regeneration must never quietly freeze a refused deck as an absent one."""
    current = digests()
    if os.path.exists(FIXTURE) and not allow_dropped:
        frozen = load_fixture()
        lost = [line for example in EXAMPLES
                for line in missing_channels(example, current[example], frozen)]
        if lost:
            raise SystemExit("refusing to drop frozen channels (pass --allow-dropped "
                             "if intended):\n  " + "\n  ".join(lost))
    os.makedirs(os.path.dirname(FIXTURE), exist_ok=True)
    with open(FIXTURE, "w", encoding="utf-8") as fh:
        json.dump(current, fh, indent=2, sort_keys=True)
        fh.write("\n")


if __name__ == "__main__":
    import sys

    write_fixture(allow_dropped="--allow-dropped" in sys.argv[1:])
    frozen = load_fixture()
    print(f"wrote {FIXTURE}")
    print(f"{len(frozen)} examples, "
          f"{sum(len(v) for v in frozen.values())} channels")
