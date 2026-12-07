#!/usr/bin/env python3
"""The VSPAERO span-load reference for the ATR 42 wing, and how sloads is compared with it.

**Why this exists (#443).** Every other gate on a concept-mode load is internal:
the loads close on ``n W``, or two producers inside sloads agree. This is the
one comparison with a solver sloads does not contain. OpenVSP's VSPAERO, a
vortex-lattice code, solves the fixture's wing planform, and the Schrenk span
load of ``sloads.modules.airloads`` is compared with it
(``tests/test_airloads.py``; written up in ``docs/20_theory/ch04_wing_loads.md``).

**It validates the span-load shape and nothing else.** A wing alone,
incompressible, rigid, attached flow. The gust factor, the tail load and the
body carry-over are not in it.

**Two halves.**

* *Building the reference* needs OpenVSP and is run by hand::

      .venv/bin/python scripts/vspaero_span_load.py --openvsp <OpenVSP folder>

  It writes the OpenVSP input file (:data:`INPUT_FILE`, an AngelScript that
  builds the wing and runs the solver), runs it at each mesh of
  :data:`MESHES`, and writes :data:`REFERENCE` from the :data:`REFERENCE_MESH`
  run with the mesh study beside it. Both files are checked in.
* *Reading the reference* needs nothing but the checked-in table: CI has no
  OpenVSP. :func:`vspaero_loading` and :func:`sloads_loading` return the two
  span loads in one form, and the test and the theory figure both call them.

**The reference cannot outlive its wing.** The table records the planform and
twist it was solved on, and the input file is this script's own output for
the fixture; ``tests/test_airloads.py`` fails if either no longer matches.

**One model, two angles of attack.** The solver is linear, so the twisted
wing at two angles gives both of Schrenk's parts: the difference of the two
loadings is the additive distribution, and their combination at a lift
coefficient is the operating one.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = "atr42_300"
SURFACE = "wing"
REFERENCE = ROOT / "tests" / "data" / f"vspaero_{FIXTURE}_{SURFACE}.json"
INPUT_FILE = ROOT / "tests" / "data" / f"vspaero_{FIXTURE}_{SURFACE}.vspscript"

#: Mesh name -> (spanwise strips per side, chordwise points round the section).
MESHES: Dict[str, Tuple[int, int]] = {
    "coarse": (24, 17), "middle": (48, 33), "fine": (96, 49), "finest": (192, 65)}
#: The mesh the checked-in table and input file are from.
REFERENCE_MESH = "fine"
#: The two angles of attack the linear solution is built from, degrees.
ALPHAS_DEG = (0.0, 5.0)

Loading = Tuple[List[float], List[float], List[float]]


# --------------------------------------------------------------------------- #
# The wing, from the fixture                                                  #
# --------------------------------------------------------------------------- #

def _fixture():
    from sloads import io
    from sloads.modules import airloads

    project = io.load_project(str(ROOT / "examples" / f"{FIXTURE}.project.json"))
    geom = project.geometry.by_name(SURFACE)
    aero = next(s for s in airloads.resolve_aero_surfaces(project) if s.name == SURFACE)
    return geom, aero


def wing_definition() -> dict:
    """The fixture wing as the solver is given it: planform, twist, reference dimensions."""
    geom, aero = _fixture()
    le = [[float(x), float(y)] for x, y in geom.leading_edge]
    te = [[float(x), float(y)] for x, y in geom.trailing_edge]
    if [p[1] for p in le] != [p[1] for p in te]:
        raise SystemExit("the leading and trailing edges break at different stations")
    twist_y, twist_deg = [float(y) for y, _ in aero.twist], [float(a) for _, a in aero.twist]
    semi = le[-1][1]
    chords = [t[0] - x[0] for x, t in zip(le, te)]
    area = 2.0 * sum(0.5 * (chords[i] + chords[i + 1]) * (le[i + 1][1] - le[i][1])
                     for i in range(len(le) - 1))
    return {"leading_edge": le, "trailing_edge": te,
            "twist": [[y, a] for y, a in zip(twist_y, twist_deg)],
            "sref": round(area, 3), "bref": round(2.0 * semi, 3),
            "cref": round(area / (2.0 * semi), 4)}


def _interp(x: float, xs: List[float], ys: List[float]) -> float:
    if not xs:
        return 0.0
    if x <= xs[0]:
        return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def vspscript_text(wing: dict, mesh: str = REFERENCE_MESH, name: str = "wing") -> str:
    """The OpenVSP input: an AngelScript that builds the wing and runs VSPAERO."""
    le, te = wing["leading_edge"], wing["trailing_edge"]
    twist_y = [p[0] for p in wing["twist"]]
    twist_a = [p[1] for p in wing["twist"]]
    semi = le[-1][1]
    strips, chordwise = MESHES[mesh]
    panels = len(le) - 1
    out = [
        f"// {FIXTURE} {SURFACE}, alone: built from examples/{FIXTURE}.project.json by",
        "// scripts/vspaero_span_load.py (#443). Inches and degrees. Do not edit: re-run the script.",
        f"// Mesh '{mesh}': {strips} spanwise strips a side, {chordwise} points round the section.",
        "void main()",
        "{",
        '  string w = AddGeom("WING");',
        '  SetParmVal(w, "Sym_Planar_Flag", "Sym", SYM_XZ);',
    ]
    for _ in range(panels - 1):
        out.append("  InsertXSec(w, 1, XS_FOUR_SERIES);")
    out.append("  Update();")
    out.append(f'  SetParmVal(w, "Twist", "XSec_0", {_interp(le[0][1], twist_y, twist_a):.6g});')
    for i in range(panels):
        sec = f"XSec_{i + 1}"
        span = le[i + 1][1] - le[i][1]
        sweep = math.degrees(math.atan2(le[i + 1][0] - le[i][0], span))
        tess = max(3, round(strips * span / semi) + 1)
        out += [
            f"  SetDriverGroup(w, {i + 1}, SPAN_WSECT_DRIVER, ROOTC_WSECT_DRIVER, TIPC_WSECT_DRIVER);",
            f'  SetParmVal(w, "Span", "{sec}", {span:.6g});',
            f'  SetParmVal(w, "Root_Chord", "{sec}", {te[i][0] - le[i][0]:.6g});',
            f'  SetParmVal(w, "Tip_Chord", "{sec}", {te[i + 1][0] - le[i + 1][0]:.6g});',
            f'  SetParmVal(w, "Sweep", "{sec}", {sweep:.6g});',
            f'  SetParmVal(w, "Sweep_Location", "{sec}", 0.0);',
            f'  SetParmVal(w, "Dihedral", "{sec}", 0.0);',
            f'  SetParmVal(w, "Twist", "{sec}", {_interp(le[i + 1][1], twist_y, twist_a):.6g});',
            f'  SetParmVal(w, "SectTess_U", "{sec}", {tess});',
            "  Update();",
        ]
    out += [
        f'  SetParmVal(w, "Tess_W", "Shape", {chordwise});',
        "  Update();",
        f'  WriteVSPFile("{name}.vsp3", SET_ALL);',
        "  ClearVSPModel();",
        f'  ReadVSPFile("{name}.vsp3");',
        "",
        '  string cg = "VSPAEROComputeGeometry";',
        "  SetAnalysisInputDefaults(cg);",
        "  ExecAnalysis(cg);",
        "",
        '  string an = "VSPAEROSweep";',
        "  SetAnalysisInputDefaults(an);",
        f'  array<double> sref(1, {wing["sref"]:.9g});  SetDoubleAnalysisInput(an, "Sref", sref);',
        f'  array<double> bref(1, {wing["bref"]:.9g});  SetDoubleAnalysisInput(an, "bref", bref);',
        f'  array<double> cref(1, {wing["cref"]:.9g});  SetDoubleAnalysisInput(an, "cref", cref);',
        f'  array<double> a0(1, {ALPHAS_DEG[0]:.6g});  SetDoubleAnalysisInput(an, "AlphaStart", a0);',
        f'  array<double> a1(1, {ALPHAS_DEG[1]:.6g});  SetDoubleAnalysisInput(an, "AlphaEnd", a1);',
        '  array<int> na(1, 2);  SetIntAnalysisInput(an, "AlphaNpts", na);',
        '  array<double> m(1, 0.0);  SetDoubleAnalysisInput(an, "MachStart", m);',
        '  array<int> nm(1, 1);  SetIntAnalysisInput(an, "MachNpts", nm);',
        "  ExecAnalysis(an);",
        "  while (GetNumTotalErrors() > 0) { ErrorObj err = PopLastError(); Print(err.GetErrorString()); }",
        "}",
    ]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- #
# Running the solver (by hand; needs OpenVSP)                                 #
# --------------------------------------------------------------------------- #

def _parse_lod(path: Path) -> List[dict]:
    """One dict of columns per angle of attack: the starboard strips, root to tip."""
    blocks: List[dict] = []
    head: List[str] = []
    rows: Optional[List[List[str]]] = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        cells = line.split()
        if cells[:3] == ["Iter", "VortexSheet", "TrailVort"]:
            head, rows = cells, []
            continue
        if rows is None:
            continue
        if len(cells) >= 12 and cells[0].isdigit():
            rows.append(cells)
        elif rows:
            cols = {k: [float(r[head.index(k)]) for r in rows]
                    for k in ("Yavg", "Chord", "dSpan", "Cl")}
            keep = sorted((i for i, y in enumerate(cols["Yavg"]) if y > 0.0),
                          key=lambda i: cols["Yavg"][i])
            blocks.append({k: [v[i] for i in keep] for k, v in cols.items()})
            rows = None
    return blocks


def solve(openvsp: Path, wing: dict, mesh: str) -> dict:
    """Run one mesh and return its strips and the solver's version line."""
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "wing.vspscript"
        script.write_text(vspscript_text(wing, mesh), encoding="utf-8")
        done = subprocess.run([str(openvsp / "vspscript"), "-script", script.name], cwd=tmp,
                              capture_output=True, text=True, check=False)
        lod = Path(tmp) / "wing.lod"
        if not lod.exists():
            raise SystemExit(f"VSPAERO wrote no load file for mesh {mesh}:\n{done.stdout[-2000:]}")
        blocks = _parse_lod(lod)
    if len(blocks) != len(ALPHAS_DEG):
        raise SystemExit(f"mesh {mesh}: expected {len(ALPHAS_DEG)} solutions, read {len(blocks)}")
    version = re.search(r"VSPAERO v\.([\d.]+)", done.stdout)
    vsp = re.search(r"Vehicle Sketch Pad ([\d.]+)", subprocess.run(
        [str(openvsp / "vspscript"), "-help"], capture_output=True, text=True, check=False).stdout)
    return {"y": [round(v, 4) for v in blocks[0]["Yavg"]],
            "chord": [round(v, 4) for v in blocks[0]["Chord"]],
            "dspan": [round(v, 5) for v in blocks[0]["dSpan"]],
            "cl": [[round(v, 6) for v in b["Cl"]] for b in blocks],
            "solver": f"OpenVSP {vsp.group(1) if vsp else '?'}, "
                      f"VSPAERO {version.group(1) if version else '?'}, vortex lattice"}


def build(openvsp: Path) -> None:
    wing = wing_definition()
    _, aero = _fixture()
    study, table = [], None
    for mesh, (strips, chordwise) in MESHES.items():
        run = solve(openvsp, wing, mesh)
        ref = {"wing": wing, "strips": run}
        row = {"mesh": mesh, "spanwise_strips": strips, "chordwise_points": chordwise,
               "lift_slope_per_deg": round(_lift_slope(ref), 5),
               "centre_of_lift_additive": round(centre_of_lift(vspaero_loading(ref)), 4),
               "centre_of_lift_operating": round(
                   centre_of_lift(vspaero_loading(ref, aero.target_cl)), 4)}
        study.append(row)
        print(row)
        if mesh == REFERENCE_MESH:
            table = run
    assert table is not None
    solver = table.pop("solver")
    REFERENCE.write_text(json.dumps({
        "what": f"VSPAERO span load of the {FIXTURE} {SURFACE}, alone (#443)",
        "solver": solver,
        "conditions": "Mach 0, rigid, symmetric section, wing alone",
        "built_by": "scripts/vspaero_span_load.py",
        "input_file": INPUT_FILE.name,
        "mesh": REFERENCE_MESH,
        "alphas_deg": list(ALPHAS_DEG),
        "wing": wing,
        "strips": table,
        "mesh_study": study,
    }, indent=1) + "\n", encoding="utf-8")
    INPUT_FILE.write_text(vspscript_text(wing), encoding="utf-8")
    print(f"wrote {REFERENCE.relative_to(ROOT)} and {INPUT_FILE.relative_to(ROOT)}")


# --------------------------------------------------------------------------- #
# Reading the reference (CI; needs no OpenVSP)                                #
# --------------------------------------------------------------------------- #

def reference() -> dict:
    return json.loads(REFERENCE.read_text(encoding="utf-8"))


def _strip_cl(ref: dict, k: int) -> float:
    s = ref["strips"]
    return 2.0 * sum(c * cl * d for c, cl, d in zip(s["chord"], s["cl"][k], s["dspan"])) \
        / ref["wing"]["sref"]


def _lift_slope(ref: dict) -> float:
    a0, a1 = ALPHAS_DEG
    return (_strip_cl(ref, 1) - _strip_cl(ref, 0)) / (a1 - a0)


def _normalised(eta: List[float], ccl: List[float], width: List[float]) -> Loading:
    lift = sum(g * d for g, d in zip(ccl, width))
    return eta, [g / lift for g in ccl], width


def vspaero_loading(ref: dict, target_cl: Optional[float] = None) -> Loading:
    """The reference span load as ``(eta, loading, strip width)``.

    ``loading`` is ``c cl`` scaled so its integral over ``eta`` from 0 to 1 is
    1. With no ``target_cl`` it is the additive distribution (the change of
    loading with angle of attack); with one, the loading of the twisted wing at
    that lift coefficient.
    """
    s = ref["strips"]
    semi = 0.5 * ref["wing"]["bref"]
    low = [c * cl for c, cl in zip(s["chord"], s["cl"][0])]
    high = [c * cl for c, cl in zip(s["chord"], s["cl"][1])]
    step = [h - lo for h, lo in zip(high, low)]
    if target_cl is None:
        ccl = step
    else:
        f = (target_cl - _strip_cl(ref, 0)) / (_strip_cl(ref, 1) - _strip_cl(ref, 0))
        ccl = [lo + f * d for lo, d in zip(low, step)]
    return _normalised([y / semi for y in s["y"]], ccl, [d / semi for d in s["dspan"]])


def sloads_loading(operating: bool = False) -> Loading:
    """The Schrenk span load of the fixture wing, in :func:`vspaero_loading`'s form."""
    from sloads.modules import airloads

    table = airloads.schrenk_distribution(*_fixture())
    semi = 0.5 * table.span
    ccl = table.ccl_total if operating else table.ccl_additive
    return _normalised([y / semi for y in table.ye], list(ccl), [1.0 / len(table.ye)] * len(table.ye))


def centre_of_lift(loading: Loading) -> float:
    """The spanwise centre of lift as a fraction of the semi-span: root bending per unit lift."""
    eta, g, width = loading
    return sum(e * v * d for e, v, d in zip(eta, g, width))


def at(loading: Loading, eta: float) -> float:
    """``loading`` interpolated to one station."""
    return _interp(eta, loading[0], loading[1])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--openvsp", type=Path, required=True,
                    help="the OpenVSP folder, the one holding vspscript and vspaero")
    args = ap.parse_args(argv)
    if not (args.openvsp / "vspscript").exists():
        print(f"no vspscript in {args.openvsp}", file=sys.stderr)
        return 2
    build(args.openvsp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
