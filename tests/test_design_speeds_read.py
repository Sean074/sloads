"""Every module that flies VC or VD reads the design speeds (#522).

One-engine-out and the tab read the entered ``speeds.chosen_vc`` and ``chosen_vd``. The
field contract says a blank chosen speed is the computed minimum and one below the
minimum is raised to it; STRSPEED does both. So a blank VD dropped the engine failure's
VD condition, the governing one on ``atr42_300`` (14 CFR 25.367(a)(1): "at speeds
between VMC and VD"), with no message.
"""

from __future__ import annotations

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io, registry
from sloads.modules import tab
from sloads.modules.structural_speeds import cruise_dive_stall, design_speed_values

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


def _vd_condition(project):
    result = registry.get("one_engine_out")(project)
    return [c for c in result.conditions if "VD (limit)" in c.title]


def test_a_blank_vd_keeps_the_engine_failure_s_vd_condition():
    """``atr42_300`` with VD blank: STRSPEED still gives 312.5 kt, and the VD condition
    is delivered as it is with VD entered (23,650.9 lb on the shipped file)."""
    shipped, blank = _project("atr42_300"), _project("atr42_300")
    blank.speeds.chosen_vd = None
    assert design_speed_values(blank, blank.speeds).vd == pytest.approx(312.5, rel=1e-6)
    want, got = _vd_condition(shipped), _vd_condition(blank)
    assert want and len(got) == len(want)
    for a, b in zip(want, got):
        assert [v.value for v in b.values] == pytest.approx([v.value for v in a.values], rel=1e-9)


def test_an_entered_speed_below_the_minimum_is_raised_for_the_tab():
    project = _project("ga6_normal")
    design = design_speed_values(project, project.speeds).vc
    shipped = [r.v_kt for r in tab.build_tabs(project)]
    project.speeds.chosen_vc = 0.5 * design          # below the regulation's minimum
    raised = design_speed_values(project, project.speeds).vc
    assert raised > 0.5 * design
    low = [r.v_kt for r in tab.build_tabs(project)]
    assert low and all(v == pytest.approx(raised, rel=1e-9) for v in low)
    assert shipped and all(v == pytest.approx(design, rel=1e-9) for v in shipped)


def test_the_entered_speeds_stand_where_strspeed_cannot_run():
    """A project with no aero coefficients has no derived speeds: what is entered is
    returned as entered, a blank as nothing, and VS as zero."""
    project = _project("ga6_normal")
    project.aero_coeffs = None
    project.speeds.chosen_vd = None
    vc, vd, vs = cruise_dive_stall(project, project.speeds)
    assert vc == project.speeds.chosen_vc and vd is None and vs == 0.0


def test_no_module_outside_strspeed_reads_a_chosen_speed():
    offenders = []
    for folder, _dirs, files in os.walk(os.path.join(_ROOT, "sloads", "modules")):
        for file in files:
            if not file.endswith(".py") or file == "structural_speeds.py":
                continue
            with open(os.path.join(folder, file), encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    code = line.split("#", 1)[0]
                    if re.search(r"\.chosen_v[cd]\b", code):
                        offenders.append(f"{file}:{number}")
    assert not offenders, offenders


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
