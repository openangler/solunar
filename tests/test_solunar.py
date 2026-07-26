import datetime as dt

import openangler_solunar as solunar


def test_selftest_matches_usno():
    assert solunar.solunar_selftest() is True


def test_feeding_times_shape():
    r = solunar.feeding_times(35.7796, -78.6382, dt.date(2026, 7, 20), -4)
    assert r["major_periods"] and r["minor_periods"]
    assert r["sun"]["rise"] and r["moon"]["phase_name"]


def test_us_eastern_dst_boundary():
    assert solunar.us_eastern_offset(dt.date(2026, 1, 15)) == -5.0
    assert solunar.us_eastern_offset(dt.date(2026, 7, 15)) == -4.0
