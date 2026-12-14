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

## Set up a live run

**Bring your own API key.** The repository provides no credentials. Live experiments use paid calls billed to the account associated with your key. Installing the skill cards alone makes no model calls.

Use Bash on a Linux machine with an NVIDIA GPU, Blender 4.5, FFmpeg, Python 3.9+, Node.js 18+ and npm. Use an isolated environment for live runs because the Codex student executes generated code without a sandbox.

### 1. Install Python dependencies

Run these commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

### 2. Connect your model provider

If Blender is outside your `PATH`, set its location first, for example `export ARGUS_BLENDER=/opt/blender-4.5/blender`.

Enter the API base URL and model ID from your provider. For OpenAI, use `https://api.openai.com/v1`. For another provider, use its compatible base URL, including the version prefix. Argus appends `/responses` and `/chat/completions` itself.

The model needs Responses for the student, image input through Chat Completions for the teacher, and `web_search` for knowledge search. See [provider settings](docs/setup.md#provider-settings) if search uses a separate model.

Run the setup script in an interactive Bash terminal. It prompts for the base URL, model ID and your API key. The key stays hidden as you type.

```bash
bash scripts/setup_workspace.sh --interactive
```

Setup installs the Codex CLI, downloads the example assets and stores the key in `workspace/codex_home_sub500/key.env`. Keep this file private.

### 3. Load and verify

Run the first four lines again in each new terminal from the repository root.

```bash
source .venv/bin/activate
set -a
source workspace/argus.env
set +a
python3 -m argus.config
python3 tests/blender_smoke.py
```

The Blender check should print `PASS`. The following optional check makes one **paid** request. Expect `ready=True` and `reply='OK'`. See [troubleshooting](docs/setup.md#troubleshooting) if either check fails.

```bash
python3 scripts/smoke_relay.py gpt
```

## Run Argus with skill cards

Start with [Vase shatter](examples/cases/vase_shatter/). The agent receives [four verified cards](examples/cases/vase_shatter/skill_library/skills.json) covering fracture, the stone floor, camera motion and gallery layout. It builds the scene in Blender, renders a ten-second shot and tests repairs proposed by the teacher.

```bash
bash examples/cases/vase_shatter/reproduce.sh --live
```

Watch the initial render at `$ARGUS_WORKSPACE/rounds/case_vase_shatter_r0/out/video.mp4`. The log at `$ARGUS_WORKSPACE/argus_auto_runs/case_vase_shatter/argus.log` identifies the best round.

## Start from an empty skill library

Run the same vase task with no skill cards in the initial brief. After the first render, Argus diagnoses failures, searches for repairs and saves the cards that pass verification.

```bash
bash examples/cases/vase_shatter/reproduce.sh --live-zero
```

Compare `$ARGUS_WORKSPACE/rounds/case_vase_shatter_zero_r0/out/video.mp4` with the first render above. Both runs can learn new cards after round zero. For a fresh repeat, set `ARGUS_EXP` to a new experiment name.

## Reproduce More Experiments

**[Run all 11 Blender tasks](docs/testing.md#blender-experiments)** · **[Compare starting libraries](docs/testing.md#compare-starting-libraries)**

Browse [eight recorded comparisons](docs/cases.md) or view the [paper's benchmark results](https://hb-pencil-zero.github.io/argus-page/#results).

## Explore the implementation

| Guide | Source |
| --- | --- |
| [Set up Blender and run an experiment](docs/setup.md) | [CLI](argus/runner/cli.py) · [Configuration](argus/config.py) · [Model client](argus/client.py) |
| [Follow one round](docs/method.md) | [Runner](argus/runner/main.py) · [Knowledge search](argus/search/agentic_search.py) · [Review](argus/runner/review.py) |
| [Reuse verified skills](docs/skills.md) | [Skill library](argus/runner/cards.py) · [Codex integration](argus/integrations/codex/skills.py) |
| [Inspect eight recorded cases](docs/cases.md) | [Tasks](tasks/) · [Run archives](examples/cases/) |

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
