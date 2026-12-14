<h1 align="center">Argus</h1>
<p align="center"><strong>Self-improving Visual Agents from Unreliable Knowledge</strong></p>

<p align="center">
  Bei Huang<sup>1,2</sup> · Shaofei Wang<sup>2</sup> · Gang Zeng<sup>1</sup> · Yuru Pei<sup>1</sup><br>
  Hongbin Zha<sup>1,3</sup> · Yixin Chen<sup>2,*†</sup> · Siyuan Huang<sup>2,†</sup>
</p>
<p align="center">
  <sup>1</sup>Peking University &nbsp; <sup>2</sup>BIGAI &nbsp; <sup>3</sup>Anqing Normal University<br>
  <sup>*</sup>Project lead &nbsp; <sup>†</sup>Corresponding authors
</p>

<p align="center">
  <a href="https://hb-pencil-zero.github.io/argus-page/Argus.pdf"><img height="23" src="docs/figures/paper.svg" alt="Paper"></a>
  <a href="https://hb-pencil-zero.github.io/argus-page/"><img height="23" src="docs/figures/project.svg" alt="Project page"></a>
  <a href="https://hb-pencil-zero.github.io/argus-page/#gallery"><img height="23" src="docs/figures/gallery.svg" alt="Interactive gallery"></a>
  <a href="https://hb-pencil-zero.github.io/argus-page/assets/Argus.bib"><img height="23" src="docs/figures/bibtex.svg" alt="BibTeX"></a>
</p>

**Argus** improves a visual agent through repeated experiments in Blender. A teacher identifies a failure in a render, searches for possible repairs and tests each repair on a copy of the scene. Verified repairs become reusable skill cards. The model weights stay fixed.

<p align="center">
  <a href="https://hb-pencil-zero.github.io/argus-page/#orbit-station"><img src="https://raw.githubusercontent.com/HB-pencil-zero/argus-page/main/assets/station.webp" width="49%" alt="Orbit a rotating space station above Earth"></a>
  <a href="https://hb-pencil-zero.github.io/argus-page/#orbit-silk"><img src="https://raw.githubusercontent.com/HB-pencil-zero/argus-page/main/assets/silk.webp" width="49%" alt="Orbit a bronze sculpture as red silk lifts away"></a>
</p>
<p align="center">
  <a href="https://hb-pencil-zero.github.io/argus-page/#orbit-station"><strong>Space station</strong></a> &nbsp; · &nbsp;
  <a href="https://hb-pencil-zero.github.io/argus-page/#orbit-silk"><strong>Silk reveal</strong></a> &nbsp; · &nbsp;
  <a href="https://hb-pencil-zero.github.io/argus-page/#explore">All 28 panoramas</a>
</p>

## Try Argus offline

Run these commands from the repository root with Python 3.9 or later. The preview needs no GPU, Blender installation or API key.

```bash
python3 -m pip install -r requirements.txt
python3 -m argus --exp demo_vase --task tasks/vase_shatter.md --backend gpt \
    --library examples/skill_library/argus_v64_vase_shatter/skills.json --dry-run
```

Open `workspace/argus_auto_runs/demo_vase/dry_run/TASK_r0.md` to inspect the student's brief. Add `--seed-mode gate` to keep the brief unchanged and preview a separate test for each repair in the first batch.

## Configure

The [setup guide](docs/setup.md#configure) covers model endpoints, credentials and Blender. Run `python3 -m argus.config` to inspect the active paths.

## Explore the implementation

| Guide | Source |
| --- | --- |
| [Set up Blender and run an experiment](docs/setup.md) | [CLI](argus/runner/cli.py) · [Configuration](argus/config.py) · [Model client](argus/client.py) |
| [Follow one round](docs/method.md) | [Runner](argus/runner/main.py) · [Knowledge search](argus/search/agentic_search.py) · [Review](argus/runner/review.py) |
| [Reuse verified skills](docs/skills.md) | [Skill library](argus/runner/cards.py) · [Codex integration](argus/integrations/codex/skills.py) |
| [Inspect eight recorded cases](docs/cases.md) | [Tasks](tasks/) · [Run archives](examples/cases/) |

## Offline tests

```bash
python3 -m unittest discover -s tests -v
python3 tests/t_audit.py
python3 tests/codex_skills_check.py
```

## Citation

```bibtex
@misc{huang2026argus,
  title  = {{Argus}: Self-improving Visual Agents from Unreliable Knowledge},
  author = {Huang, Bei and
            Wang, Shaofei and
            Zeng, Gang and
            Pei, Yuru and
            Zha, Hongbin and
            Chen, Yixin and
            Huang, Siyuan},
  year   = {2026},
  note   = {Preprint}
}
```

[Download BibTeX](https://hb-pencil-zero.github.io/argus-page/assets/Argus.bib) · [Read the preprint](https://hb-pencil-zero.github.io/argus-page/Argus.pdf)

The project page uses Earth and cloud textures from [Solar System Scope](https://www.solarsystemscope.com/textures/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This research repository has no license file. Contact the authors before reuse.
