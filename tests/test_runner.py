"""Offline regression tests for the CLI, gate execution and model selection."""

import io
import json
import os
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from argus import client, config
from argus.library import rubric_runtime
from argus.runner import main as runner
from argus.runner.cards import load_library
from argus.runner.cli import dry_run, parse_args
from argus.runner.commands import gate_command, student_command


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.object(config, "RUNS", self.root / "argus_auto_runs"))
        self.stack.enter_context(patch.object(runner, "W", str(self.root)))
        self.stack.enter_context(patch.object(client, "ACTIVE_BACKEND", client.BACKENDS["gpt"]))
        self.stack.enter_context(patch.dict(os.environ, ARGUS_CODEX_SKILLS_DIR=""))
        self.output = self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.task = self.root / "task.md"
        self.task.write_text("Render a vase for 10 seconds.")
        self.seed = self.root / "seed.json"
        self.seed.write_text(json.dumps([{"name": "impact", "do": ["Time the impact."]}]))
        self.exp = config.RUNS / "demo"

    def args(self, mode):
        return parse_args(
            [
                "--exp",
                "demo",
                "--task",
                str(self.task),
                "--library",
                str(self.seed),
                "--seed-mode",
                mode,
                "--rounds",
                "1",
                "--gate-gpus",
                "2,3",
            ]
        )

    def simulate(self, mode, frames=240):
        args = self.args(mode)
        dry_run(args, False, "test")
        mock = self.stack.enter_context
        mock(patch.object(runner, "run_check_first_search", return_value=[]))
        mock(patch.object(runner, "teacher_diagnose", return_value={}))
        mock(patch.object(runner, "search_mixed_sources_for_failures", return_value=[]))
        mock(patch.object(runner, "_invoke_student"))
        mock(patch.object(runner, "wait_blender_settled", side_effect=[240, frames]))
        judge = mock(patch.object(runner, "pair_judge_noref", return_value={"overall": 1}))
        launch = mock(patch.object(runner.subprocess, "Popen"))
        runner.run_experiment(args)
        preview = (self.exp / "dry_run/TASK_r0.md").read_text()
        self.assertEqual(preview, (self.root / "rounds/demo_r0/TASK.md").read_text())
        return preview, judge, launch

    def test_explicit_live_run_cannot_fall_back_to_preview(self):
        args = ["--live", "--task", str(self.task), "--exp", "demo"]
        with patch.object(config, "backend_ready", return_value=(False, "missing credential")):
            with self.assertRaisesRegex(SystemExit, "missing credential"):
                runner.main(args)
        with patch.object(config, "backend_ready", return_value=(True, "ok")), patch.object(config, "BLENDER", str(self.root / "missing")):
            with self.assertRaisesRegex(SystemExit, "Blender executable not found"):
                runner.main(args)
        self.assertFalse(self.exp.exists())

    def test_round_zero_seeds(self):
        preview, judge, launch = self.simulate("round0")
        self.assertIn("## card: impact", preview)
        launch.assert_not_called()
        judge.assert_not_called()
        cards, seeds = load_library(self.exp, self.seed, "gate")
        self.assertEqual(cards[0]["name"], "impact")
        self.assertEqual(seeds, [])

    def test_gate_seeds_require_verification(self):
        preview, judge, launch = self.simulate("gate")
        self.assertEqual(preview, self.task.read_text())
        judge.assert_called_once()
        self.assertEqual(launch.call_args.args[0][5], "2")
        self.assertIn("demo_r0_g0 2", self.output.getvalue())
        cards, _ = load_library(self.exp, "", "gate")
        self.assertEqual(cards[0]["verified_on"], "demo_r0_g0")

    def test_incomplete_render_never_enters_library(self):
        _, judge, _ = self.simulate("gate", frames=100)
        judge.assert_not_called()
        self.assertFalse((self.exp / "library/skills.json").exists())

    def test_commands_match_backend_scripts(self):
        for name, backend in client.BACKENDS.items():
            with self.subTest(backend=name):
                student = student_command(backend, "r0", 0, 10)
                gate = gate_command(backend, "r0", "card", "g0", 1, 15, "feedback")
                self.assertTrue(Path(student[1]).is_file())
                self.assertTrue(Path(gate[1]).is_file())
                tail = ["15"]
                if backend["runner"] == "codex":
                    tail = [backend["codex_home"], "15", "feedback"]
                elif name == "deepseek":
                    tail.append("feedback")
                self.assertEqual(gate[6:], tail)

    def test_review_failure_does_not_change_default_client(self):
        default = client.ACTIVE_BACKEND
        self.stack.enter_context(patch.object(rubric_runtime, "ART", self.root))
        self.stack.enter_context(patch.dict(os.environ, ARGUS_CHECK_BACKEND="deepseek"))
        with patch.object(client, "llm_call", side_effect=TimeoutError) as call:
            with self.assertRaises(TimeoutError):
                rubric_runtime.call_json("test", "prompt", [], 10)
        self.assertIs(call.call_args.kwargs["backend"], client.BACKENDS["deepseek"])
        self.assertIs(client.ACTIVE_BACKEND, default)

    def test_key_event_and_veto_override_overall_gain(self):
        self.assertFalse(runner._should_adopt({"overall": 2, "new_veto_failures": ["jump"]}))
        self.assertFalse(runner._should_adopt({"overall": 2, "key_event": {"weak_base": True, "score": 0}}))
