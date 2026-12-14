# Recorded Blender experiments

Each [case directory](../examples/cases/) includes a task, skill cards, scripts and teacher evidence. The videos show selected results from the original runs or later reproductions. These are qualitative examples. See the [paper](https://hb-pencil-zero.github.io/argus-page/Argus.pdf) for benchmark results.

| Case | What changed | Selected run | Comparison |
| --- | --- | --- | --- |
| [kitchen_sink](../examples/cases/kitchen_sink/) | faint water, stopper carried onto the counter → clear water fills and drains through a real-sized pop-up stopper | **r2**; `reproduce.sh --render r2` rebuilds it | [video](../examples/cases/kitchen_sink/rounds_side_by_side.mp4) |
| [snowfall_at_dusk](../examples/cases/snowfall_at_dusk/) | short brief, 3 students: no skills -> 23 cards from other tasks -> + 3 task cards | **GPT r1**; `reproduce.sh --render dusk_gpt_r1` | [video](../examples/cases/snowfall_at_dusk/students_grid.mp4) |
| [lakeside_sunset](../examples/cases/lakeside_sunset/) | same design; DeepSeek gets a 4th card for its mirror-flat lake | **GPT r1**; `reproduce.sh --render sunset_gpt_r1` | [video](../examples/cases/lakeside_sunset/students_grid.mp4) |
| [domino_chain](../examples/cases/domino_chain/) | flat teal spiral, cup sits small and the marble rolls past → camera tracks the marble down a rail into a white cup | **fresh run** `r0_m1` (≥ original) | [video](../examples/cases/domino_chain/media/domino_chain_r0_vs_best.mp4) |
| [helicopter_takeoff](../examples/cases/helicopter_takeoff/) | flat light, weak downwash, toy aircraft → golden-hour meadow, grass DOF, entrained dust cloud on lift-off | **fresh run** `r0_m1` | [video](../examples/cases/helicopter_takeoff/media/helicopter_takeoff_r0_vs_best.mp4) |
| [vase_shatter](../examples/cases/vase_shatter/) | granular pancake crumple in a sparse box corridor → contact-driven break with a standing bowl remnant and scattered flakes, polished terrazzo, gallery depth | **original** `r1_m2` | [video](../examples/cases/vase_shatter/media/original_run_r0_vs_best.mp4) |
| [red_wine_pour](../examples/cases/red_wine_pour/) | small glass far away, orange room → hero-scale glass, backlit ruby stream, cellar depth | **original** `r0_g0` | [video](../examples/cases/red_wine_pour/media/original_run_r0_vs_best.mp4) |
| [campfire_push](../examples/cases/campfire_push/) | one soft flame cone on a neat log pile, blocky stone ring, flat floor → separate flame tongues, smoke column, embers, mossy scanned hearth, layered blue forest | **original** `r1_m1` | [video](../examples/cases/campfire_push/media/original_run_r0_vs_best.mp4) |

[Run any case with its skill library or start from zero](testing.md#case-library). The guide also covers rebuilding archived scenes without a new teacher run.
