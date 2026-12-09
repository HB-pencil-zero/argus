#!/usr/bin/env bash
# One-time setup of an Argus workspace on a new machine.
#
#   OPENAI_API_KEY=sk-... bash scripts/setup_workspace.sh            # OpenAI API, default model
#   ARGUS_RELAY_BASE=https://my-endpoint/v1 ARGUS_MODEL=my-model OPENAI_API_KEY=... bash scripts/setup_workspace.sh
#
# Options:  --workspace DIR (default: $ARGUS_WORKSPACE or <repo>/workspace)   --no-codex   --assets none|sink|all (default sink)
#           --renderer SPEC (blender | blender-fast | blender-balanced | blender-eevee | blender-cinema | custom)
# Writes:   <workspace>/{rounds,argus_auto_runs,argus_artifacts,keys,tools,assets_scenes}
#           <workspace>/codex_home/{config.toml,key.env}          (the default backend; key.env is chmod 600)
#           <workspace>/tools/codex                                (Codex CLI, needs Node.js >= 18 + npm)
#           <workspace>/argus.env                                  (source it before every run)
# Never prints the key.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
WS=${ARGUS_WORKSPACE:-$REPO/workspace}; CODEX=1; ASSETS=sink; RENDERER=${ARGUS_RENDERER:-blender}; RENDER_PROFILE=${ARGUS_RENDER_PROFILE:-balanced}
while [ $# -gt 0 ]; do
  case $1 in
    --workspace) WS=$2; shift 2 ;;
    --no-codex) CODEX=0; shift ;;
    --assets) ASSETS=$2; shift 2 ;;
    --renderer) RENDERER=$2; shift 2 ;;
    -h|--help) sed -n 2,14p "$0"; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
BASE=${ARGUS_RELAY_BASE:-https://api.openai.com/v1}; BASE=${BASE%/}
MODEL=${ARGUS_MODEL:-gpt-6.1-sol}
KEY=${OPENAI_API_KEY:-${SUB2API_OPENAI_API_KEY:-}}
mkdir -p "$WS"; WS=$(cd "$WS" && pwd)
echo "== workspace $WS"
mkdir -p "$WS"/{rounds,argus_auto_runs,argus_artifacts,keys,tools,assets_scenes}

CH="$WS/codex_home"; mkdir -p "$CH"
sed -e "s#__MODEL__#$MODEL#" -e "s#__BASE__#$BASE#" -e "s#__WORKSPACE__#$WS#" -e "s#__CODEX_HOME__#$CH#" \
    "$REPO/configs/codex_config.toml.example" > "$CH/config.toml"
if [ -n "$KEY" ]; then
  umask 077; printf 'export SUB2API_OPENAI_API_KEY=%s\n' "$KEY" > "$CH/key.env"; umask 022
  echo "== key written to $CH/key.env (chmod 600)"
else
  echo "!! no OPENAI_API_KEY given: live runs stay off (dry runs work). Re-run with OPENAI_API_KEY=... to add it."
fi

if [ "$CODEX" = 1 ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "== installing Codex CLI into $WS/tools/codex"
    npm install --silent --prefix "$WS/tools/codex" @openai/codex@^0.153 >/dev/null
    "$WS/tools/codex/node_modules/.bin/codex" --version || true
  else
    echo "!! npm not found: install Node.js >= 18, then re-run (or pass --no-codex for dry runs only)"
  fi
fi

case $ASSETS in
  none) ;;
  sink) python3 "$REPO/scripts/fetch_assets.py" --dest "$WS/assets_scenes" ;;
  all)  python3 "$REPO/scripts/fetch_assets.py" --all --dest "$WS/assets_scenes" ;;
  *) echo "--assets must be none, sink or all" >&2; exit 2 ;;
esac

BL=$(command -v blender || true)
cat > "$WS/argus.env" <<ENV
# source this before running Argus:  set -a; . $WS/argus.env; set +a
ARGUS_WORKSPACE=$WS
ARGUS_RELAY_BASE=$BASE
ARGUS_MODEL=$MODEL
ARGUS_SEARCH_MODEL=${ARGUS_SEARCH_MODEL:-$MODEL}
ARGUS_BLENDER=${ARGUS_BLENDER:-${BL:-/path/to/blender-4.5/blender}}
ARGUS_RENDERER=$RENDERER
ARGUS_RENDER_PROFILE=$RENDER_PROFILE
ARGUS_RENDER_WORKERS=${ARGUS_RENDER_WORKERS:-auto}
PYTHONPATH=$REPO
ENV
echo "== wrote $WS/argus.env"
echo "   optional: bash scripts/install_codex.sh  (verified cards as skills in your own Codex)"
if [[ "$RENDERER" == blender* ]] && [ -z "$BL" ] && [ -z "${ARGUS_BLENDER:-}" ]; then
  echo "!! Blender 4.5 not on PATH: edit ARGUS_BLENDER in $WS/argus.env before a live Blender run"
fi
cat <<NEXT

Next:
  set -a; . $WS/argus.env; set +a
  cd $REPO
  argus doctor                                 # check dependencies, GPU, Blender & config
  argus renderers                              # view fast/balanced/eevee/cinema & custom renderers
  python scripts/smoke_relay.py gpt            # one tiny call to your endpoint
  argus run --exp demo_vase --task tasks/vase_shatter.md --backend gpt --dry-run
NEXT
