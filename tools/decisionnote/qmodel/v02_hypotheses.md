# v0.2 candidate fixes (written before seeing any v0.1 backtest numbers, 2026-11-16)

Discipline: v0.2 may only be chosen from the candidates below, judged on the development period (formations 2014–2019),
then tested once on the validation period (formations 2020–2025). Any fix not on this list is marked "post hoc" and its out-of-sample result is not counted.

| # | Candidate | Source |
|---|---|---|
| H1 | Cyclical Q5 adds a "trough signal": TTM margin down ≥5pp in a year and latest-quarter margin below the 10-year average → +1 (stacks with the z score) | Smoke test MU 2023-01: TTM still above average, so the rule layer is a quarter or two late |
| H2 | Data-driven weights: within each type, weight = v0.1 weight × max(0, 1 + 10 × dev-period factor IC), renormalized, shrunk 50% toward v0.1 | 03 §4.3 partial pooling idea |
| H3 | Factors whose dev-period IC is negative within a type (opposite sign to the prior) get weight 0 in that type, rather than being flipped | Avoid flipping signs off small samples |
| H4 | P2 is routed back to the second-likeliest type when the balance sheet is not actually in trouble (Q2 ≥ 0) (fixing classifier mislabels such as KO 2017–2021) | Archetype smoke test |
| H5 | Q12 momentum weight +5 for every type (taken from the largest-weight factor) | Momentum is the most robust factor in the literature |
| H6 | Verdict threshold changed from ±0.5 to ±0.75 (fewer calls, higher hit rate) | Trades coverage against precision |
