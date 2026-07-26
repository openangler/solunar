# openangler-solunar

Offline **solunar feeding-times** calculator — the major/minor bite windows anglers
use — plus sunrise/sunset, moonrise/moonset, lunar transits, and moon phase, for any
latitude/longitude and date. Pure Python, **zero dependencies**, works fully offline.

Part of [OpenAngler](https://github.com/openangler) — open tooling and data for anglers.

- **Major periods** (~2 h): moon overhead (upper transit) & underfoot (lower transit)
- **Minor periods** (~1 h): moonrise & moonset
- **Accuracy:** validated against the [US Naval Observatory](https://aa.usno.navy.mil/)
  — sun/moon rise-set and lunar transits match to ~1 minute (run `--selftest`).

## Install

```bash
pip install openangler-solunar        # once published to PyPI
# or from source:
pip install git+https://github.com/openangler/solunar
```

## Library

```python
import datetime as dt
import openangler_solunar as solunar

report = solunar.feeding_times(35.7796, -78.6382, dt.date(2026, 7, 20), tz=-4)
for w in report["major_periods"]:
    print("MAJOR", w["start"], "-", w["end"])
print(report["moon"]["phase_name"], report["day_rating"])
```

## CLI

```bash
openangler-solunar --lat 35.7796 --lon -78.6382 --date 2026-07-20 --tz -4
openangler-solunar --selftest          # validate against USNO
```

`--tz` defaults to auto US-Eastern (EST/EDT) if omitted; pass the UTC offset for
other zones.

## Notes

Solunar theory is a geometric predictor of *when* fish are likely most active — it
does not model weather, water temperature, or barometric pressure. It's one signal
among several. Contributions welcome (see the org's CONTRIBUTING).

MIT licensed.
