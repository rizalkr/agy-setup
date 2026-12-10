#!/usr/bin/env python3
"""PreInvocation Graphify nudge hook for Antigravity CLI, IDE, and T3 Code ACP."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

MAX_STATE_ENTRIES = 50


def find_graphs(payload: dict) -> list[str]:
    """Return sorted relative/resolved workspace graph.json labels present in workspacePaths or cwd."""
    candidates: list[Path] = []
    raw_workspaces = payload.get("workspacePaths")
    if isinstance(raw_workspaces, list):
        for entry in raw_workspaces:
            if isinstance(entry, str) and entry.strip():
                candidates.append(Path(entry).expanduser())

    raw_cwd = payload.get("cwd")
    if isinstance(raw_cwd, str) and raw_cwd.strip():
        candidates.append(Path(raw_cwd).expanduser())

    if not candidates:
        candidates.append(Path.cwd())

    seen_roots: set[Path] = set()
    found: list[str] = []
    for root in candidates:
        try:
            resolved = root.resolve()
        except OSError:
            resolved = root
        if resolved in seen_roots:
            continue
        seen_roots.add(resolved)
        graph_file = resolved / "graphify-out" / "graph.json"
        if graph_file.is_file():
            found.append(str(graph_file))
    return sorted(found)


def load_state(state_path: Path) -> dict:
    """Load persisted per-conversation nudge state safely."""
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(state_path: Path, state: dict) -> None:
    """Persist up to MAX_STATE_ENTRIES recent conversation states."""
    if len(state) > MAX_STATE_ENTRIES:
        sorted_items = sorted(
            state.items(),
            key=lambda kv: kv[1].get("updated_at", 0) if isinstance(kv[1], dict) else 0,
            reverse=True,
        )[:MAX_STATE_ENTRIES]
        state = dict(sorted_items)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def run_nudge(home_dir: Path | None = None, payload: dict | None = None) -> dict:
    """Emit a once-per-conversation systemMessage when workspace graphify-out/graph.json exists."""
    if payload is None:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
    if not isinstance(payload, dict):
        return {}

    inv_num = payload.get("invocationNum", 0)
    if isinstance(inv_num, int) and inv_num != 0:
        return {}

    graphs = find_graphs(payload)
    if not graphs:
        return {}

    resolved_home = home_dir or Path.home()
    conv_id = str(payload.get("conversationId") or "default")
    state_path = resolved_home / ".gemini/cache/graphify_nudge_state.json"
    all_state = load_state(state_path)
    conv_state = all_state.get(conv_id)
    if isinstance(conv_state, dict) and conv_state.get("graphs") == graphs:
        return {}

    all_state[conv_id] = {
        "graphs": graphs,
        "updated_at": time.time(),
    }
    save_state(state_path, all_state)

    graph_list = ", ".join(graphs)
    msg = (
        f"[GRAPHIFY_HOOK] Knowledge graph detected at {graph_list}. "
        'For codebase questions, run `graphify query "<question>"` (or `graphify path` / '
        "`graphify explain`) before your first grep, search, or raw file read; read raw "
        "files only for lines already located, and read GRAPH_REPORT.md only for broad "
        "architecture review."
    )
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}


def main() -> None:
    try:
        output = run_nudge()
    except Exception:
        output = {}
    sys.stdout.write(json.dumps(output) + "\n")


if __name__ == "__main__":
    main()
