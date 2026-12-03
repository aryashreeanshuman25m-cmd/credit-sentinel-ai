"""Configuration integrity: the YAML files must match the Guideline design."""
import pytest

from pipeline import config


def test_pillar_weights_sum_to_one():
    w = config.weights()["pillar_weights"]
    assert sum(w.values()) == pytest.approx(1.0)
    assert set(w) == set(config.anchors()["pillars"])


def test_indicator_count_and_codes():
    specs = config.indicator_specs()
    assert len(specs) == 28
    for code, spec in specs.items():
        assert code.startswith(spec["pillar"])
        assert spec["good"] != spec["bad"], code


def test_universe_has_primary_and_four_peers():
    u = config.universe()
    roles = [c["role"] for c in u["companies"]]
    assert roles.count("primary") == 1 and roles.count("peer") == 4
    assert u["primary"] in config.company_ids()


def test_bands_cover_0_to_100_in_order():
    uppers = [b["upper"] for b in config.weights()["bands"]]
    assert uppers == sorted(uppers) and uppers[-1] == 100


def test_covenant_drivers_are_valid_indicators():
    specs = config.indicator_specs()
    for cov in config.covenants()["covenants"]:
        assert all(d in specs for d in cov["drivers"]), cov["id"]
