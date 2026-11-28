#!/usr/bin/env python3
"""GLM student (glm-5.3-flash via the OpenAI-compatible relay (ARGUS_RELAY_BASE), vision + bash) for Argus rounds.
Usage: glm_student.py ROUND GPU [MINUTES]"""
import os, sys
os.environ["QWEN_MODEL"] = os.environ.get("GLM_MODEL", "glm-5.3-flash")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import qw_student
if __name__ == "__main__":
    qw_student.main()
