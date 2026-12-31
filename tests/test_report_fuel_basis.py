"""The report states the fuel basis of the entered project (#520).

The report is built on the oracle reduction of the project, which drops the usable-fuel
tags. Its FUEL BASIS paragraph was built on that copy: ``ga6_normal``, which enters
480 lb of usable fuel, read "no usable fuel is entered" and "Zero-fuel case: run", while
the case index of the same package said the zero-fuel case was not run.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.mass_distribution import fuel_basis
from sloads.models.report import default_spec
from sloads.report.oracle_content import build_oracle_document, default_limitations

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = ["ga6_normal", "baron_58", "atr42_300", "concept_regional_jet", "concept_heavy"]


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


def _flat(text: str) -> str:
    return " ".join(text.replace("#", " ").split())


def _fuel_paragraph(text: str) -> str:
    flat = _flat(text)
    start = flat.index("FUEL BASIS:")
    return flat[start:flat.index("INERTIA BASIS:", start)].strip()


@pytest.mark.parametrize("name", _EXAMPLES)
def test_the_report_and_the_case_index_state_one_fuel_basis(name):
    project = _project(name)
    doc = build_oracle_document(project, default_spec(), fingerprint="test",
                                fingerprint_version=1)
    index = next(f.content for f in doc.data if f.name == "data/case_index.csv")
    header = "\n".join(ln for ln in index.splitlines() if ln.startswith("#"))
    report = _flat(doc.limitations)
    wanted = _fuel_paragraph(header)
    assert wanted == _flat("FUEL BASIS: " + " ".join(fuel_basis(project).lines))
    assert wanted in report, name


def test_ga6_s_report_names_the_fuel_it_enters():
    project = _project("ga6_normal")
    assert sum(it.weight_lb for it in project.weight.items if it.usable_fuel) == 480.0
    text = _flat(default_limitations(project))
    assert "no usable fuel is entered" not in text
    assert "30 min fuel" in text and "Zero-fuel case: not run" in text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
