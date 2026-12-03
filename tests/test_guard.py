"""Unit tests for the reliability guard (pipeline/guard.py)."""
from pipeline import guard

FACTS = {"revenue_fy26": 8984, "revenue_fy25": 11317, "pat_fy26": 1398,
         "debtor_days": {"fy25": 46, "fy26": 67}, "non_operating_share": 0.42}


def test_all_numbers_verified():
    text = "Revenue fell to Rs 8,984 Cr from Rs 11,317 Cr while debtor days rose from 46 to 67."
    r = guard.check_numbers(text, FACTS)
    assert r.passed and r.numbers_checked == 4


def test_invented_number_is_flagged():
    r = guard.check_numbers("PAT was Rs 1,450 Cr.", FACTS)
    assert not r.passed and r.unverified == ["1,450"]


def test_percentage_matches_fraction_and_tolerance():
    assert guard.check_numbers("Non-operating items were 42% of PBT.", FACTS).passed
    assert guard.check_numbers("PAT of 1,400", FACTS, tol=0.005).passed      # within 0.5%
    assert not guard.check_numbers("PAT of 1,420", FACTS, tol=0.005).passed


def test_years_and_small_counts_ignored():
    assert guard.check_numbers("In FY2026, 3 of 5 pillars fired.", FACTS).passed


def test_direction_check():
    assert guard.check_direction("Debtor days rose sharply", delta=21)
    assert not guard.check_direction("Debtor days rose sharply", delta=-21)
    assert guard.check_direction("Revenue fell by a fifth", delta=-2333)
    assert not guard.check_direction("Revenue increased", delta=-2333)
