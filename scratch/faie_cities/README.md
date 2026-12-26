# Faie Cities: spike and handoff

Working material for the [Faie Cities brief](../../docs/src/world-designs/faie-cities.md). It is evidence
that the design fits the engine, not a world to build on.

- **[HANDOFF.md](HANDOFF.md):** start here to implement it.
- **`worlds/faie_spike`, `test_spike.py`, `test_bot.py`:** taking a creature out of a count, marking her,
  folding her back and drawing her again; and a bot playing the same week as a reader.
- **`figure_probe.py`:** winged and toad figures drawn with the repository's own SVG forge.

On 2026-12-26, against `main` at `2c17a725`, 17 tests passed: 7 promotion tests in both EAGER and LAZY,
and 3 bot tests through the Service. They are not part of the maintained suite. From the repository root:

    PYTHONPATH=engine/src python -m pytest -q scratch/faie_cities

The figure probe needs the old Afreet art, which is not in this repository:

    PYTHONPATH=engine/src python scratch/faie_cities/figure_probe.py <paperdolls/resources> <output dir>

Delete this directory once a maintained world covers the same ground.
