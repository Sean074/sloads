"""A non-finite number in a project file is refused by its JSON path (#529 item 30).

Python's JSON reader accepts ``NaN``, ``Infinity`` and ``-Infinity``, which JSON
does not. ``flight_loads.xtc = NaN`` loaded clean and surfaced as an unnamed
solver non-convergence. The reader's one funnel, ``io.project_from_dict``,
refuses it, so a file, an upload and the JSON editor are all covered.
"""

import json
import math
import os

import pytest

from sloads import io

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_ATR = os.path.join(_EXAMPLES, "atr42_300.project.json")


def _write(tmp_path, data):
    path = tmp_path / "p.project.json"
    path.write_text(json.dumps(data), encoding="utf-8")   # json writes NaN as NaN
    return str(path)


@pytest.mark.parametrize("value, token", [
    (float("nan"), "NaN"), (math.inf, "Infinity"), (-math.inf, "-Infinity")])
def test_a_non_finite_scalar_is_refused_by_its_path(tmp_path, value, token):
    data = json.loads(open(_ATR, encoding="utf-8").read())
    data["flight_loads"]["xtc"] = value
    with pytest.raises(ValueError, match=rf"^flight_loads\.xtc: {token} is not a value"):
        io.load_project(_write(tmp_path, data))


def test_a_non_finite_list_member_is_named_with_its_index(tmp_path):
    data = json.loads(open(_ATR, encoding="utf-8").read())
    data["weight"]["cg_cases"][1]["weight_lb"] = float("nan")
    with pytest.raises(ValueError, match=r"weight\.cg_cases\[1\]\.weight_lb: NaN is not a value"):
        io.load_project(_write(tmp_path, data))


def test_the_dict_path_refuses_too():
    """The GUI upload and the JSON editor reach project_from_dict without a file."""
    data = json.loads(open(_ATR, encoding="utf-8").read())
    data["flight_loads"]["xtc"] = float("nan")
    with pytest.raises(ValueError, match=r"flight_loads\.xtc: NaN"):
        io.project_from_dict(data)


def test_every_shipped_example_is_finite():
    for name in sorted(os.listdir(_EXAMPLES)):
        if name.endswith(".project.json"):
            data = json.loads(open(os.path.join(_EXAMPLES, name), encoding="utf-8").read())
            assert io.non_finite_paths(data) == [], name


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
