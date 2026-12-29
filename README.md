# filament-spool-check

Offline command-line tool and static browser demo for checking whether partial 3D printer filament spools can finish single-color or multicolor FDM print jobs.

Built and maintained by **Filament Print Care** ([filamentprintcare.com](https://filamentprintcare.com/)).

## Why this exists

Weighing a partial spool is only useful once you subtract the empty spool tare and any one-time reserve or manual purge. On multicolor plates, a combined plate total in grams can also hide a shortage on one individual spool.

This utility uses exact decimal arithmetic (Python `decimal.Decimal` in the CLI and scaled integer math in the browser demo) so narrow margins—such as a 2 g difference when spool tare is uncertain—are never obscured by floating-point rounding.

## Features

1. **Whole copies per partial spool (`copies`)** — Subtracts empty spool tare and one-time reserve, divides usable grams by per-print slicer grams, rounds down to whole copies, and flags margins of 5 g or less where an uncertain tare can reverse the decision.
2. **Per-color multicolor check (`multicolor`)** — Evaluates each color row in a CSV independently so one short spool cannot be hidden by extra filament on another spool.
3. **Meters-to-grams conversion (`meters`)** — Converts slicer length estimates (meters) to grams using the manufacturer's published full-roll net weight and full-roll length rather than guessing a universal density.

## Quick start (CLI)

Requires Python 3.10+ (standard library only, zero external packages, zero network calls).

```bash
# Single-color whole copies check
python filament_spool_check.py copies --gross 430 --tare 180 --per-print 50 --reserve 0

# Narrow margin check (246 g roll - 180 g tare = 66 g left for a 64 g print -> warns on 2 g margin)
python filament_spool_check.py copies --gross 246 --tare 180 --per-print 64

# Multicolor per-spool check (returns exit code 2 if any single spool is short)
python filament_spool_check.py multicolor --csv examples/spools.csv

# Convert slicer meters using manufacturer full-roll specs
python filament_spool_check.py meters --full-net-g 1000 --full-length-m 330 --used-m 33
```

Run tests:

```bash
python -m unittest -v test_filament_spool_check.py
```

## Offline browser demo

Open `docs/index.html` directly in any browser or use the [online demo](https://filament-print-care.github.io/filament-spool-check/). The demo makes zero external network requests, loads no external fonts or analytics scripts, and runs entirely client-side.

## Limitations

- Single-color copy estimates assume identical single-material, single-color jobs where supports, brim, and recurring waste are already included in the per-print slicer total.
- Empty spool tare varies by brand, spool material (plastic vs. cardboard), and revision. When choosing between two similar empty spools, use the heavier tare to stay conservative.
- Meter-to-gram results depend on the exact full-roll weight and length published for that filament material and diameter.

## Related guides on Filament Print Care

- [Partial spool filament remaining guide and web calculator](https://filamentprintcare.com/guides/enough-filament-for-print/)
- [Safe filament drying reference](https://filamentprintcare.com/guides/dry-3d-printer-filament/)
- [FDM stringing troubleshooting checklist](https://filamentprintcare.com/guides/3d-printer-stringing/)
- [Nozzle unclogging and replacement boundaries](https://filamentprintcare.com/guides/how-to-unclog-3d-printer-nozzle/)

## License

MIT — see [LICENSE](LICENSE).
