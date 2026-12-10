#!/usr/bin/env python3
"""Stdlib unit tests for agy-setup installer, sync, Context Guardian, and skill indexer."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


install_mod = load_module("agy_install", "install.py")
sync_mod = load_module("agy_sync", "sync.py")
guardian_mod = load_module("agy_guardian", "hooks/context-guardian.py")
graphify_nudge_mod = load_module("agy_graphify_nudge", "hooks/graphify-nudge.py")
indexer_mod = load_module("agy_indexer", "skill-library/rebuild-index.py")
token_stats_mod = load_module("agy_token_stats", "agy-token-stats.py")


class InstallTests(unittest.TestCase):
    def test_zero_byte_mcp_is_populated_and_non_empty_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cfg_mcp = home / ".gemini/config/mcp_config.json"
            agy_mcp = home / ".gemini/antigravity/mcp_config.json"
            cfg_mcp.parent.mkdir(parents=True, exist_ok=True)
            agy_mcp.parent.mkdir(parents=True, exist_ok=True)
            cfg_mcp.write_text("", encoding="utf-8")
            custom_mcp = {"mcpServers": {"custom": {"command": "echo"}}}
            agy_mcp.write_text(json.dumps(custom_mcp), encoding="utf-8")

            install_mod.install_setup(argv=[], home_dir=home, repo_dir=REPO_ROOT)

            self.assertEqual(json.loads(cfg_mcp.read_text(encoding="utf-8")), {"mcpServers": {}})
            self.assertEqual(json.loads(agy_mcp.read_text(encoding="utf-8")), custom_mcp)

    def test_gemini_rules_backup_before_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            global_rule = home / ".gemini/GEMINI.md"
            workspace_rule = home / "GEMINI.md"
            global_rule.parent.mkdir(parents=True, exist_ok=True)
            global_rule.write_text("# My custom global rules\n", encoding="utf-8")
            workspace_rule.write_text("# My custom workspace rules\n", encoding="utf-8")

            install_mod.install_setup(argv=[], home_dir=home, repo_dir=REPO_ROOT)

            self.assertEqual(
                (home / ".gemini/GEMINI.md.bak").read_text(encoding="utf-8"),
                "# My custom global rules\n",
            )
            self.assertEqual(
                (home / "GEMINI.md.bak").read_text(encoding="utf-8"),
                "# My custom workspace rules\n",
            )

            # Re-running when files already match repo must not overwrite .bak
            install_mod.install_setup(argv=[], home_dir=home, repo_dir=REPO_ROOT)
            self.assertEqual(
                (home / ".gemini/GEMINI.md.bak").read_text(encoding="utf-8"),
                "# My custom global rules\n",
            )

    def test_prune_preserves_custom_and_agents_skills_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills_dir = home / ".gemini/config/skills"
            custom_skill = skills_dir / "my-custom-skill"
            datacloud_skill = skills_dir / "datacloud-bloat"
            escape_dir = home / ".gemini/config/escape-dir"
            agents_skill = home / ".agents/skills/find-skills"
            for d in (custom_skill, datacloud_skill, escape_dir, agents_skill):
                d.mkdir(parents=True, exist_ok=True)
                (d / "SKILL.md").write_text("# skill\n", encoding="utf-8")
            (skills_dir / ".datacloud_skills_manifest").write_text(
                json.dumps({"skills": {"datacloud-bloat": {}, "../escape-dir": {}}}),
                encoding="utf-8",
            )

            install_mod.install_setup(argv=["--preset", "4"], home_dir=home, repo_dir=REPO_ROOT)

            self.assertTrue(custom_skill.is_dir())
            self.assertFalse(datacloud_skill.exists())
            self.assertTrue(escape_dir.is_dir())
            self.assertFalse((skills_dir / ".datacloud_skills_manifest").exists())
            self.assertTrue(agents_skill.is_dir())

            # Explicit --prune-skills removes non-core skills in ~/.gemini/config/skills
            install_mod.install_setup(argv=["--prune-skills"], home_dir=home, repo_dir=REPO_ROOT)
            self.assertFalse(custom_skill.exists())
            self.assertTrue((skills_dir / "lean-code").is_dir())

    def test_no_orchestrator_preserves_model_and_ux_preferences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cli_settings = home / ".gemini/antigravity-cli/settings.json"
            cli_settings.parent.mkdir(parents=True, exist_ok=True)
            existing = {
                "model": "My Custom Model",
                "orchestrator": {"planner": "Custom P", "executor": "Custom E"},
                "colorScheme": "light",
                "vimInsertFirst": False,
                "agentMode": "plan",
                "showThinking": True,
            }
            cli_settings.write_text(json.dumps(existing), encoding="utf-8")

            install_mod.install_setup(
                argv=["--preset", "2", "--no-orchestrator"], home_dir=home, repo_dir=REPO_ROOT
            )

            updated = json.loads(cli_settings.read_text(encoding="utf-8"))
            self.assertEqual(updated["model"], "My Custom Model")
            self.assertEqual(updated["orchestrator"], existing["orchestrator"])
            self.assertEqual(updated["colorScheme"], "light")
            self.assertFalse(updated["vimInsertFirst"])
            self.assertEqual(updated["agentMode"], "plan")
            self.assertTrue(updated["showThinking"])
            self.assertEqual(updated["artifactReviewPolicy"], "always-proceed")

            preset_data = json.loads(
                (home / ".gemini/config/hooks/preset.json").read_text(encoding="utf-8")
            )
            self.assertEqual(preset_data["preset"], "ultra-saver")

    def test_preset_updates_orchestrator_without_overwriting_ux(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cli_settings = home / ".gemini/antigravity-cli/settings.json"
            cli_settings.parent.mkdir(parents=True, exist_ok=True)
            cli_settings.write_text(
                json.dumps({"colorScheme": "light", "vimInsertFirst": False}),
                encoding="utf-8",
            )

            install_mod.install_setup(argv=["--preset", "1"], home_dir=home, repo_dir=REPO_ROOT)

            updated = json.loads(cli_settings.read_text(encoding="utf-8"))
            self.assertEqual(updated["model"], "Orchestrator (Argon)")
            self.assertEqual(updated["orchestrator"]["planner"], "Gemini 4 Argon (Medium)")
            self.assertEqual(updated["colorScheme"], "light")
            self.assertFalse(updated["vimInsertFirst"])

    def test_minimal_install_writes_default_preset_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install_mod.install_setup(argv=[], home_dir=home, repo_dir=REPO_ROOT)
            preset_path = home / ".gemini/config/hooks/preset.json"
            self.assertTrue(preset_path.is_file())
            self.assertEqual(json.loads(preset_path.read_text(encoding="utf-8"))["preset"], "neon-balanced")

    def test_graphify_hook_merges_and_quotes_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            spaced_bin = home / "bin with spaces/graphify"
            spaced_bin.parent.mkdir(parents=True, exist_ok=True)
            spaced_bin.write_text("#!/bin/sh\n", encoding="utf-8")

            settings_path = home / ".gemini/settings.json"
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            settings_path.write_text(
                json.dumps({"hooks": {"AfterTool": [{"matcher": "write_file", "hooks": []}]}}),
                encoding="utf-8",
            )

            with patch.object(install_mod.shutil, "which", return_value=str(spaced_bin)):
                install_mod.install_setup(
                    argv=["--preset", "4", "--with-hooks"], home_dir=home, repo_dir=REPO_ROOT
                )
                # Re-run to ensure idempotency
                install_mod.install_setup(
                    argv=["--preset", "4", "--with-hooks"], home_dir=home, repo_dir=REPO_ROOT
                )

            settings_data = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertIn("AfterTool", settings_data["hooks"])
            before_tool = settings_data["hooks"]["BeforeTool"]
            self.assertEqual(len(before_tool), 1)
            self.assertEqual(
                before_tool[0]["hooks"][0]["command"], f'"{spaced_bin}" hook-guard gemini'
            )

    def test_install_wires_token_stats_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install_mod.install_setup(argv=[], home_dir=home, repo_dir=REPO_ROOT)

            installed_script = home / ".gemini/bin/agy-token-stats.py"
            self.assertTrue(installed_script.is_file())
            if os.name == "nt":
                self.assertTrue((home / ".local/bin/agy-token-stats.cmd").is_file())
                self.assertTrue((home / ".local/bin/agy-token-stats.ps1").is_file())
            else:
                launcher = home / ".local/bin/agy-token-stats"
                self.assertTrue(launcher.is_symlink())
                self.assertEqual(launcher.resolve(), installed_script.resolve())

    def test_install_symlinks_hooks_into_t3_antigravity_providers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            provider_cfg = home / ".t3/userdata/providers/antigravity/prov-1/config"
            provider_cfg.mkdir(parents=True, exist_ok=True)

            install_mod.install_setup(argv=[], home_dir=home, repo_dir=REPO_ROOT)

            hooks_json = home / ".gemini/config/hooks.json"
            hooks_dir = home / ".gemini/config/hooks"
            hooks_data = json.loads(hooks_json.read_text(encoding="utf-8"))
            self.assertIn("context-guardian", hooks_data)
            self.assertIn("graphify-nudge", hooks_data)
            self.assertTrue((hooks_dir / "graphify-nudge.py").is_file())

            if os.name != "nt":
                self.assertTrue((provider_cfg / "hooks.json").is_symlink())
                self.assertEqual((provider_cfg / "hooks.json").resolve(), hooks_json.resolve())
                self.assertTrue((provider_cfg / "hooks").is_symlink())
                self.assertEqual((provider_cfg / "hooks").resolve(), hooks_dir.resolve())


class SyncTests(unittest.TestCase):
    def test_sync_normalizes_hooks_json_and_preserves_custom_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            repo = root / "repo"

            (home / ".gemini/config/skills/my-local-skill").mkdir(parents=True, exist_ok=True)
            (home / ".gemini/config/skills/lean-code").mkdir(parents=True, exist_ok=True)
            (home / ".gemini/config/skills/lean-code/SKILL.md").write_text("# lean\n", encoding="utf-8")
            (home / ".gemini/config/hooks").mkdir(parents=True, exist_ok=True)
            (home / ".gemini/skill-library").mkdir(parents=True, exist_ok=True)
            (home / ".gemini/skill-library/rebuild-index.py").write_text(
                (REPO_ROOT / "skill-library/rebuild-index.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (home / ".gemini/GEMINI.md").write_text("# global\n", encoding="utf-8")
            (home / "GEMINI.md").write_text("# workspace\n", encoding="utf-8")
            (home / ".gemini/config/hooks/context-guardian.py").write_text("# hook\n", encoding="utf-8")
            (home / ".gemini/config/hooks.json").write_text(
                json.dumps(
                    {
                        "context-guardian": {
                            "PreInvocation": [
                                {
                                    "type": "command",
                                    "command": '"C:\\Python312\\python.exe" "C:\\Users\\Test\\context-guardian.py"',
                                    "timeout": 5,
                                }
                            ]
                        },
                        "personal-hook": {"PreInvocation": []},
                    }
                ),
                encoding="utf-8",
            )

            (repo / "skill-library").mkdir(parents=True, exist_ok=True)
            (repo / "skill-library/rebuild-index.py").write_text(
                (REPO_ROOT / "skill-library/rebuild-index.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            sync_mod.sync_setup(home_dir=home, repo_dir=repo)

            # Live custom skill was not deleted
            self.assertTrue((home / ".gemini/config/skills/my-local-skill").is_dir())
            self.assertFalse((repo / "core-skills/my-local-skill").exists())

            synced_hooks = json.loads((repo / "hooks/hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(list(synced_hooks.keys()), ["context-guardian"])
            self.assertEqual(
                synced_hooks["context-guardian"]["PreInvocation"][0]["command"],
                "python3 ~/.gemini/config/hooks/context-guardian.py",
            )


class GuardianAndIndexerTests(unittest.TestCase):
    def test_evaluate_zone_and_cooldown(self) -> None:
        thresholds = guardian_mod.DEFAULT_THRESHOLDS
        self.assertEqual(guardian_mod.evaluate_zone(10, 10_000, thresholds), "GREEN")
        self.assertEqual(guardian_mod.evaluate_zone(75, 10_000, thresholds), "YELLOW")
        self.assertEqual(guardian_mod.evaluate_zone(10, 85_000, thresholds), "YELLOW")
        self.assertEqual(guardian_mod.evaluate_zone(120, 10_000, thresholds), "RED")
        self.assertEqual(guardian_mod.evaluate_zone(10, 135_000, thresholds), "RED")

        self.assertTrue(guardian_mod.should_notify("YELLOW", 75, 0, None, thresholds))
        state = {"zone": "YELLOW", "last_warn_step": 75, "last_compact_step": 0}
        self.assertFalse(guardian_mod.should_notify("YELLOW", 90, 0, state, thresholds))
        self.assertTrue(guardian_mod.should_notify("YELLOW", 110, 0, state, thresholds))
        self.assertTrue(guardian_mod.should_notify("RED", 80, 0, state, thresholds))

    def test_inspect_transcript_compact_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "transcript.jsonl"
            entries = [
                {"step_index": 0, "source": "MODEL", "input_tokens": 50_000, "cache_read_tokens": 0},
                # 20% drop should NOT trigger compact reset (ratio=0.55)
                {"step_index": 1, "source": "MODEL", "input_tokens": 40_000, "cache_read_tokens": 0},
                # Explicit /compact command
                {"step_index": 2, "source": "USER_EXPLICIT", "content": "<USER_REQUEST>\n/compact\n</USER_REQUEST>"},
                {"step_index": 3, "source": "MODEL", "input_tokens": 12_000, "cache_read_tokens": 0},
            ]
            transcript.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")

            total, last_compact, latest_tokens = guardian_mod.inspect_transcript(transcript, 0)
            self.assertEqual(total, 4)
            self.assertEqual(last_compact, 2)
            self.assertEqual(latest_tokens, 12_000)

    def test_resolve_transcript_supports_gemini_home_acp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            gemini_home = root / "t3-provider"
            conv_id = "conv-acp-1"
            transcript = (
                gemini_home
                / "antigravity-acp/brain"
                / conv_id
                / ".system_generated/logs/transcript.jsonl"
            )
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text('{"step_index":0}\n', encoding="utf-8")

            resolved = guardian_mod.resolve_transcript(
                {"conversationId": conv_id}, home, gemini_home=gemini_home
            )
            self.assertEqual(resolved, transcript)

    def test_graphify_nudge_fires_once_at_invocation_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            ws = root / "workspace"
            graph = ws / "graphify-out/graph.json"
            graph.parent.mkdir(parents=True, exist_ok=True)
            graph.write_text("{}", encoding="utf-8")

            # Follow-up model call in same turn must not nudge
            self.assertEqual(
                graphify_nudge_mod.run_nudge(
                    home_dir=home,
                    payload={"invocationNum": 1, "workspacePaths": [str(ws)], "conversationId": "c1"},
                ),
                {},
            )

            # First invocation in conversation with graph.json emits injectSteps
            first = graphify_nudge_mod.run_nudge(
                home_dir=home,
                payload={"invocationNum": 0, "workspacePaths": [str(ws)], "conversationId": "c1"},
            )
            self.assertIn("injectSteps", first)
            msg = first["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("graphify query", msg)

            # Second turn in same conversation is debounced
            self.assertEqual(
                graphify_nudge_mod.run_nudge(
                    home_dir=home,
                    payload={"invocationNum": 0, "workspacePaths": [str(ws)], "conversationId": "c1"},
                ),
                {},
            )

            # Workspace without graph.json emits nothing
            empty_ws = root / "no-graph"
            empty_ws.mkdir()
            self.assertEqual(
                graphify_nudge_mod.run_nudge(
                    home_dir=home,
                    payload={"invocationNum": 0, "workspacePaths": [str(empty_ws)], "conversationId": "c2"},
                ),
                {},
            )

    def test_rebuild_index_renders_all_64_skills(self) -> None:
        rendered = indexer_mod.build_index()
        self.assertIn("Total indexed skills: 64.", rendered)
        self.assertIn("## web-styles (23)", rendered)
        self.assertIn("## motion-video (16)", rendered)
        self.assertIn("## security (1)", rendered)
        self.assertIn("## docs-office (4)", rendered)
        self.assertIn("## data-ai (6)", rendered)
        self.assertIn("`fastapi-pydantic-v2`", rendered)
        self.assertIn("`laravel13-specialist`", rendered)
        self.assertIn("`frontend-design`", rendered)
        self.assertIn("`minimal`", rendered)
        self.assertIn("`neobrutalism`", rendered)
        self.assertIn("`remotion-video`", rendered)
        self.assertIn("`short-form-video`", rendered)
        self.assertIn("`explainer-video`", rendered)
        self.assertIn("`security-audit`", rendered)
        self.assertIn("`marketplace-anti-slop-studio`", rendered)
        self.assertIn("`canvas-design`", rendered)
        self.assertIn("`conversion-copywriting`", rendered)
        self.assertIn("`copy-editing`", rendered)
        self.assertIn("`remotion-best-practices`", rendered)
        self.assertIn("`playwright-recording`", rendered)
        self.assertIn("`video-shotcraft`", rendered)
        self.assertIn("`colab-rclone-hybrid`", rendered)


class TokenStatsTests(unittest.TestCase):
    @staticmethod
    def _write_transcript(home: Path, env: str, cid: str, lines: list[str]) -> None:
        subdir = "antigravity-cli" if env == "cli" else "antigravity"
        target = home / ".gemini" / subdir / "brain" / cid / ".system_generated/logs/transcript.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_load_and_summarize_handles_cli_ide_dedup_malformed_and_cache_bust(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            # CLI session with malformed line, guardian warnings, /compact, same-model + model-switch bust
            self._write_transcript(
                home,
                "cli",
                "sess-1",
                [
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-11-20T09:00:00", "content": "hi"}),
                    "{not valid json",
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-20T09:00:05",
                        "model": "model-a",
                        "input_tokens": 10_000,
                        "cache_read_tokens": 0,
                        "output_tokens": 500,
                    }),
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-20T09:00:10",
                        "model": "model-a",
                        "input_tokens": 2_000,
                        "cache_read_tokens": 10_000,
                        "output_tokens": 300,
                    }),
                    json.dumps({"type": "GENERIC", "content": "[CONTEXT_GUARDIAN: YELLOW ZONE]"}),
                    json.dumps({"type": "GENERIC", "content": "[CONTEXT_GUARDIAN: RED ZONE]"}),
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-11-20T09:01:00", "content": "/compact keep"}),
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-20T09:01:05",
                        "model": "model-b",
                        "input_tokens": 25_000,
                        "cache_read_tokens": 0,
                        "output_tokens": 200,
                    }),
                ],
            )
            # Duplicate cid in IDE should be ignored when env='all'
            self._write_transcript(
                home,
                "ide",
                "sess-1",
                [
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-11-20T09:00:00", "content": "dup"}),
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-20T09:00:01",
                        "model": "model-dup",
                        "input_tokens": 99_999,
                        "cache_read_tokens": 0,
                        "output_tokens": 999,
                    }),
                ],
            )
            # Distinct IDE session
            self._write_transcript(
                home,
                "ide",
                "sess-2",
                [
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-11-25T10:00:00", "content": "check"}),
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-25T10:00:05",
                        "model": "model-a",
                        "input_tokens": 8_000,
                        "cache_read_tokens": 0,
                        "output_tokens": 400,
                    }),
                ],
            )

            sessions = token_stats_mod.load_sessions(home, env_filter="all")
            self.assertEqual(len(sessions), 2)
            self.assertEqual([s["cid"] for s in sessions], ["sess-1", "sess-2"])

            summary = token_stats_mod.summarize_sessions(sessions)
            self.assertEqual(summary["sessions"], 2)
            self.assertEqual(summary["active_days"], 2)
            self.assertEqual(summary["user_turns"], 3)
            self.assertEqual(summary["llm_calls"], 4)
            self.assertEqual(summary["new_in"], 45_000)
            self.assertEqual(summary["cache_read"], 10_000)
            self.assertEqual(summary["total_in"], 55_000)
            self.assertEqual(summary["output"], 1_400)
            self.assertEqual(summary["max_peak_ctx"], 25_000)
            self.assertEqual(summary["guardian_yellow"], 1)
            self.assertEqual(summary["guardian_red"], 1)
            self.assertEqual(summary["compacts"], 1)
            self.assertEqual(summary["same_model_bust_pct"], 0.0)
            self.assertEqual(summary["same_model_new_in_per_call"], 2_000.0)
            self.assertEqual(summary["switch_calls"], 1)
            self.assertEqual(summary["switch_bust_pct"], 100.0)
            self.assertEqual(summary["switch_new_in_per_call"], 25_000.0)

    def test_daily_weekly_compare_and_json_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._write_transcript(
                home,
                "cli",
                "before-1",
                [
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-11-20T10:00:00", "content": "q1"}),
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-20T10:00:02",
                        "model": "m1",
                        "input_tokens": 20_000,
                        "cache_read_tokens": 80_000,
                        "output_tokens": 1_000,
                    }),
                ],
            )
            self._write_transcript(
                home,
                "cli",
                "after-1",
                [
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-11-24T10:00:00", "content": "q2"}),
                    json.dumps({
                        "type": "PLANNER_RESPONSE",
                        "created_at": "2026-11-24T10:00:02",
                        "model": "m1",
                        "input_tokens": 10_000,
                        "cache_read_tokens": 40_000,
                        "output_tokens": 1_000,
                    }),
                ],
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = token_stats_mod.main([
                    "--home", str(home),
                    "--period", "weekly",
                    "--compare", "2026-11-23T08:27",
                    "--json",
                ])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(len(payload["periods"]), 2)
            self.assertEqual([p["period"] for p in payload["periods"]], ["2026-W47", "2026-W48"])
            self.assertEqual(payload["comparison"]["before"]["total_in_per_turn"], 100_000.0)
            self.assertEqual(payload["comparison"]["after"]["total_in_per_turn"], 50_000.0)
            self.assertEqual(payload["comparison"]["deltas_pct"]["total_in_per_turn"], -50.0)


if __name__ == "__main__":
    unittest.main()
