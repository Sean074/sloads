"""Render the theory-manual convention figures as SVGs.

Draws the schematic figures ``docs/20_theory/ch02_conventions.md`` and
``ch03_airspeeds_envelope.md`` embed: the airplane axes and positive-sense
diagram, the wing planform with the LRA and the chordwise stations, the
handedness reflection rule, and a representative V-n envelope with the case
inventory labelled; and the control-effectiveness figures of
``ch05_empennage_loads.md``. Every convention figure is a **schematic drawn
from the conventions charter** (`docs/10_standard/CONVENTIONS.md` §1/§7.1),
not from any fixture: no project file is read, so the figures cannot drift when
example data does. The one drawn from equations (the V-n sketch) uses round
illustrative numbers labelled as such in the chapter, not Appendix A's. The
control-effectiveness figures plot the calc package's own chart functions
(``sloads.modules._vtail``) against the digitised book figure they fit
(``tests/data/dommasch_fig_12.json``, the one owner the closure tests read).
The span-load benchmark figure of ``ch04_wing_loads.md`` plots the two loadings
``scripts/vspaero_span_load.py`` returns, the ones its test compares (#443).

Usage::

    .venv/bin/python scripts/render_theory_figures.py            # write all
    .venv/bin/python scripts/render_theory_figures.py --only vn  # one figure

Requires matplotlib (declared in the ``dev`` extra). Output:
``docs/20_theory/figures/*.svg`` (checked in; re-run after editing).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Callable, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Polygon

OUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "docs",
    "20_theory",
    "figures",
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

AX_KW = dict(color="0.15", lw=1.6)

DOMMASCH_JSON = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "tests", "data", "dommasch_fig_12.json",
)


def _arrow(ax, x0, y0, dx, dy, label, *, color="0.15", lw=1.6, ls="-", pad=0.35):
    ax.add_patch(
        FancyArrowPatch(
            (x0, y0),
            (x0 + dx, y0 + dy),
            arrowstyle="-|>",
            mutation_scale=16,
            color=color,
            lw=lw,
            linestyle=ls,
        )
    )
    norm = math.hypot(dx, dy) or 1.0
    ax.text(
        x0 + dx + pad * dx / norm,
        y0 + dy + pad * dy / norm,
        label,
        ha="center",
        va="center",
        fontsize=11,
        color=color,
    )


def _curl(ax, cx, cy, r, label, *, color="0.35", start=210, end=-30):
    """A curved 'positive rotation' arrow about a point, right-handed on the page."""
    ax.add_patch(
        FancyArrowPatch(
            (cx + r * math.cos(math.radians(start)), cy + r * math.sin(math.radians(start))),
            (cx + r * math.cos(math.radians(end)), cy + r * math.sin(math.radians(end))),
            connectionstyle=f"arc3,rad={0.8}",
            arrowstyle="-|>",
            mutation_scale=12,
            color=color,
            lw=1.3,
        )
    )
    ax.text(cx, cy - r - 0.45, label, ha="center", va="top", fontsize=9.5, color=color)


def fig_axes_signs() -> None:
    """Airplane axes (+aft/+right/+up) and the positive moment senses, plan + side."""
    fig, (axp, axs) = plt.subplots(1, 2, figsize=(10.5, 5.0))

    # --- plan view: x aft (down the page), y right ---
    axp.set_title("Plan view (from above)", fontsize=11)
    body = Polygon(
        [(-0.35, 3.2), (0.35, 3.2), (0.55, -0.5), (0.25, -3.4), (-0.25, -3.4), (-0.55, -0.5)],
        closed=True,
        facecolor="0.92",
        edgecolor="0.55",
    )
    axp.add_patch(body)
    wing = Polygon(
        [(-3.6, 0.4), (3.6, 0.4), (3.6, -0.7), (-3.6, -0.7)],
        closed=True,
        facecolor="0.85",
        edgecolor="0.55",
    )
    axp.add_patch(wing)
    tail = Polygon(
        [(-1.5, -3.35), (1.5, -3.35), (1.5, -2.75), (-1.5, -2.75)],
        closed=True,
        facecolor="0.85",
        edgecolor="0.55",
    )
    axp.add_patch(tail)
    # +x aft is *down* the page in this plan view; +y right.
    _arrow(axp, 0, 0, 0, -1.7, "", **AX_KW)
    axp.text(1.15, -2.05, "+x (aft,\nfuselage station)", fontsize=11, color="0.15")
    _arrow(axp, 0, 0, 2.6, 0, "+y (right,\nbutt line)", **AX_KW)
    axp.plot(0, 0, "o", color="0.15", ms=4)
    axp.text(-0.25, 0.35, "origin:\ndatum", fontsize=8.5, ha="right", color="0.35")
    _curl(axp, 0, -4.3, 0.55, "+mz = nose to port (yaw left)")
    axp.set_xlim(-5, 5)
    axp.set_ylim(-5.6, 4.2)

    # --- side view: x aft (right on page), z up ---
    axs.set_title("Side view (from starboard)", fontsize=11)
    fus = Polygon(
        [(-3.4, 0.15), (-2.3, 0.75), (2.2, 0.75), (3.3, 0.35), (3.3, -0.25), (-2.3, -0.55), (-3.4, -0.15)],
        closed=True,
        facecolor="0.92",
        edgecolor="0.55",
    )
    axs.add_patch(fus)
    vtail = Polygon(
        [(2.35, 0.65), (3.15, 2.3), (3.55, 2.3), (3.3, 0.5)],
        closed=True,
        facecolor="0.85",
        edgecolor="0.55",
    )
    axs.add_patch(vtail)
    _arrow(axs, 0, 0, 2.6, 0, "+x (aft)", **AX_KW)
    _arrow(axs, 0, 0, 0, 2.2, "+z (up,\nwaterline)", **AX_KW)
    _arrow(axs, -1.0, 1.6, 0, 1.1, "+fz = lift", color="C0")
    _arrow(axs, -0.4, -1.35, 1.1, 0, "+fx = drag", color="C0")
    _curl(axs, 0, -1.5, 0.55, "+my = nose-up pitch")
    axs.text(
        0,
        -3.35,
        "+mx = starboard wing up (roll to port)\nright-handed triad: x aft, y right, z up",
        ha="center",
        fontsize=9.5,
        color="0.35",
    )
    axs.set_xlim(-4.6, 5.4)
    axs.set_ylim(-4.0, 3.4)

    for ax in (axp, axs):
        ax.set_aspect("equal")
        ax.axis("off")
    fig.suptitle("sloads airplane axes and positive senses (CONVENTIONS.md §1)", fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "axes_and_signs.svg"))
    plt.close(fig)


def fig_planform_lra() -> None:
    """A tapered swept half-wing: LRA at ref_axis_pct chord, 25/50% stations, strip loads.

    Drawn root-at-left with the span horizontal; +x (aft) points down the page,
    so the leading edge is the upper boundary.
    """
    fig, ax = plt.subplots(figsize=(10.0, 5.6))
    span, cr, ct, sweep_le = 10.0, 3.0, 1.4, 0.25

    def chord(y: float) -> float:
        return cr + (ct - cr) * y / span

    def x_le(y: float) -> float:
        return sweep_le * y

    # planform: horizontal axis = y (span), vertical = -x so +x aft is down
    ax.add_patch(
        Polygon(
            [(0, -x_le(0)), (span, -x_le(span)), (span, -(x_le(span) + ct)), (0, -cr)],
            closed=True,
            facecolor="0.93",
            edgecolor="0.5",
        )
    )
    for frac, style, label in (
        (0.25, dict(color="C0", lw=1.2, ls="--"), "25% chord"),
        (0.40, dict(color="C3", lw=2.0, ls="-"), "LRA (ref_axis_pct — the assumed elastic axis)"),
        (0.50, dict(color="C0", lw=1.2, ls=":"), "50% chord"),
    ):
        xs = [-(x_le(y) + frac * chord(y)) for y in (0.0, span)]
        ax.plot([0, span], xs, **style)
        y_lab = {0.25: xs[1] + 1.0, 0.40: xs[1], 0.50: xs[1] - 1.0}[frac]
        ax.plot([span, span + 0.5], [xs[1], y_lab], color=style["color"], lw=0.7)
        ax.text(span + 0.65, y_lab, label, fontsize=9.5, color=style["color"], va="center")

    # a strip with its load and torsion arm
    y0 = 5.4
    c = chord(y0)
    ax.add_patch(
        Polygon(
            [
                (y0 - 0.25, -x_le(y0)),
                (y0 + 0.25, -x_le(y0)),
                (y0 + 0.25, -(x_le(y0) + c)),
                (y0 - 0.25, -(x_le(y0) + c)),
            ],
            closed=True,
            facecolor="C0",
            alpha=0.15,
            edgecolor="C0",
        )
    )
    x_cp = x_le(y0) + 0.30 * c
    x_lra = x_le(y0) + 0.40 * c
    ax.plot(y0, -x_cp, "o", color="C0", ms=5)
    ax.annotate(
        "strip lift fz at the strip\ncentre of pressure",
        (y0, -x_cp),
        xytext=(y0 - 0.7, -x_cp + 2.0),
        fontsize=9,
        color="C0",
        ha="center",
        arrowprops=dict(arrowstyle="->", color="C0", lw=0.9),
    )
    ax.annotate(
        "",
        (y0, -x_lra),
        (y0, -x_cp),
        arrowprops=dict(arrowstyle="-|>", color="C3", lw=1.6),
    )
    ax.annotate(
        "chordwise arm → torsion myy\nabout the LRA (+myy = LE up)",
        (y0, -x_lra),
        xytext=(y0 + 0.5, -x_lra - 2.1),
        fontsize=9,
        color="C3",
        arrowprops=dict(arrowstyle="->", color="C3", lw=0.9),
    )
    ax.annotate(
        "root (y = 0): Sz, Mxx, Myy, −Mzz stated here",
        (0.05, -cr * 0.5),
        xytext=(0.4, -cr - 1.6),
        fontsize=9,
        color="0.3",
        arrowprops=dict(arrowstyle="->", color="0.5"),
    )
    ax.text(1.2, -x_le(1.2) + 0.35, "leading edge", fontsize=8.5, color="0.45")
    _arrow(ax, -0.8, 0.6, 2.2, 0.0, "", **AX_KW)
    ax.text(2.05, 0.95, "+y (butt line)", fontsize=11, color="0.15")
    _arrow(ax, -0.8, 0.6, 0.0, -2.0, "+x (aft)", **AX_KW)
    ax.set_xlim(-1.8, span + 4.6)
    ax.set_ylim(-cr - 2.6, 2.2)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(
        "Wing planform (from above, root at left), the load reference axis and the chordwise stations\n"
        "(CONVENTIONS.md §1: torsion is about the LRA and names its axis)",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "planform_lra.svg"))
    plt.close(fig)


def fig_handedness() -> None:
    """The reflection rule: y -> -y flips fy (true vector) and mx/mz (axial), not fz/my."""
    fig, (axr, axl) = plt.subplots(1, 2, figsize=(10.5, 4.6))
    for ax, hand, sgn in ((axr, "starboard case (…R)", +1), (axl, "port twin (…L) — derived by reflection", -1)):
        ax.set_title(hand, fontsize=11)
        ax.add_patch(
            Polygon(
                [(-0.3, 2.6), (0.3, 2.6), (0.45, -0.4), (0.2, -2.8), (-0.2, -2.8), (-0.45, -0.4)],
                closed=True,
                facecolor="0.92",
                edgecolor="0.55",
            )
        )
        ax.add_patch(
            Polygon(
                [(-3.0, 0.3), (3.0, 0.3), (3.0, -0.55), (-3.0, -0.55)],
                closed=True,
                facecolor="0.85",
                edgecolor="0.55",
            )
        )
        _arrow(ax, 0.0, -2.3, sgn * 1.7, 0.0, "fin side load fy\n(sign flips)", color="C3")
        _arrow(ax, 0.0, 1.6, 0.0, 1.2, "fz, my\nunchanged", color="C0")
        _curl(ax, 0, -4.0, 0.5, f"mx, mz reverse ({'+' if sgn > 0 else '−'})")
        ax.set_xlim(-4.6, 4.6)
        ax.set_ylim(-5.4, 3.6)
        ax.set_aspect("equal")
        ax.axis("off")
    fig.suptitle(
        "Handedness: the opposite-hand twin is reflection y → −y at assembly\n"
        "forces are true vectors (only fy flips); moments are axial vectors "
        "(mx, mz flip, my does not) — CONVENTIONS.md §7.1",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.90))
    fig.savefig(os.path.join(OUT_DIR, "handedness.svg"))
    plt.close(fig)


def fig_vn_envelope() -> None:
    """A representative V-n envelope with the corner-point case inventory labelled."""
    fig, ax = plt.subplots(figsize=(9.5, 6.0))
    n_pos, n_neg = 3.8, -1.52
    vs, vc, vd = 60.0, 160.0, 210.0
    va = vs * math.sqrt(n_pos)
    vs_inv = vs * math.sqrt(abs(n_neg))

    v_stall = list(range(0, int(va) + 1))
    ax.plot(v_stall, [(v / vs) ** 2 for v in v_stall], color="0.2", lw=1.6)
    v_stall_n = list(range(0, int(vs_inv) + 1))
    ax.plot(v_stall_n, [-((v / vs) ** 2) * (abs(n_neg) / ((vs_inv / vs) ** 2)) for v in v_stall_n], color="0.2", lw=1.6)
    # manoeuvre boundary
    ax.plot([va, vd, vd, vc, vs_inv], [n_pos, n_pos, 0, n_neg, n_neg], color="0.2", lw=1.6)
    ax.axhline(0, color="0.75", lw=0.8)

    # gust lines from (0, 1)
    for v_ref, slope_scale, ls in ((vc, 1.0, "--"), (vd, 0.5, ":")):
        for sgn in (+1, -1):
            ax.plot([0, v_ref], [1, 1 + sgn * slope_scale * 0.0155 * v_ref], color="C0", lw=1.1, ls=ls)
    ax.plot([0], [1], "o", color="C0", ms=4)

    pts = {
        "PHAA": (va, n_pos, (-28, 10)),
        "PLAA": (vd, n_pos, (6, 10)),
        "NHAA": (vs_inv, n_neg, (-34, -16)),
        "NLAA": (vc, n_neg, (6, -16)),
        "dive": (vd, 0.0, (8, -4)),
    }
    for name, (x, y, off) in pts.items():
        ax.plot(x, y, "s", color="C3", ms=6)
        ax.annotate(name, (x, y), xytext=off, textcoords="offset points", fontsize=10, color="C3")

    for x, lab in ((vs, "VS"), (va, "VA"), (vc, "VC"), (vd, "VD")):
        ax.axvline(x, color="0.85", lw=0.8, zorder=0)
        ax.text(x, -2.35, lab, ha="center", fontsize=10, color="0.35")

    ax.text(6, 3.9, "gust lines at VC (dashed) and VD (dotted), ± from n = 1", fontsize=9.5, color="C0")
    ax.text(va * 0.62, 1.05, "stall boundary\nn = (V/VS)²", fontsize=9.5, color="0.35", ha="center")
    ax.set_xlim(0, vd * 1.13)
    ax.set_ylim(-2.6, 4.6)
    ax.set_xlabel("equivalent airspeed (KEAS)")
    ax.set_ylabel("load factor n")
    ax.set_title(
        "A representative V-n envelope and its case inventory (illustrative numbers, not Appendix A)\n"
        "corner points + gust intersections are the candidate conditions handed downstream",
        fontsize=11,
    )
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "vn_envelope.svg"))
    plt.close(fig)


def _dommasch() -> dict:
    with open(DOMMASCH_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def _clean(ax) -> None:
    ax.grid(color="0.9", lw=0.6)
    ax.spines[["top", "right"]].set_visible(False)


def fig_ef_chart_fits() -> None:
    """Subroutine 10000's two listings against Dommasch fig 12:3 (ratios 0.15, 0.30)."""
    from sloads.modules._vtail import large_deflection_factor

    data = _dommasch()["fig_12_3"]
    defl = data["deflection_deg"]
    xs = [i * 0.25 for i in range(121)]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6), sharey=True)
    for ax, ratio in zip(axes, ("0.15", "0.30")):
        dcl = data["delta_cl"][ratio]
        slope = sum(a / b for a, b in zip(dcl[:3], defl[:3])) / 3.0
        ax.plot(defl, [a / (slope * b) for a, b in zip(dcl, defl)], "o", color="0.2", ms=4.5,
                label="Dommasch fig 12:3 (digitised)")
        ax.plot(xs, [large_deflection_factor(x, float(ratio), surface="rudder") for x in xs],
                color="C0", lw=1.8, label="ONENGOUT.BAS curve (rudder)")
        ax.plot(xs, [large_deflection_factor(x, float(ratio), surface="elevator") for x in xs],
                color="C3", lw=1.8, ls="--", label="SELECT.BAS curve (elevator)")
        ax.set_title(f"area (chord) ratio {ratio}", fontsize=11)
        ax.set_xlabel("control deflection δ (deg)")
        ax.set_xlim(0, 30)
        ax.set_ylim(0.45, 1.08)
        _clean(ax)
    axes[0].set_ylabel("large-deflection factor EF")
    axes[0].legend(frameon=False, fontsize=9, loc="lower left")
    fig.suptitle("Subroutine 10000 against the figure it fits — the two curves the listings differ on",
                 fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(OUT_DIR, "ef_chart_fits.svg"))
    plt.close(fig)


def fig_ef_family() -> None:
    """EF against deflection for a family of area ratios, per surface as used."""
    from sloads.modules._vtail import large_deflection_factor

    xs = [i * 0.25 for i in range(121)]
    ratios = (0.10, 0.15, 0.20, 0.30, 0.40, 0.50)
    panels = (("rudder", "rudder — one-engine-out march\n(ONENGOUT.BAS curves)"),
              ("elevator", "elevator — SELECT unchecked manoeuvre\n(SELECT.BAS curves)"))
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.9), sharey=True)
    for ax, (surface, title) in zip(axes, panels):
        for i, r in enumerate(ratios):
            note = " (extrapolated)" if r > 0.40 else " (interpolated to EF = 1 at 0)" if r < 0.15 else ""
            ax.plot(xs, [large_deflection_factor(x, r, surface=surface) for x in xs],
                    color=plt.cm.viridis(i / (len(ratios) - 0.5)), lw=1.7,
                    ls=":" if note else "-", label=f"{r:.2f}{note}")
        ax.set_title(title, fontsize=10.5)
        ax.set_xlabel("control deflection δ (deg)")
        ax.set_xlim(0, 30)
        ax.set_ylim(0.3, 1.12)
        _clean(ax)
    axes[0].set_ylabel("large-deflection factor EF")
    axes[0].legend(title="control / surface area ratio", frameon=False, fontsize=8.5,
                   title_fontsize=9, loc="lower left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "ef_family.svg"))
    plt.close(fig)


def fig_control_effectiveness() -> None:
    """The small-deflection cubic EFFECTV against Dommasch fig 12:4."""
    from sloads.modules._vtail import rudder_effectiveness

    data = _dommasch()
    a0 = data["section_lift_slope_per_deg"]
    f = data["fig_12_4"]
    rs = [i * 0.005 for i in range(101)]
    fig, ax = plt.subplots(figsize=(7.6, 4.8))
    ax.axvspan(0.15, 0.40, color="0.94", zorder=0)
    ax.text(0.275, 0.05, "range of the book's test data", ha="center", fontsize=9, color="0.4")
    ax.plot(rs, [rudder_effectiveness(r) for r in rs], color="C0", lw=1.8,
            label="EFFECTV cubic (SELECT.BAS / ONENGOUT.BAS)")
    ax.plot(f["chord_ratio"], [v / a0 for v in f["dcl_ddelta_per_deg"]], "o", color="0.2", ms=5,
            label=f"Dommasch fig 12:4 ÷ section lift slope {a0:g} /deg")
    ax.set_xlabel("control / surface area ratio  (chord ratio in the book)")
    ax.set_ylabel("small-deflection effectiveness  dα/dδ")
    ax.set_xlim(0, 0.5)
    ax.set_ylim(0, 0.75)
    _clean(ax)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_title("Small-deflection control effectiveness against area ratio", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "control_effectiveness.svg"))
    plt.close(fig)


def fig_rudder_camber_load() -> None:
    """What EF does to a camber load: linear against chart, illustrative ratio 0.35."""
    from sloads.modules._vtail import large_deflection_factor

    ratio = 0.35
    xs = [i * 0.25 for i in range(121)]
    fig, ax = plt.subplots(figsize=(7.6, 4.8))
    ax.plot(xs, [x / 30.0 for x in xs], color="0.2", lw=1.6, ls="--",
            label="EF = 1 (SELECT's static rudder conditions, entered factor)")
    ax.plot(xs, [x * large_deflection_factor(x, ratio, surface="rudder") / 30.0 for x in xs],
            color="C0", lw=1.8, label="EF from the chart (one-engine-out march)")
    ef30 = large_deflection_factor(30.0, ratio, surface="rudder")
    ax.annotate(f"EF = {ef30:.2f} at 30°", (30, ef30), xytext=(-78, -22),
                textcoords="offset points", fontsize=9.5, color="C0")
    ax.set_xlabel("rudder deflection δ (deg)")
    ax.set_ylabel("camber load  ÷  linear load at 30°")
    ax.set_xlim(0, 30.5)
    ax.set_ylim(0, 1.05)
    _clean(ax)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_title("Rudder camber load against deflection, area ratio 0.35 (illustrative)", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "rudder_camber_load.svg"))
    plt.close(fig)


def fig_span_load_benchmark() -> None:
    """Schrenk against VSPAERO on the ATR 42 wing: the loading, and the difference."""
    import vspaero_span_load as v

    ref = v.reference()
    _, aero = v._fixture()
    fig, (top, low) = plt.subplots(2, 1, figsize=(7.6, 7.2), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})
    for operating, color, name in ((False, "C0", "additive (per unit CL)"),
                                   (True, "C3", f"operating, CL {aero.target_cl:g}, twisted")):
        ours = v.sloads_loading(operating)
        theirs = v.vspaero_loading(ref, aero.target_cl if operating else None)
        top.plot(theirs[0], theirs[1], color=color, lw=1.6, label=f"VSPAERO, {name}")
        top.plot(ours[0], ours[1], "o", color=color, ms=4.5, mfc="white",
                 label=f"sloads (Schrenk), {name}")
        low.plot(ours[0], [100.0 * (g / v.at(theirs, e) - 1.0) for e, g in zip(ours[0], ours[1])],
                 "o-", color=color, ms=4, lw=1.0, mfc="white", label=name)
    top.set_ylabel("span loading  c·cl / (mean chord · CL)")
    top.set_ylim(0, 1.4)
    top.legend(frameon=False, fontsize=9, loc="lower left")
    top.set_title("ATR 42-300 wing alone: Schrenk span load against VSPAERO (vortex lattice)",
                  fontsize=11)
    low.axhspan(-10, 10, color="0.94", zorder=0)
    low.axvspan(0.95, 1.0, color="0.80", zorder=1)
    low.text(0.02, 7.2, "gate: local loading within ±10 %", fontsize=9, color="0.4")
    low.text(0.945, -17.5, "not gated:\nreference not\nmesh-converged", fontsize=8, color="0.3",
             ha="right")
    low.axhline(0, color="0.5", lw=0.8)
    low.set_ylabel("sloads − VSPAERO, %")
    low.set_xlabel("spanwise station  y / (b/2)")
    low.set_xlim(0, 1)
    low.set_ylim(-20, 20)
    for ax in (top, low):
        _clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "span_load_benchmark.svg"))


def fig_span_load_mesh() -> None:
    """The reference's own mesh study: VSPAERO's centre of lift as the mesh refines."""
    import vspaero_span_load as v

    ref = v.reference()
    study = ref["mesh_study"]
    strips = [row["spanwise_strips"] for row in study]
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    for key, operating, color, name in (
            ("centre_of_lift_additive", False, "C0", "additive"),
            ("centre_of_lift_operating", True, "C3", "operating")):
        ours = v.centre_of_lift(v.sloads_loading(operating))
        ax.plot(strips, [row[key] for row in study], "s-", color=color, lw=1.4, ms=5,
                label=f"VSPAERO, {name}")
        ax.axhline(ours, color=color, lw=1.2, ls="--", label=f"sloads (Schrenk), {name}")
    gated = next(row for row in study if row["mesh"] == ref["mesh"])
    ax.axvline(gated["spanwise_strips"], color="0.6", lw=0.8, ls=":")
    ax.text(gated["spanwise_strips"] * 0.97, 0.4258, "the checked-in reference", fontsize=9,
            color="0.4", va="bottom", ha="right")
    ax.set_xscale("log", base=2)
    ax.set_xticks(strips, [f"{row['mesh']}\n{n} strips" for row, n in zip(study, strips)])
    ax.set_ylabel("centre of lift  y / (b/2)")
    ax.set_ylim(0.425, 0.455)
    _clean(ax)
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    ax.set_title("Mesh study: VSPAERO's spanwise centre of lift on the ATR 42-300 wing",
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "span_load_mesh_study.svg"))


FIGURES: Dict[str, Callable[[], None]] = {
    "span_load": fig_span_load_benchmark,
    "span_load_mesh": fig_span_load_mesh,
    "axes": fig_axes_signs,
    "camber_load": fig_rudder_camber_load,
    "effectiveness": fig_control_effectiveness,
    "ef_family": fig_ef_family,
    "ef_fits": fig_ef_chart_fits,
    "planform": fig_planform_lra,
    "handedness": fig_handedness,
    "vn": fig_vn_envelope,
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", choices=sorted(FIGURES), help="render one figure")
    args = parser.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    names = [args.only] if args.only else sorted(FIGURES)
    for name in names:
        FIGURES[name]()
        print(f"rendered figure {name!r} into {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
