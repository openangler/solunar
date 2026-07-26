# openangler-solunar — guide for AI assistants

Offline **solunar feeding-times** + sun/moon calculator. Part of
[OpenAngler](https://github.com/openangler) — open tooling and data for anglers.

## What this is
Pure-Python, **zero dependencies (stdlib only)**. Computes major/minor feeding windows,
sunrise/sunset, moonrise/moonset, lunar transits, and moon phase for any latitude/
longitude and date, fully offline. Accuracy is **validated against the US Naval
Observatory** (run `--selftest`) — rise/set/transit match USNO to ~1 minute.

## Layout
- `src/openangler_solunar/__init__.py` — the whole library: astronomy + `feeding_times`,
  `us_eastern_offset`, `solunar_selftest`, and a CLI `main()`.
- `tests/` — pytest (includes the USNO selftest).
- src layout: `pip install -e ".[dev]"`, then `pytest -q`.

## Rules
- **MIT licensed. No runtime dependencies** — keep it stdlib-only; do not add deps.
- **Do not break USNO validation.** If you touch the astronomy, run `--selftest`.
- Keep it **general-purpose** (any lat/lon/tz) — not tied to any region or dataset.
- CLI: `openangler-solunar --lat .. --lon .. --date .. --tz ..` (`--tz` auto US-Eastern).

## OpenAngler principles
Build on open standards; use public/open-data sources; verify against authoritative
sources; cite provenance. This file describes only this OpenAngler library — keep it
self-contained and free of any private/proprietary project references.
