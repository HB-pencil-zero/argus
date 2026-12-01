#!/usr/bin/env bash
# Connect Argus to your own Codex (CLI or desktop app). Run once; re-running is safe.
#
#   bash scripts/install_codex.sh                 # argus skill + the verified cards of every example case
#   bash scripts/install_codex.sh --no-cases      # only the argus skill (cards come from your own runs)
#   bash scripts/install_codex.sh --remove        # remove everything this script installed
#
# What it does:
#   1. installs the `argus` skill (codex/skills/argus) into <skills dir>/argus, with this repo's path filled in;
#   2. exports examples/cases/*/skill_library/skills.json as one `argus-<card>` skill per verified card;
#   3. sets ARGUS_CODEX_SKILLS_DIR in workspace/argus.env (if it exists), so every card the teacher verifies in a
#      later run is exported automatically.
# Skills dir: $ARGUS_CODEX_SKILLS_DIR, else $CODEX_HOME/skills, else ~/.codex/skills.
# Codex reads skills when a session starts: open a new session afterwards.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd)
DEST=${ARGUS_CODEX_SKILLS_DIR:-${CODEX_HOME:-$HOME/.codex}/skills}
CASES=1
case "${1:-}" in
  --no-cases) CASES=0 ;;
  --remove)
    PYTHONPATH="$R" python3 -m argus.codex_skills --remove --dest "$DEST"
    [ -f "$DEST/argus/.argus_skill.json" ] && rm -rf "$DEST/argus" && echo "removed $DEST/argus"
    exit 0 ;;
  "") ;;
  *) sed -n 2,16p "$0"; exit 1 ;;
esac
mkdir -p "$DEST"
if [ -e "$DEST/argus" ] && [ ! -f "$DEST/argus/.argus_skill.json" ]; then
  echo "!! $DEST/argus exists and was not installed by Argus; leaving it alone"; exit 1
fi
mkdir -p "$DEST/argus"
sed "s#__ARGUS_REPO__#$R#g" "$R/codex/skills/argus/SKILL.md" > "$DEST/argus/SKILL.md"
echo '{"installed_by": "scripts/install_codex.sh"}' > "$DEST/argus/.argus_skill.json"
echo "== argus skill -> $DEST/argus"
if [ "$CASES" = 1 ]; then
  PYTHONPATH="$R" python3 -m argus.codex_skills --dest "$DEST" "$R"/examples/cases/*/skill_library/skills.json
fi
ENVF=${ARGUS_WORKSPACE:-$R/workspace}/argus.env
if [ -f "$ENVF" ]; then
  grep -v '^ARGUS_CODEX_SKILLS_DIR=' "$ENVF" > "$ENVF.tmp" || true
  echo "ARGUS_CODEX_SKILLS_DIR=$DEST" >> "$ENVF.tmp" && mv "$ENVF.tmp" "$ENVF"
  echo "== $ENVF: ARGUS_CODEX_SKILLS_DIR=$DEST (new verified cards are exported automatically)"
else
  echo "   (no workspace/argus.env yet: after scripts/setup_workspace.sh, re-run this script or set ARGUS_CODEX_SKILLS_DIR)"
fi
echo "Open a new Codex session; check with:  python -m argus.codex_skills --list"
