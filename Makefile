PYTHON ?= python3
VENV_BIN := $(shell dirname $$(which $(PYTHON)))

.PHONY: install test lint doctor dry-run

install:
	$(PYTHON) -m pip install -e .

lint:
	$(PYTHON) -m compileall -q argus scripts tests
	bash -n argus/students/*.sh scripts/*.sh examples/cases/*.sh

test: lint
	$(PYTHON) tests/t_audit.py
	$(PYTHON) tests/codex_skills_check.py
	$(PYTHON) tests/renderer_check.py
	$(PYTHON) tests/cli_check.py

doctor:
	PYTHONPATH=. $(PYTHON) -m argus doctor

dry-run:
	PYTHONPATH=. $(PYTHON) -m argus run --exp demo_vase --task tasks/vase_shatter.md --renderer blender-balanced --dry-run
