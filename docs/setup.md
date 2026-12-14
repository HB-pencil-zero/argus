# Run an experiment

Use this setup for [live experiments with skill cards](testing.md#compare-starting-libraries).

## Live setup

Follow the [README quick start](../README.md#set-up-a-live-run) from the repository root. In a fresh checkout, use `bash scripts/setup_workspace.sh --interactive` to configure the default `gpt` backend. The script installs the Codex CLI and downloads the sink assets used by the vase task. The API account you provide pays for model usage. A two-round experiment on one RTX PRO 6000 took about 2.5 to 4 hours and cost roughly US$20 to US$40 in our runs. Costs vary by model and task.

## Provider settings

| Setup prompt | What to enter | Where it is used |
| --- | --- | --- |
| API base URL | The provider's API root, such as `https://api.openai.com/v1`. Omit operation paths such as `/responses`. | Teacher, student and knowledge search |
| Model ID | The exact model ID available to your account. The CLI flag `--backend gpt` selects the adapter. | Teacher and Codex student |
| API key | Your own token without quotes or a `Bearer` prefix. Input stays hidden. | Saved in `workspace/codex_home_sub500/key.env` with owner-only permissions |

The teacher needs streaming Chat Completions with image input and JSON output. The Codex student needs Responses. Knowledge search uses Responses with the `web_search` tool. If a different model handles search, export `ARGUS_SEARCH_MODEL` before setup. Use a trusted endpoint since the selected provider receives your API key, prompts and render evidence.

For unattended setup, supply `OPENAI_API_KEY` through your environment or secret manager. Set `ARGUS_RELAY_BASE` and `ARGUS_MODEL` to your provider's values, then run `bash scripts/setup_workspace.sh`. Use `--assets all` for the outdoor scenes or `--workspace /absolute/path` for a custom directory.

## Reopen or change a workspace

For a new shell, run these commands from the repository root. Substitute the actual workspace path if you used `--workspace`.

```bash
source .venv/bin/activate
set -a
source workspace/argus.env
set +a
python3 -m argus.config
```

To rotate the key or change providers, rerun `bash scripts/setup_workspace.sh --interactive --no-codex --assets none` on an existing installation, then reload the environment. This rewrites `argus.env` and the student's `config.toml`. Set `ARGUS_SEARCH_MODEL` separately or run `unset ARGUS_SEARCH_MODEL` before setup to follow the new model.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing credential or HTTP 401 | Verify that you loaded the intended workspace. Rerun interactive setup with a valid key. Keep the key file private. |
| HTTP 404 or model unavailable | Check the base URL and model ID against your provider. Avoid duplicated `/v1` and operation paths. |
| Model check passes but search fails | The endpoint check covers Chat Completions only. Verify Responses and `web_search` support with the [search test](testing.md#knowledge-search), which makes paid calls. |
| Blender executable missing | Set `ARGUS_BLENDER` in `workspace/argus.env` to the executable's absolute path. Reload the environment and run `python3 tests/blender_smoke.py`. |
| Codex CLI missing | Check `node --version` and `npm --version`, then repeat setup without `--no-codex`. |

## Configure

All machine-specific settings are environment variables (see `argus/config.py`). Run `python -m argus.config` to
print the effective values. For manual configuration instead of the generated workspace file, copy `configs/argus.env.example` to `configs/local.env` (git-ignored), edit it, and load
it with `set -a; . configs/local.env; set +a`.

| Variable | Default | Meaning |
|---|---|---|
| `ARGUS_WORKSPACE` | `<repo>/workspace` | `rounds/<round>/` (student folders), `argus_auto_runs/<exp>/` (logs, `library/skills.json`), `codex_home*/key.env`, `tools/codex`, `assets_scenes/` |
| `ARGUS_ARTIFACTS` | `$ARGUS_WORKSPACE/argus_artifacts` | teacher cache (telemetry, VLM verdicts, blind reviews), keyed by content hash |
| `ARGUS_KEY_DIR` | `$ARGUS_WORKSPACE/keys` | one-line key files `.ds_official_key`, `.sub2api_key` (python students) |
| `ARGUS_ASSETS` | `$ARGUS_WORKSPACE/assets_scenes` | substituted for `${ARGUS_ASSETS}` in `tasks/*.md`; filled by `scripts/fetch_assets.py` (Poly Haven, CC0) |
| `ARGUS_PYTHON` | the running interpreter | Python used for students and named in student prompts |
| `ARGUS_BLENDER` (or `BLENDER`) | `blender` | Blender 4.5 binary (camera probe, scene probes, tasks) |
| `ARGUS_BLENDER_USERPREF` | `~/.config/blender/4.5/config/userpref.blend` | headless OPTIX prefs copied into each round |
| `ARGUS_CODEX_BIN` | `$ARGUS_WORKSPACE/tools/codex/node_modules/.bin/codex` | Codex CLI for codex students |
| `ARGUS_RELAY_BASE` | *(unset)* | OpenAI-compatible base URL (`…/v1`) for `astra_sub2`, `astra_sub500`, `qwen4`, `glm` and for web search (`/responses` with `web_search`) |
| `ARGUS_ALT_RELAY_BASE` | *(unset)* | base URL for the `astra` backend |
| `ARGUS_DEEPSEEK_BASE` | `https://api.deepseek.com` | `deepseek` backend |
| `ARGUS_MODEL` | `gpt-6.1-sol` | model of the default backend (`gpt` / `astra_sub500`) for teacher calls; the students use the `model` in `codex_home_sub500/config.toml` (setup writes both) |
| `ARGUS_SEARCH_MODEL` | `gpt-6.2-astra` | model used for relay web search / page reading (setup sets it to `ARGUS_MODEL`) |
| `ARGUS_SEARCH_KEY_ENV` | `$ARGUS_WORKSPACE/codex_home_sub500/key.env` | key file for search (`export SUB2API_OPENAI_API_KEY=...`) |
| `ARGUS_RELAY_SESSION_ID` | `codex-cli-default` | `session_id` header sent to `ARGUS_RELAY_BASE` |
| `ARGUS_LABELLED_ROUNDS` | `$ARGUS_WORKSPACE/rounds` | folder holding the labelled rounds named in `argus/library/data/labels.json`; shot-specific rubric rules are only validated (and used) when they are present, otherwise the 3 frozen shared rules run |
| `ARGUS_CHECK_BACKEND` | Selected backend | Override the model for rubric requests only. |

**Credentials** are never stored in the repo. Backends `astra*` read `export <VAR>=...` from
`$ARGUS_WORKSPACE/<codex_home>/key.env`; this is the same file the Codex CLI student sources. Backends
`deepseek`/`qwen4`/`glm` read a one-line file in `$ARGUS_KEY_DIR`. Per-backend overrides are `ARGUS_KEY_ASTRA_SUB500`,
`ARGUS_KEY_SOL_SUB2`, `ARGUS_KEY_ASTRA_SUB2`, `ARGUS_KEY_ASTRA`, `ARGUS_KEY_DEEPSEEK`, `ARGUS_KEY_QWEN4` and `ARGUS_KEY_GLM`. If the selected
backend has no endpoint or credential, explicit `--live` runs exit with an error. The CLI defaults to a preview in that situation when neither mode flag is set.

Backends (`--backend`): `gpt` = `astra_sub500` (default, `$ARGUS_MODEL`, default `gpt-6.1-sol`), `sol_sub2` (`gpt-6.1-sol`), `astra_sub2` / `astra` (`gpt-6-astra`), all with
Codex CLI students; `deepseek`, `qwen4`, `glm` with the built-in python tool-calling students in `argus/students/python/`.

Use `--seed-round ROUND` to clone a previous delivery. The [four-GPU launcher](../scripts/zenith/run_zenith_4gpu.sh) accepts one run per GPU with a shared workspace.
