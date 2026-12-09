# Using & Installing Argus Skills

Every verified skill card in Argus was filtered by a controlled rerun (base vs. base + card) and paired with verbatim source quotes. You can install them directly into **Codex**, **Claude Code**, or any custom skill directory—with zero GPUs, zero API keys, and zero third-party Python packages.

---

## 1. Browse Bundled Skill Packs

```bash
python3 -m argus skills catalog
# or if installed via `pip install -e .`:
argus skills catalog
argus-skills catalog --json
```

Each pack lives under `examples/cases/<case>/skill_library/skills.json`.

---

## 2. Install Skills Standalone

### Install all verified cards

```bash
# Into Codex (~/.codex/skills or $CODEX_HOME/skills)
python3 -m argus skills install --agent codex

# Into Claude Code (~/.claude/skills)
python3 -m argus skills install --agent claude

# Into a custom folder
python3 -m argus skills install --dest /path/to/skills
```

### Install specific case packs

```bash
python3 -m argus skills install --cases kitchen_sink,campfire_push --agent codex
```

### Also install the `argus` workflow skill

If you want your coding agent to know how to launch and manage Argus runs itself, add `--with-argus`:

```bash
python3 -m argus skills install --with-argus --agent codex
```

To install **only** the `argus` workflow skill without the card packs:

```bash
python3 -m argus skills install --cases none --with-argus --agent codex
```

*(Shell script alternative for Codex users: `bash scripts/install_codex.sh`, which can also enable automatic export in `workspace/argus.env`.)*

---

## 3. List & Safely Remove Skills

Argus writes a small `.argus_skill.json` marker file inside each folder it manages (`argus-*` and `argus/`). Existing skills with the same name that do **not** have that marker are never overwritten or removed.

```bash
argus skills list --agent codex
argus skills remove --agent codex
```

Start a new Codex or Claude Code session after installing so newly added `SKILL.md` files are loaded.

---

## 4. Auto-Export Newly Verified Skills

When `ARGUS_CODEX_SKILLS_DIR` is set in `workspace/argus.env` (or your environment), any new skill card verified during a live Argus run is automatically exported to your skills directory at the end of the round. Student agents inside an Argus run use an isolated workspace `CODEX_HOME`, so exported skills never leak into benchmark runs.
