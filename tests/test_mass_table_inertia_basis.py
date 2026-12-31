"""The mass-properties table states the inertia the mass deck carries (#512).

Design note 86 R-5: "The distributed model is the mass model throughout." The table,
``weight_mass.csv`` and the stored mass slice summed the weight items as points, with
the fuselage and wing structure each at one point: 27 to 66 % under the ``lra_mass``
deck on ``atr42_300``, in a file whose header says ``INERTIA BASIS: distributed``.
"""

from __future__ import annotations

import csv
import functools
import io as _io
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io, registry
from sloads import mass_points as mp
from sloads.constants import LBIN2_PER_SLUGFT2
from sloads.export import lra_mass as lm
from sloads.export import mass_cards as mc
from sloads.models.report import default_spec
from sloads.modules.weight_onecg import (
    CEILING_TITLE,
    DISTRIBUTED_BASIS,
    ITEM_BASIS,
    weights_and_inertia,
)
from sloads.report.oracle_content import build_oracle_document
from sloads.units import UnitSystem

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOL = 1e-3


def _project(name):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def _atr_document():
    return build_oracle_document(_project("atr42_300"), default_spec(),
                                 fingerprint="test", fingerprint_version=1)


def _deck_tensors(name):
    """``{loading: tensor}`` (slug-ft^2) summed from the ``lra_mass`` deck's own cards:
    the base cards plus the sections of that mass state."""
    deck = lm.build_lra_mass(_project(name))
    out = {}
    for index, loading in enumerate(deck.loadings):
        masses = [c.mass for c in deck.base]
        masses += [c.mass for s in deck.sections_of(index) for c in s.cards]
        t = mp.mass_properties(masses).tensor
        out[loading.name] = {k: getattr(t, k) / LBIN2_PER_SLUGFT2
                             for k in ("ixx", "iyy", "izz")}
    return out


def _csv_rows(doc):
    text = next(f.content for f in doc.data if f.name.endswith("weight_mass.csv"))
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    return text, list(csv.DictReader(_io.StringIO(body)))


def _csv_value(rows, case, key):
    """One value of one condition, whatever the CSV's shape names its columns."""
    for row in rows:
        cells = list(row.values())
        if any(case in (c or "") for c in cells) and any((c or "") == key for c in cells):
            numbers = []
            for c in cells:
                try:
                    numbers.append(float(c))
                # refusal: a text cell of the row is not the value
                except (TypeError, ValueError):
                    continue
            return numbers[0]
    raise AssertionError((case, key))


def test_the_csv_gives_the_mass_decks_pitch_inertia_at_aft_gross():
    """The issue's acceptance number: 164,251 slug-ft^2, not the item sum's 102,798."""
    text, rows = _csv_rows(_atr_document())
    assert "INERTIA BASIS: distributed" in text
    deck = _deck_tensors("atr42_300")["aft gross"]
    assert deck["iyy"] == pytest.approx(164251.0, rel=TOL)
    assert _csv_value(rows, "aft gross", "IYY") == pytest.approx(deck["iyy"], rel=TOL)


@pytest.mark.parametrize("name", ["atr42_300", "baron_58"])
def test_every_loading_row_is_the_mass_decks_tensor(name):
    deck = _deck_tensors(name)
    seen = 0
    for c in registry.get("weight_onecg")(_project(name)).conditions:
        case = c.title.replace("Mass properties -- ", "")
        if case not in deck:
            continue
        got = {v.key: v.value for v in c.values}
        for term, want in deck[case].items():
            assert math.isclose(got[term], want, rel_tol=TOL), (case, term)
        assert DISTRIBUTED_BASIS in c.note
        seen += 1
    assert seen >= 4


def test_the_report_table_agrees_with_the_tail_tables_and_says_so():
    """One report, one pitch inertia for one loading."""
    def tables(sections):
        for s in sections:
            yield from s.tables
            yield from tables(s.subsections)

    table = next(t for t in tables(_atr_document().sections)
                 if t.title == "Mass properties by weight and centre-of-gravity case")
    iyy = next(i for i, c in enumerate(table.columns) if c.startswith("Iyy"))
    row = next(r for r in table.rows if r[0] == "aft gross")
    assert float(row[iyy].replace(",", "")) == pytest.approx(164251.0, rel=TOL)
    assert "distributed mass model" in table.note
    assert "ceiling row is the original program's sum" in table.note


def test_the_ceiling_row_keeps_the_printed_oracles_sum():
    """Appendix A p137 prints the item sum, and that row is not a loading."""
    for name in ("ga6_normal", "atr42_300"):
        project = _project(name)
        ceiling = registry.get("weight_onecg")(project).conditions[-1]
        assert ceiling.title == CEILING_TITLE and ITEM_BASIS in ceiling.note
        from sloads.fuel_tanks import weight_rows

        want = weights_and_inertia(weight_rows(project))
        assert ({v.key: v.value for v in ceiling.values}
                == {v.key: v.value for v in want.values})


def test_the_rod_basis_keeps_the_item_sum_on_every_row():
    """``ga6_normal`` is on the original program's basis: nothing of it moves."""
    project = _project("ga6_normal")
    assert project.weight.inertia_basis == "rod_estimate"
    for c in registry.get("weight_onecg")(project).conditions:
        assert ITEM_BASIS in c.note and DISTRIBUTED_BASIS not in c.note


def test_a_loading_the_model_cannot_place_gets_no_row_and_a_reason():
    """Never the item sum under the distributed name, and the file still opens."""
    from sloads.modules.weight_onecg import case_mass_properties

    project = _project("atr42_300")
    project.geometry.empennage.vtail.vtail_span_in *= 3.0
    props = case_mass_properties(project)
    assert [r.name for r in props.rows] == [CEILING_TITLE]
    assert props.skipped and all("vtail planform disagrees" in why
                                 for _, why in props.skipped)


def test_the_item_mass_deck_says_its_inertia_is_not_the_airplanes():
    text = mc.conm2_fragment(_project("atr42_300"), system=UnitSystem.IMPERIAL)
    assert "CONM2 distributed mass" not in text
    assert "The INERTIA of this set is the items as points" in text
    assert "The LRA mass deck" in text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
