"""The #432 estimate of the tuned gust against the delivered Pratt gust.

``scripts/gust_tuned_vs_pratt.py`` sizes the dynamic gust that sloads does not
calculate (14 CFR 25.341(a), ``reference/14CFR_25_341_gust_and_turbulence.md``)
on the ``atr42_300`` fixture. Its numbers are quoted in
``docs/30_future/04_far25_gap_analysis.md`` rows 25.341(a)/(b),
``docs/20_theory/04_scope_and_applicability.md`` and the ``dynamic-gust``
entry of ``docs/30_future/limitations.yaml``. These tests check the model
against invariants it must meet and pin the quoted numbers, so a change to the
fixture or the envelope that moves them fails here (P1 rule 7).
"""

import math
import os
import sys

import numpy as np
import pytest

from sloads.constants import GUST_LOAD_FACTOR_DIVISOR, gust_alleviation_factor

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "scripts"))

import gust_tuned_vs_pratt as g  # noqa: E402


@pytest.fixture(scope="module")
def cases():
    return g.fixture_cases()


def test_the_script_reads_the_delivered_pratt_increment(cases):
    """Its inputs are the envelope's: Pratt's formula on them gives the GUST +C increment."""
    for ac in cases:
        kg = gust_alleviation_factor(ac.mu)
        dn = kg * g.UDE_VC_FPS * ac.v_kt * ac.a_per_rad / (GUST_LOAD_FACTOR_DIVISOR * ac.wing_loading)
        assert math.isclose(dn, ac.pratt_dn, rel_tol=5e-3), ac.name  # band: the delivered point balances within the ±0.005 NZ stop, 0.32 % of the 1.545 increment


def test_the_flight_profile_factor_reproduces_the_issue_figure():
    """25.341(a)(6) on #432's R1 = 0.984, R2 = 0.898, Zmo = 25,000 ft: Fg = 0.918."""
    assert math.isclose(g.flight_profile_factor(0.984, 0.898, 25000.0), 0.918, abs_tol=5e-4)
    # at Zmo = 250,000 ft and R1 = R2 = 1 the two parts are 0 and 1
    assert math.isclose(g.flight_profile_factor(1.0, 1.0, 250000.0), 0.5, rel_tol=1e-12)


def test_the_plunge_lag_has_its_limits():
    """An airplane too heavy to move takes the full gust (factor -> 1); a gust far longer
    than the lag is ridden out (factor -> 0); the closed form matches a step integration."""
    assert g.plunge_factor(120.0, 1.0e7) > 0.999
    assert g.plunge_factor(1.0e6, 10.0) < 1.0e-3
    h, lag = 120.0, 300.0
    s, f = g.plunge_history(h, lag, n=20001)
    u = 0.5 * (1.0 - np.cos(np.pi * s / h))
    v = np.zeros_like(s)
    for i in range(1, s.size):
        v[i] = v[i - 1] + (s[i] - s[i - 1]) * (u[i - 1] - v[i - 1]) / lag
    assert np.max(np.abs((u - v) - f)) < 1e-3


def test_quasi_steady_lift_over_states_pratt_at_pratts_gradient(cases):
    """Pratt's Kg carries the unsteady lag, so it sits below the quasi-steady factor."""
    for ac in cases:
        assert 0.85 < g.lag_ratio(ac) < 0.95, ac.name


def test_the_quoted_numbers(cases):
    """The rigid ranges the gap analysis, the scope page and the register quote."""
    rigid, lagged = [], []
    for ac in cases:
        _, dn = g.tuned_rigid(ac)
        rigid.append(dn / ac.pratt_dn)
        lagged.append(dn * g.lag_ratio(ac) / ac.pratt_dn)
    assert min(rigid) > 0.905 and max(rigid) < 0.935        # "7-9 % below"
    assert min(lagged) > 0.82 and max(lagged) < 0.84        # "about 17 % below"


if __name__ == "__main__":  # zero-dependency self-runner
    raise SystemExit(pytest.main([__file__, "-q", "-n0"]))
