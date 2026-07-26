#!/usr/bin/env python3
"""
solunar.py — offline solunar / feeding-times calculator (zero dependencies).

Reproduces the "major/minor feeding times" feature of fishing apps (incl. the
Go Outdoors NC app) for any latitude/longitude and date, fully offline. Feeding
times come from solunar theory and are derived purely from Sun & Moon geometry:

  * MAJOR periods (~2 h): Moon overhead (upper transit) and underfoot (lower transit)
  * MINOR periods (~1 h): Moonrise and Moonset

Also returns sunrise/sunset, moonrise/moonset, moon illumination & phase name,
and a heuristic day rating (best near new & full moon).

Astronomy: Sun via Meeus low-precision; Moon via Schlyter's perturbed lunar
model. Rise/set/transit found by 1-minute sampling of topocentric-ish altitude
and hour angle. Validated against USNO to ~1 minute (see solunar_selftest).

CLI:
    python3 solunar.py --lat 35.7796 --lon -78.6382 --date 2026-07-20 --tz -4
    python3 solunar.py --selftest
"""

import argparse
import datetime as dt
import json
import math
import os

RAD = math.pi / 180.0
DEG = 180.0 / math.pi


# ---------------------------------------------------------------- time helpers
def _julian(d):
    """Julian Date from a timezone-aware UTC datetime."""
    d = d.astimezone(dt.timezone.utc)
    y, m = d.year, d.month
    day = (d.day + (d.hour + (d.minute + (d.second + d.microsecond / 1e6) / 60.0)
                    / 60.0) / 24.0)
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return (math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1))
            + day + b - 1524.5)


def _norm360(x):
    return x % 360.0


def us_eastern_offset(date):
    """UTC offset for NC on `date`: EDT (-4) 2nd Sun Mar .. 1st Sun Nov, else EST (-5)."""
    def nth_sunday(year, month, nth):
        d = dt.date(year, month, 1)
        first = d + dt.timedelta((6 - d.weekday()) % 7)   # first Sunday
        return first + dt.timedelta(7 * (nth - 1))
    y = date.year
    start = nth_sunday(y, 3, 2)     # DST begins 2nd Sunday of March
    end = nth_sunday(y, 11, 1)      # DST ends 1st Sunday of November
    return -4.0 if start <= date < end else -5.0


def _gmst_deg(jd):
    t = jd - 2451545.0
    return _norm360(280.46061837 + 360.98564736629 * t)


# ---------------------------------------------------------------- Sun position
def sun_radec(jd):
    """Geocentric apparent RA/Dec of the Sun (degrees), Meeus low precision."""
    n = jd - 2451545.0
    L = _norm360(280.460 + 0.9856474 * n)
    g = _norm360(357.528 + 0.9856003 * n) * RAD
    lam = (L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * RAD
    eps = (23.439 - 0.0000004 * n) * RAD
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam)) * DEG
    dec = math.asin(math.sin(eps) * math.sin(lam)) * DEG
    return _norm360(ra), dec, _norm360(lam * DEG)


# --------------------------------------------------------------- Moon position
def moon_radec(jd):
    """Geocentric RA/Dec (deg) + ecliptic longitude (deg) of the Moon.

    Schlyter's perturbed lunar theory — accuracy ~1-2 arcmin, giving rise/set
    times good to about a minute.
    """
    d = jd - 2451543.5  # Schlyter's day number (epoch 1999-12-31 0h TT)

    # Sun elements (needed for lunar perturbations)
    ws = 282.9404 + 4.70935e-5 * d
    Ms = _norm360(356.0470 + 0.9856002585 * d)

    # Moon orbital elements
    N = 125.1228 - 0.0529538083 * d
    i = 5.1454
    w = 318.0634 + 0.1643573223 * d
    a = 60.2666
    e = 0.054900
    M = _norm360(115.3654 + 13.0649929509 * d)

    # eccentric anomaly (iterate)
    E = M + DEG * e * math.sin(M * RAD) * (1 + e * math.cos(M * RAD))
    for _ in range(6):
        E = E - (E - DEG * e * math.sin(E * RAD) - M) / (1 - e * math.cos(E * RAD))

    xv = a * (math.cos(E * RAD) - e)
    yv = a * (math.sqrt(1 - e * e) * math.sin(E * RAD))
    v = _norm360(math.atan2(yv, xv) * DEG)
    r = math.sqrt(xv * xv + yv * yv)

    # position in ecliptic coordinates
    xh = r * (math.cos(N * RAD) * math.cos((v + w) * RAD)
              - math.sin(N * RAD) * math.sin((v + w) * RAD) * math.cos(i * RAD))
    yh = r * (math.sin(N * RAD) * math.cos((v + w) * RAD)
              + math.cos(N * RAD) * math.sin((v + w) * RAD) * math.cos(i * RAD))
    zh = r * (math.sin((v + w) * RAD) * math.sin(i * RAD))

    lonecl = _norm360(math.atan2(yh, xh) * DEG)
    latecl = math.atan2(zh, math.sqrt(xh * xh + yh * yh)) * DEG

    # perturbations
    Lm = _norm360(N + w + M)          # Moon's mean longitude
    Ls = _norm360(ws + Ms)            # Sun's mean longitude
    D = _norm360(Lm - Ls)             # mean elongation
    F = _norm360(Lm - N)              # argument of latitude

    def s(x):
        return math.sin(x * RAD)

    lonecl += (-1.274 * s(M - 2 * D) + 0.658 * s(2 * D) - 0.186 * s(Ms)
               - 0.059 * s(2 * M - 2 * D) - 0.057 * s(M - 2 * D + Ms)
               + 0.053 * s(M + 2 * D) + 0.046 * s(2 * D - Ms)
               + 0.041 * s(M - Ms) - 0.035 * s(D) - 0.031 * s(M + Ms)
               - 0.015 * s(2 * F - 2 * D) + 0.011 * s(M - 4 * D))
    latecl += (-0.173 * s(F - 2 * D) - 0.055 * s(M - F - 2 * D)
               - 0.046 * s(M + F - 2 * D) + 0.033 * s(F + 2 * D)
               + 0.017 * s(2 * M + F))
    lonecl = _norm360(lonecl)

    # ecliptic -> equatorial
    ecl = (23.4393 - 3.563e-7 * d) * RAD
    xe = math.cos(lonecl * RAD) * math.cos(latecl * RAD)
    ye = (math.sin(lonecl * RAD) * math.cos(latecl * RAD) * math.cos(ecl)
          - math.sin(latecl * RAD) * math.sin(ecl))
    ze = (math.sin(lonecl * RAD) * math.cos(latecl * RAD) * math.sin(ecl)
          + math.sin(latecl * RAD) * math.cos(ecl))
    ra = _norm360(math.atan2(ye, xe) * DEG)
    dec = math.atan2(ze, math.sqrt(xe * xe + ye * ye)) * DEG
    return ra, dec, lonecl


# ----------------------------------------------------------- altitude / events
def _altitude(jd, ra, dec, lat, lon_east):
    lst = _norm360(_gmst_deg(jd) + lon_east)
    H = ((lst - ra + 180.0) % 360.0) - 180.0        # hour angle, -180..180
    alt = math.asin(math.sin(lat * RAD) * math.sin(dec * RAD)
                    + math.cos(lat * RAD) * math.cos(dec * RAD)
                    * math.cos(H * RAD)) * DEG
    return alt, H


def _events(body, lat, lon, local_date, tzoff, h0):
    """Sample the local day at 1-min resolution; return rise/set + transits (UTC)."""
    tz = dt.timezone(dt.timedelta(hours=tzoff))
    start = dt.datetime(local_date.year, local_date.month, local_date.day, 0, 0,
                        tzinfo=tz)
    radec = sun_radec if body == "sun" else moon_radec

    rises, sets, upper, lower = [], [], [], []
    prev_alt = prev_H = prev_jd = None
    # sample 0..24h plus a small tail so an event near midnight is caught
    for minute in range(0, 24 * 60 + 1):
        cur = start + dt.timedelta(minutes=minute)
        jd = _julian(cur)
        ra, dec, _ = radec(jd)
        alt, H = _altitude(jd, ra, dec, lat, lon)     # H in -180..180
        if prev_alt is not None:
            # rise / set via altitude crossing h0
            if (prev_alt - h0) < 0 <= (alt - h0):
                rises.append(_interp(prev_jd, jd, prev_alt - h0, alt - h0))
            elif (prev_alt - h0) > 0 >= (alt - h0):
                sets.append(_interp(prev_jd, jd, prev_alt - h0, alt - h0))
            # upper transit: hour angle crosses 0 ascending
            if prev_H < 0 <= H and (H - prev_H) < 180:
                upper.append(_interp(prev_jd, jd, prev_H, H))
            # lower transit: hour angle wraps through +/-180
            elif prev_H > 90 and H < -90:            # jumped +180 -> -180
                lower.append(_interp(prev_jd, jd, prev_H - 180.0, H + 180.0))
        prev_alt, prev_H, prev_jd = alt, H, jd
    return {"rise": rises, "set": sets, "upper": upper, "lower": lower}


def _interp(jd0, jd1, v0, v1):
    if v1 == v0:
        return jd0
    return jd0 + (jd1 - jd0) * (-v0) / (v1 - v0)


def _jd_to_local(jd, tzoff):
    unix = (jd - 2440587.5) * 86400.0
    return dt.datetime.fromtimestamp(unix, dt.timezone.utc).astimezone(
        dt.timezone(dt.timedelta(hours=tzoff)))


def _fmt(jd, tzoff):
    return _jd_to_local(jd, tzoff).strftime("%H:%M") if jd else None


# ----------------------------------------------------------------- moon phase
PHASE_NAMES = ["New Moon", "Waxing Crescent", "First Quarter", "Waxing Gibbous",
               "Full Moon", "Waning Gibbous", "Last Quarter", "Waning Crescent"]


def moon_phase(jd):
    _, _, sunlon = sun_radec(jd)
    _, _, moonlon = moon_radec(jd)
    elong = _norm360(moonlon - sunlon)          # 0=new, 180=full
    illum = (1 - math.cos(elong * RAD)) / 2.0
    idx = int((elong + 22.5) // 45) % 8
    return {"illumination_pct": round(illum * 100), "phase_name": PHASE_NAMES[idx],
            "phase_angle_deg": round(elong, 1)}


def _day_rating(elong_deg):
    """Heuristic solunar day quality: best near new (0) & full (180) moon."""
    d = min(abs(elong_deg - 0), abs(elong_deg - 180), abs(elong_deg - 360))
    if d <= 12:
        return "Excellent"
    if d <= 35:
        return "Good"
    if d <= 60:
        return "Average"
    return "Poor"


# --------------------------------------------------------------- main compute
def feeding_times(lat, lon, date, tzoff, name=None):
    """Return the full solunar report for one location & date."""
    sun = _events("sun", lat, lon, date, tzoff, h0=-0.833)
    moon = _events("moon", lat, lon, date, tzoff, h0=0.125)
    noon = dt.datetime(date.year, date.month, date.day, 12, tzinfo=dt.timezone.utc)
    phase = moon_phase(_julian(noon))

    def window(center_jd, half_hours):
        if not center_jd:
            return None
        return {"start": _fmt(center_jd - half_hours / 24.0, tzoff),
                "peak": _fmt(center_jd, tzoff),
                "end": _fmt(center_jd + half_hours / 24.0, tzoff)}

    majors = [window(j, 1.0) for j in (moon["upper"] + moon["lower"])]
    minors = [window(j, 0.5) for j in (moon["rise"] + moon["set"])]
    majors = sorted([m for m in majors if m], key=lambda w: w["peak"])
    minors = sorted([m for m in minors if m], key=lambda w: w["peak"])

    return {
        "name": name,
        "latitude": lat, "longitude": lon,
        "date": date.isoformat(), "tz_offset": tzoff,
        "day_rating": _day_rating(phase["phase_angle_deg"]),
        "moon": phase,
        "sun": {"rise": _fmt(sun["rise"][0] if sun["rise"] else None, tzoff),
                "transit": _fmt(sun["upper"][0] if sun["upper"] else None, tzoff),
                "set": _fmt(sun["set"][0] if sun["set"] else None, tzoff)},
        "moonrise": _fmt(moon["rise"][0] if moon["rise"] else None, tzoff),
        "moonset": _fmt(moon["set"][0] if moon["set"] else None, tzoff),
        "moon_overhead": _fmt(moon["upper"][0] if moon["upper"] else None, tzoff),
        "moon_underfoot": _fmt(moon["lower"][0] if moon["lower"] else None, tzoff),
        "major_periods": majors,
        "minor_periods": minors,
    }


# ------------------------------------------------------------------- self-test
def solunar_selftest():
    """Validate against USNO for Raleigh NC, 2026-07-20 (tz -4)."""
    r = feeding_times(35.7796, -78.6382, dt.date(2026, 7, 20), -4, "Raleigh")
    exp = {"sun.rise": "06:13", "sun.transit": "13:21", "sun.set": "20:28",
           "moonrise": "12:59", "moon_overhead": "18:36"}
    got = {"sun.rise": r["sun"]["rise"], "sun.transit": r["sun"]["transit"],
           "sun.set": r["sun"]["set"], "moonrise": r["moonrise"],
           "moon_overhead": r["moon_overhead"]}
    print("USNO validation — Raleigh NC, 2026-07-20:")
    ok = True
    for k in exp:
        dmin = _minutes_diff(got[k], exp[k])
        flag = "OK " if dmin is not None and dmin <= 2 else "XX "
        ok = ok and flag == "OK "
        print(f"  {flag} {k:16s} got {got[k]}  expected {exp[k]}  (Δ{dmin} min)")
    print(f"  moon illumination: {r['moon']['illumination_pct']}% (USNO 42%)")
    print("RESULT:", "PASS" if ok else "FAIL")
    return ok


def _minutes_diff(a, b):
    if not a or not b:
        return None
    fa = int(a[:2]) * 60 + int(a[3:])
    fb = int(b[:2]) * 60 + int(b[3:])
    return abs(fa - fb)


# ------------------------------------------------------------------------ CLI
def main():
    import argparse
    ap = argparse.ArgumentParser(description="Offline solunar / feeding-times.")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--tz", type=float, default=None,
                    help="UTC offset hours; default auto US-Eastern (-5 EST / -4 EDT)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(0 if solunar_selftest() else 1)
    if a.lat is None or a.lon is None:
        ap.error("provide --lat and --lon (or --selftest)")
    date = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    tz = a.tz if a.tz is not None else us_eastern_offset(date)
    print(json.dumps(feeding_times(a.lat, a.lon, date, tz), indent=2))


if __name__ == "__main__":
    main()
