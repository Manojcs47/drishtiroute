"""T-80 evaluation on the replay fixtures (TC-068, TC-069). Dev-only; informational, not pass/fail.

For every fixture and every delay budget B = 1..6:
- TC-069: the selected departure vs the d0 baseline, and vs a "nominal-only minimum" rule
  (earliest candidate with the lowest 1.0x burden), reporting worst case, nominal and wait;
- TC-068: every candidate re-evaluated at an off-grid 1.1x travel-time multiplier, reporting
  whether the selected departure still has a lower burden than the baseline at 1.1x.

The 1.1x burden uses the same core functions as the analysis (`interpolate`, `penalty`);
nothing in `src/core` changes and no threshold is tuned.

    .venv/bin/python tools/evaluate_fixtures.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.exposure import analyse, penalty  # noqa: E402
from core.timeseries import interpolate  # noqa: E402
from replay import SCENARIO_ALLOWLIST, load_scenario  # noqa: E402

OFF_GRID_MULTIPLIER = 1.1


def burden_at(scenario, departure_s: float, multiplier: float) -> float | None:
    total = 0.0
    for b, w in zip(scenario.bins, scenario.series, strict=True):
        v = interpolate(w, departure_s + multiplier * b.midpoint_offset_s)
        if v is None:
            return None
        total += (b.distance_m / 1000) * penalty(v)
    return total


def fmt(x: float | None) -> str:
    return "—" if x is None else f"{x:.1f}"


def main() -> None:
    for sid in sorted(SCENARIO_ALLOWLIST):
        sc = load_scenario(sid)
        print(f"\n## {sid} ({sc.source}): {sc.route.distance_m / 1000:.1f} km, "
              f"{sc.route.duration_s / 60:.0f} min, {len(sc.bins)} bins")
        print("| B | status | selected | sel worst | sel nominal | d0 worst | d0 nominal "
              "| nominal-only pick | its worst | its nominal | sel @1.1x | d0 @1.1x "
              "| sel < d0 @1.1x |")
        print("|" + " --- |" * 13)
        for budget in range(1, 7):
            a = analyse(sc.route, sc.bins, sc.series, float(sc.baseline_s), budget)
            cands = {c.id: c for c in a.candidates}
            d0 = cands["d+0"]
            sel = cands.get(a.selection.selected_id) if a.selection.selected_id else None
            rankable = [c for c in a.candidates if c.rankable]
            nom_pick = min(rankable, key=lambda c: (c.nominal, c.delay_hours)) if rankable else None
            sel_11 = burden_at(sc, sel.departure_s, OFF_GRID_MULTIPLIER) if sel else None
            d0_11 = burden_at(sc, d0.departure_s, OFF_GRID_MULTIPLIER)
            beats = "—" if sel is None or sel_11 is None or d0_11 is None else (
                "yes" if sel_11 < d0_11 else ("equal" if sel_11 == d0_11 else "no"))
            print(
                f"| {budget} | {a.selection.status} | {sel.id if sel else '—'} "
                f"| {fmt(sel.worst if sel else None)} | {fmt(sel.nominal if sel else None)} "
                f"| {fmt(d0.worst)} | {fmt(d0.nominal)} "
                f"| {nom_pick.id if nom_pick else '—'} "
                f"| {fmt(nom_pick.worst if nom_pick else None)} "
                f"| {fmt(nom_pick.nominal if nom_pick else None)} "
                f"| {fmt(sel_11)} | {fmt(d0_11)} | {beats} |"
            )


if __name__ == "__main__":
    main()
