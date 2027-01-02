"""The text of every deck: ASCII, and a TITLE that names its case (#529 items 2-6, 12a).

A TITLE was cut at 72 columns: the hand ("-R"/"-L") was lost, weights were cut
mid-number, and the gyroscopic and 2-wheel titles of one deck were identical. Deck
text carried em dashes, plus-minus signs and pilcrows a bulk-data reader is not
obliged to read. Both are guarded here on every shipped example, on every deck
the Imperial baseline renders.
"""

import collections
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from imperial_baseline import EXAMPLES, artifacts  # noqa: E402

from sloads import io  # noqa: E402
from sloads.export.deck_format import CASE_CONTROL_WIDTH, case_title, deck_ascii  # noqa: E402
from sloads.modules.balance import build_balanced_cases  # noqa: E402
from sloads.modules.balance.queries import (  # noqa: E402
    identical_load_sets,
    inertia_nz,
    nz_statement,
)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: The deck channels of the baseline (the rest are CSVs).
_DECKS = ("sbeam/lra_model", "sbeam/balanced_deck", "sbeam/mass_model",
          "sbeam/mass_check", "sbeam/oew_mass", "sbeam/lra_mass")


def _decks():
    for example in EXAMPLES:
        arts = artifacts(example)
        for channel in _DECKS:
            if channel in arts:
                yield example, channel, arts[channel]


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_deck_line_is_ascii(example):
    bad = [(channel, n, line) for ex, channel, text in _decks() if ex == example
           for n, line in enumerate(text.splitlines(), 1) if not line.isascii()]
    assert not bad, bad[:5]


def _subcases(deck: str):
    """``{sid: (title, cards)}`` of a deck: the TITLE under each SUBCASE and the
    sorted FORCE/MOMENT cards of its load set, the SID field dropped."""
    titles, current = {}, None
    cards = collections.defaultdict(list)
    for line in deck.splitlines():
        m = re.match(r"SUBCASE (\d+)$", line)
        if m:
            current = m.group(1)
        elif line.startswith("  TITLE = ") and current:
            titles[current] = line
        elif line.startswith(("FORCE,", "MOMENT,")):
            fields = [f.strip() for f in line.split(",")]
            cards[fields[1]].append((fields[0], *fields[2:]))
    return {sid: (t, sorted(cards[sid])) for sid, t in titles.items()}


@pytest.mark.parametrize("example", EXAMPLES)
def test_no_two_titles_alike_unless_their_load_sets_are(example):
    for ex, channel, text in _decks():
        if ex != example or channel not in ("sbeam/lra_model", "sbeam/balanced_deck"):
            continue
        by_title = collections.defaultdict(list)
        for sid, (title, cards) in _subcases(text).items():
            assert len(title) <= CASE_CONTROL_WIDTH, (channel, title)
            by_title[title].append((sid, cards))
        for title, group in by_title.items():
            assert all(cards == group[0][1] for _, cards in group), (channel, title)


def test_a_title_keeps_its_hand_and_its_numbers_whole():
    title = case_title("LG-19R", "side load " * 6,
                       "(Nz=1.33, aft max landing at 36,817 lb)")
    assert len(title) <= CASE_CONTROL_WIDTH
    assert title.startswith("  TITLE = LG-19R ")
    assert title.endswith("(Nz=1.33, aft max landing at 36,817 lb)")
    assert deck_ascii("a \u2014 b \u00b10.5 \u00b65a") == "a -- b +/-0.5 para 5a"


@pytest.fixture(scope="module")
def atr_cases():
    return build_balanced_cases(io.load_project(
        os.path.join(_ROOT, "examples", "atr42_300.project.json")))


def _case(cases, cid):
    return next(c for c in cases if c.case_ref and c.case_ref.case_id == cid)


def test_the_case_map_states_both_load_factors(atr_cases):
    """ATR W-01: stated 2.60862, carried 2.5505; HT-03 1.00284 before the pitch
    acceleration, 0.618 net (the inertia set's own Fz over W)."""
    w01, ht03 = _case(atr_cases, "W-01"), _case(atr_cases, "HT-03")
    for case in (w01, ht03):
        carried = -sum(ld.fz for ld in case.loads
                       if "inertia" in ld.source or ld.source.startswith("closure"))
        assert inertia_nz(case) == pytest.approx(carried / case.weight_lb, rel=1e-9)
    assert inertia_nz(w01) == pytest.approx(2.5505, abs=5e-4)
    assert nz_statement(w01).startswith("Nz 2.60862 stated, 2.55")
    assert inertia_nz(ht03) == pytest.approx(0.618, abs=5e-4)
    assert "before the pitch acceleration" in nz_statement(ht03)
    deck = artifacts("atr42_300.project.json")["sbeam/lra_model"]
    assert "Nz 2.60862 stated, 2.55048" in deck


def test_identical_gyroscopic_load_sets_are_named(atr_cases):
    groups = {tuple(c.case_ref.case_id for c in g) for g in identical_load_sets(atr_cases)}
    assert ("EM-06", "EM-15") in groups and len(groups) == 8
    deck = artifacts("atr42_300.project.json")["sbeam/lra_model"]
    assert "IDENTICAL LOAD SETS" in deck
    assert "EM-06 (SUBCASE 5506), EM-15 (SUBCASE 5515)" in deck
    assert "SAME AIRPLANE STATE" in deck


def test_the_deck_points_at_where_the_residual_is_stated():
    deck = artifacts("atr42_300.project.json")["sbeam/lra_model"]
    assert "balanced-cases table" not in deck
    assert "ceiling 2.5" not in deck


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__), "-q"]))
