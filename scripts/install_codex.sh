#!/usr/bin/env bash
# Connect Argus to your own Codex (CLI or desktop app). Three independent switches; re-running is safe.
#
#   --argus | --no-argus          install the `argus` skill (tells Codex how to run this repo)       default: --argus
#   --cards all|none|CASE[,CASE]  install verified skill cards as Codex skills, one per card           default: all
#                                 (CASE = a folder in examples/cases/, e.g. kitchen_sink,vase_shatter)
#   --auto-export | --no-auto-export
#                                 let later Argus runs export each newly verified card to Codex        default: --auto-export
#                                 (writes ARGUS_CODEX_SKILLS_DIR into workspace/argus.env; needs that file)
#   --remove                      remove what this script installed (argus skill and all argus-* cards)
#   --dest DIR                    skills dir (default: $ARGUS_CODEX_SKILLS_DIR, else $CODEX_HOME/skills, else ~/.codex/skills)
#
# Examples:
#   bash scripts/install_codex.sh                              # everything
#   bash scripts/install_codex.sh --no-argus --no-auto-export  # only the cards (no Argus setup, no GPU needed)
#   bash scripts/install_codex.sh --cards none                 # only the argus skill
#   bash scripts/install_codex.sh --cards kitchen_sink         # argus skill + the 5 sink cards
# Codex reads skills when a session starts: open a new session afterwards.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd)
DEST=${ARGUS_CODEX_SKILLS_DIR:-${CODEX_HOME:-$HOME/.codex}/skills}
ARGUS=1; CARDS=all; AUTO=1; REMOVE=0
usage() { sed -n 2,22p "$0"; exit "${1:-1}"; }
while [ $# -gt 0 ]; do
  case "$1" in
    --argus) ARGUS=1 ;;
    --no-argus) ARGUS=0 ;;
    --cards) CARDS=${2:?--cards needs all, none or a list of cases}; shift ;;
    --cards=*) CARDS=${1#--cards=} ;;
    --no-cases) CARDS=none ;;                       # old name, kept
    --auto-export) AUTO=1 ;;
    --no-auto-export) AUTO=0 ;;
    --remove) REMOVE=1 ;;
    --dest) DEST=${2:?}; shift ;;
    -h|--help) usage 0 ;;
    *) echo "unknown option $1" >&2; usage ;;
  esac
  shift
done
ENVF=${ARGUS_WORKSPACE:-$R/workspace}/argus.env

if [ "$REMOVE" = 1 ]; then
  PYTHONPATH="$R" python3 -m argus.integrations.codex.skills --remove --dest "$DEST"
  if [ -f "$DEST/argus/.argus_skill.json" ]; then rm -rf "$DEST/argus"; echo "removed $DEST/argus"; fi
  if [ -f "$ENVF" ] && grep -q '^ARGUS_CODEX_SKILLS_DIR=' "$ENVF"; then
    grep -v '^ARGUS_CODEX_SKILLS_DIR=' "$ENVF" > "$ENVF.tmp" && mv "$ENVF.tmp" "$ENVF"; echo "auto-export off ($ENVF)"
  fi
  exit 0
fi

# cards to install (checked before anything is written)
case "$CARDS" in
  none) echo "== cards: none installed (--cards none)" ;;
  all)  LIBS=("$R"/examples/cases/*/skill_library/skills.json) ;;
  *)    LIBS=(); IFS=, read -ra CS <<< "$CARDS"
        for c in "${CS[@]}"; do
          f="$R/examples/cases/$c/skill_library/skills.json"
          [ -f "$f" ] || { echo "no case '$c' (choose from: $(ls "$R/examples/cases" | grep -v '\.' | tr '\n' ' '))" >&2; exit 2; }
          LIBS+=("$f")
        done ;;
esac
mkdir -p "$DEST"
# 1. argus skill
if [ "$ARGUS" = 1 ]; then
  if [ -e "$DEST/argus" ] && [ ! -f "$DEST/argus/.argus_skill.json" ]; then
    echo "!! $DEST/argus exists and was not installed by Argus; leaving it alone" >&2
  else
    mkdir -p "$DEST/argus"
    sed "s#__ARGUS_REPO__#$R#g" "$R/argus/integrations/codex/argus_SKILL.md" > "$DEST/argus/SKILL.md"
    echo '{"installed_by": "scripts/install_codex.sh"}' > "$DEST/argus/.argus_skill.json"
    echo "== argus skill -> $DEST/argus"
  fi
else
  echo "== argus skill: not installed (--no-argus)"
fi
# 2. cards
if [ "$CARDS" != none ]; then
  PYTHONPATH="$R" python3 -m argus.integrations.codex.skills --dest "$DEST" "${LIBS[@]}"
fi
# 3. auto-export of cards verified in later runs
if [ -f "$ENVF" ]; then
  grep -v '^ARGUS_CODEX_SKILLS_DIR=' "$ENVF" > "$ENVF.tmp" || true
  if [ "$AUTO" = 1 ]; then
    echo "ARGUS_CODEX_SKILLS_DIR=$DEST" >> "$ENVF.tmp"; echo "== auto-export on: $ENVF sets ARGUS_CODEX_SKILLS_DIR=$DEST"
  else
    echo "== auto-export off (--no-auto-export)"
  fi
  mv "$ENVF.tmp" "$ENVF"
elif [ "$AUTO" = 1 ]; then
  echo "== auto-export: no workspace/argus.env yet (run scripts/setup_workspace.sh, then re-run this script)"
fi
echo "Open a new Codex session; check with:  python3 -m argus.integrations.codex.skills --list"
