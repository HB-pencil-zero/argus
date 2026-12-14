#!/usr/bin/env bash
# One-time setup of an Argus workspace on a new machine.
#
#   bash scripts/setup_workspace.sh --interactive
#   For unattended setup, export OPENAI_API_KEY, ARGUS_RELAY_BASE and ARGUS_MODEL first.
#
# Options:  --workspace DIR (default: $ARGUS_WORKSPACE or <repo>/workspace)   --no-codex   --assets none|sink|all (default sink)
# Writes:   <workspace>/{rounds,argus_auto_runs,argus_artifacts,keys,tools,assets_scenes}
#           <workspace>/codex_home_sub500/{config.toml,key.env}   (the default backend; key.env is chmod 600)
#           <workspace>/tools/codex                                (Codex CLI, needs Node.js >= 18 + npm)
#           <workspace>/argus.env                                  (source it before every run)
# Never prints the key.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
WS=${ARGUS_WORKSPACE:-$REPO/workspace}; CODEX=1; ASSETS=sink; INTERACTIVE=0
while [ $# -gt 0 ]; do
  case $1 in
    --interactive) INTERACTIVE=1; shift ;;
    --workspace) WS=$2; shift 2 ;;
    --no-codex) CODEX=0; shift ;;
    --assets) ASSETS=$2; shift 2 ;;
    -h|--help) sed -n 2,13p "$0"; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
BASE=${ARGUS_RELAY_BASE:-https://api.openai.com/v1}; BASE=${BASE%/}
MODEL=${ARGUS_MODEL:-gpt-6.1-sol}
KEY=${OPENAI_API_KEY:-${SUB2API_OPENAI_API_KEY:-}}
if [ "$INTERACTIVE" = 1 ]; then
  read -rp "API base URL (include /v1 if required): " BASE
  read -rp "Model ID: " MODEL
  read -rsp "Your API key (hidden): " KEY
  printf '\n'
  BASE=${BASE%/}
  if [[ -z "$BASE" || -z "$MODEL" || -z "$KEY" ]]; then
    echo "Setup stopped. Enter the base URL, model ID and API key." >&2
    exit 2
  fi
  if [[ "$BASE" != https://* && "$BASE" != http://* ]]; then
    echo "Enter a full API base URL starting with https:// or http://." >&2
    exit 2
  fi
fi
if [[ "$KEY" == *"'"* || "$KEY" == *[[:space:]]* ]]; then
  echo "Enter the API token without single quotes or whitespace." >&2
  exit 2
fi
mkdir -p "$WS"; WS=$(cd "$WS" && pwd)
echo "== workspace $WS"
mkdir -p "$WS"/{rounds,argus_auto_runs,argus_artifacts,keys,tools,assets_scenes}

CH="$WS/codex_home_sub500"; mkdir -p "$CH"
sed -e "s#__MODEL__#$MODEL#" -e "s#__BASE__#$BASE#" -e "s#__WORKSPACE__#$WS#" -e "s#__CODEX_HOME__#$CH#" \
    "$REPO/configs/codex_config.toml.example" > "$CH/config.toml"
if [ -n "$KEY" ]; then
  KEY_FILE=$(mktemp "$CH/.key.env.XXXXXX")
  printf "export SUB2API_OPENAI_API_KEY='%s'\n" "$KEY" > "$KEY_FILE"
  mv "$KEY_FILE" "$CH/key.env"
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
{
  printf 'ARGUS_WORKSPACE=%q\n' "$WS"
  printf 'ARGUS_RELAY_BASE=%q\n' "$BASE"
  printf 'ARGUS_MODEL=%q\n' "$MODEL"
  printf 'ARGUS_SEARCH_MODEL=%q\n' "${ARGUS_SEARCH_MODEL:-$MODEL}"
  printf 'ARGUS_BLENDER=%q\n' "${ARGUS_BLENDER:-${BL:-/path/to/blender-4.5/blender}}"
  printf 'PYTHONPATH=%q\n' "$REPO"
} > "$WS/argus.env"
echo "== wrote $WS/argus.env"
echo "   optional: bash scripts/install_codex.sh  (verified cards as skills in your own Codex)"
[ -z "$BL" ] && [ -z "${ARGUS_BLENDER:-}" ] && echo "!! Blender 4.5 not on PATH: edit ARGUS_BLENDER in $WS/argus.env before a live run"
cat <<NEXT

Next:
  set -a; . $WS/argus.env; set +a
  cd $REPO
  python3 -m argus.config                       # check paths
  python3 tests/blender_smoke.py              # render eight frames on CPU
  python3 scripts/smoke_relay.py gpt           # one paid call
  bash examples/cases/vase_shatter/reproduce.sh --live  # paid GPU experiment
NEXT
