#!/usr/bin/env python3
"""Antigravity (CLI & IDE) token usage and compaction analytics tool."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


def format_tokens(value: float) -> str:
    """Format token counts compactly (e.g., 12.3M, 843.8k, 602)."""
    abs_val = abs(value)
    if abs_val >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if abs_val >= 1_000:
        return f"{value / 1_000:.1f}k"
    return f"{value:.0f}"


def parse_datetime_arg(raw: str) -> datetime:
    """Parse YYYY-MM-DD or YYYY-MM-DDTHH:MM into a local timezone-aware datetime."""
    local_tz = datetime.now().astimezone().tzinfo
    text = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=local_tz)
        except ValueError:
            continue
    raise SystemExit(f"Invalid datetime '{raw}'. Expected YYYY-MM-DD or YYYY-MM-DDTHH:MM.")


def _parse_iso_local(ts_str: str, local_tz: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=local_tz)
    return dt.astimezone(local_tz)


def _parse_transcript(path: Path, env: str, cid: str, local_tz: Any) -> dict[str, Any] | None:
    first_ts: datetime | None = None
    user_turns = 0
    llm_calls = 0
    in_tok = 0
    cache_tok = 0
    out_tok = 0
    peak_ctx = 0
    first_ctx = 0
    models: Counter[str] = Counter()
    guardian_yellow = 0
    guardian_red = 0
    compacts = 0
    same_model_calls = 0
    same_model_new_in = 0
    same_model_busts = 0
    switch_calls = 0
    switch_new_in = 0
    switch_busts = 0
    prev_model: str | None = None

    try:
        fh = path.open("r", encoding="utf-8", errors="replace")
    except OSError:
        return None

    with fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue
            if "CONTEXT_GUARDIAN: YELLOW" in line:
                guardian_yellow += 1
            if "CONTEXT_GUARDIAN: RED" in line:
                guardian_red += 1
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue

            ts_str = entry.get("created_at")
            if isinstance(ts_str, str) and ts_str:
                parsed_ts = _parse_iso_local(ts_str, local_tz)
                if parsed_ts is not None and (first_ts is None or parsed_ts < first_ts):
                    first_ts = parsed_ts

            entry_type = str(entry.get("type", ""))
            if entry_type == "USER_INPUT":
                user_turns += 1
                if "/compact" in str(entry.get("content", "")):
                    compacts += 1

            if "input_tokens" in entry or "output_tokens" in entry:
                call_in = int(entry.get("input_tokens") or 0)
                call_cache = int(entry.get("cache_read_tokens") or 0)
                call_out = int(entry.get("output_tokens") or 0)
                model = str(entry.get("model") or "unknown")

                ctx = call_in + call_cache
                if llm_calls == 0:
                    first_ctx = ctx
                if ctx > peak_ctx:
                    peak_ctx = ctx

                in_tok += call_in
                cache_tok += call_cache
                out_tok += call_out
                llm_calls += 1
                models[model] += 1

                if prev_model is not None:
                    is_bust = (call_cache == 0 and call_in > 5_000) or (
                        call_in > call_cache and call_in > 20_000
                    )
                    if model == prev_model:
                        same_model_calls += 1
                        same_model_new_in += call_in
                        if is_bust:
                            same_model_busts += 1
                    else:
                        switch_calls += 1
                        switch_new_in += call_in
                        if is_bust:
                            switch_busts += 1
                prev_model = model

    if llm_calls == 0 or first_ts is None:
        return None

    return {
        "cid": cid,
        "env": env,
        "first_ts": first_ts,
        "user_turns": user_turns,
        "llm_calls": llm_calls,
        "in_tok": in_tok,
        "cache_tok": cache_tok,
        "out_tok": out_tok,
        "peak_ctx": peak_ctx,
        "first_ctx": first_ctx,
        "models": models,
        "guardian_yellow": guardian_yellow,
        "guardian_red": guardian_red,
        "compacts": compacts,
        "same_model_calls": same_model_calls,
        "same_model_new_in": same_model_new_in,
        "same_model_busts": same_model_busts,
        "switch_calls": switch_calls,
        "switch_new_in": switch_new_in,
        "switch_busts": switch_busts,
    }


def load_sessions(home_dir: Path, env_filter: str = "all") -> list[dict[str, Any]]:
    """Discover and parse Antigravity CLI & IDE transcripts under home_dir."""
    local_tz = datetime.now().astimezone().tzinfo
    env_dirs: list[tuple[str, Path]] = []
    if env_filter in ("all", "cli"):
        env_dirs.append(("cli", home_dir / ".gemini/antigravity-cli/brain"))
    if env_filter in ("all", "ide"):
        env_dirs.append(("ide", home_dir / ".gemini/antigravity/brain"))

    sessions: list[dict[str, Any]] = []
    seen_cids: set[str] = set()

    for env, brain_dir in env_dirs:
        if not brain_dir.is_dir():
            continue
        for transcript in sorted(brain_dir.glob("*/.system_generated/logs/transcript.jsonl")):
            cid = transcript.parts[-4]
            if cid in seen_cids:
                continue
            parsed = _parse_transcript(transcript, env, cid, local_tz)
            if parsed is not None:
                seen_cids.add(cid)
                sessions.append(parsed)

    sessions.sort(key=lambda s: s["first_ts"])
    return sessions


def summarize_sessions(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate token, cache, peak-context, and compaction metrics across sessions."""
    n = len(sessions)
    active_days = len({s["first_ts"].strftime("%Y-%m-%d") for s in sessions})
    user_turns = sum(s["user_turns"] for s in sessions)
    llm_calls = sum(s["llm_calls"] for s in sessions)
    new_in = sum(s["in_tok"] for s in sessions)
    cache_read = sum(s["cache_tok"] for s in sessions)
    total_in = new_in + cache_read
    output = sum(s["out_tok"] for s in sessions)

    peaks = [s["peak_ctx"] for s in sessions]
    same_calls = sum(s["same_model_calls"] for s in sessions)
    same_new_in = sum(s["same_model_new_in"] for s in sessions)
    same_busts = sum(s["same_model_busts"] for s in sessions)
    sw_calls = sum(s["switch_calls"] for s in sessions)
    sw_new_in = sum(s["switch_new_in"] for s in sessions)
    sw_busts = sum(s["switch_busts"] for s in sessions)

    model_counts: Counter[str] = Counter()
    for s in sessions:
        model_counts.update(s["models"])

    eff_proxy = new_in + 0.1 * cache_read + 4.0 * output
    top_models = [
        (model, count, (count / llm_calls * 100.0) if llm_calls else 0.0)
        for model, count in model_counts.most_common(5)
    ]

    return {
        "sessions": n,
        "active_days": active_days,
        "user_turns": user_turns,
        "turns_per_day": (user_turns / active_days) if active_days else 0.0,
        "llm_calls": llm_calls,
        "calls_per_day": (llm_calls / active_days) if active_days else 0.0,
        "new_in": new_in,
        "cache_read": cache_read,
        "total_in": total_in,
        "output": output,
        "cache_hit_pct": (cache_read / total_in * 100.0) if total_in else 0.0,
        "total_in_per_turn": (total_in / user_turns) if user_turns else 0.0,
        "new_in_per_turn": (new_in / user_turns) if user_turns else 0.0,
        "output_per_turn": (output / user_turns) if user_turns else 0.0,
        "eff_proxy_per_turn": (eff_proxy / user_turns) if user_turns else 0.0,
        "total_in_per_day": (total_in / active_days) if active_days else 0.0,
        "median_peak_ctx": float(statistics.median(peaks)) if peaks else 0.0,
        "max_peak_ctx": max(peaks) if peaks else 0,
        "sessions_gt_300k": sum(1 for p in peaks if p > 300_000),
        "sessions_gt_400k": sum(1 for p in peaks if p > 400_000),
        "same_model_new_in_per_call": (same_new_in / same_calls) if same_calls else 0.0,
        "same_model_bust_pct": (same_busts / same_calls * 100.0) if same_calls else 0.0,
        "switch_calls": sw_calls,
        "switch_new_in_per_call": (sw_new_in / sw_calls) if sw_calls else 0.0,
        "switch_bust_pct": (sw_busts / sw_calls * 100.0) if sw_calls else 0.0,
        "guardian_yellow": sum(s["guardian_yellow"] for s in sessions),
        "guardian_red": sum(s["guardian_red"] for s in sessions),
        "compacts": sum(s["compacts"] for s in sessions),
        "top_models": top_models,
    }


def group_by_period(sessions: list[dict[str, Any]], period: str) -> list[dict[str, Any]]:
    """Group sessions into sorted daily (YYYY-MM-DD) or weekly (YYYY-Www) buckets."""
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in sessions:
        ts = s["first_ts"]
        if period == "weekly":
            iso = ts.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        else:
            key = ts.strftime("%Y-%m-%d")
        buckets[key].append(s)

    rows: list[dict[str, Any]] = []
    for key in sorted(buckets):
        items = buckets[key]
        turns = sum(s["user_turns"] for s in items)
        calls = sum(s["llm_calls"] for s in items)
        new_in = sum(s["in_tok"] for s in items)
        cache_read = sum(s["cache_tok"] for s in items)
        total_in = new_in + cache_read
        output = sum(s["out_tok"] for s in items)
        rows.append(
            {
                "period": key,
                "sessions": len(items),
                "user_turns": turns,
                "llm_calls": calls,
                "new_in": new_in,
                "cache_read": cache_read,
                "total_in": total_in,
                "output": output,
                "total_in_per_turn": (total_in / turns) if turns else 0.0,
                "out_per_turn": (output / turns) if turns else 0.0,
                "max_peak_ctx": max(s["peak_ctx"] for s in items),
                "compacts": sum(s["compacts"] for s in items),
            }
        )
    return rows


def _pct_delta(before_val: float, after_val: float) -> float | None:
    if before_val == 0:
        return None
    return (after_val - before_val) / before_val * 100.0


def _fmt_delta(delta: float | None) -> str:
    if delta is None:
        return "n/a"
    return f"{delta:+.1f}%"


def _render_period_table(rows: list[dict[str, Any]], period: str) -> str:
    label = "Date" if period == "daily" else "Week"
    header = (
        f"{label:<10} {'Sess':>5} {'Turns':>6} {'Calls':>6} "
        f"{'NewIn':>8} {'Cache':>8} {'Out':>8} {'In/Turn':>8} {'MaxPeak':>8} {'Cmp':>4}"
    )
    lines = [header, "-" * len(header)]
    for r in rows:
        lines.append(
            f"{r['period']:<10} {r['sessions']:>5} {r['user_turns']:>6} {r['llm_calls']:>6} "
            f"{format_tokens(r['new_in']):>8} {format_tokens(r['cache_read']):>8} "
            f"{format_tokens(r['output']):>8} {format_tokens(r['total_in_per_turn']):>8} "
            f"{format_tokens(r['max_peak_ctx']):>8} {r['compacts']:>4}"
        )
    return "\n".join(lines)


def _render_summary(summary: dict[str, Any]) -> str:
    n = summary["sessions"]
    gt300_pct = (summary["sessions_gt_300k"] / n * 100.0) if n else 0.0
    gt400_pct = (summary["sessions_gt_400k"] / n * 100.0) if n else 0.0
    models_str = ", ".join(
        f"{m} ({pct:.0f}%)" for m, _, pct in summary["top_models"]
    ) or "none"

    lines = [
        "=== Summary ===",
        (
            f"Sessions: {n} | Active days: {summary['active_days']} | "
            f"Turns: {summary['user_turns']} ({summary['turns_per_day']:.1f}/d) | "
            f"Calls: {summary['llm_calls']} ({summary['calls_per_day']:.0f}/d)"
        ),
        (
            f"Tokens:   NewIn={format_tokens(summary['new_in'])} | "
            f"Cache={format_tokens(summary['cache_read'])} | "
            f"TotalIn={format_tokens(summary['total_in'])} | "
            f"Out={format_tokens(summary['output'])} | "
            f"CacheHit={summary['cache_hit_pct']:.1f}%"
        ),
        (
            f"Per Turn: TotalIn={format_tokens(summary['total_in_per_turn'])} | "
            f"NewIn={format_tokens(summary['new_in_per_turn'])} | "
            f"Out={format_tokens(summary['output_per_turn'])} | "
            f"EffProxy={format_tokens(summary['eff_proxy_per_turn'])}"
        ),
        (
            f"Per Day:  TotalIn={format_tokens(summary['total_in_per_day'])}/d | "
            f"SameModel NewIn/Call={format_tokens(summary['same_model_new_in_per_call'])} "
            f"(bust {summary['same_model_bust_pct']:.1f}%) | "
            f"ModelSwitch={summary['switch_calls']} (bust {summary['switch_bust_pct']:.1f}%)"
        ),
        (
            f"Context:  MedianPeak={format_tokens(summary['median_peak_ctx'])} | "
            f"MaxPeak={format_tokens(summary['max_peak_ctx'])} | "
            f">300k={summary['sessions_gt_300k']} ({gt300_pct:.1f}%) | "
            f">400k={summary['sessions_gt_400k']} ({gt400_pct:.1f}%)"
        ),
        (
            f"Guardian: Yellow={summary['guardian_yellow']} | "
            f"Red={summary['guardian_red']} | /compact={summary['compacts']}"
        ),
        f"Models:   {models_str}",
    ]
    return "\n".join(lines)


def _render_comparison(cutoff: datetime, before: dict[str, Any], after: dict[str, Any]) -> str:
    lines = [
        f"=== Before vs After ({cutoff.strftime('%Y-%m-%d %H:%M %Z')}) ===",
        f"{'Metric':<28} {'Before':>12} {'After':>12} {'Delta':>10}",
        "-" * 66,
    ]
    metrics = [
        ("Sessions", str(before["sessions"]), str(after["sessions"]), _pct_delta(before["sessions"], after["sessions"])),
        ("Turns / day", f"{before['turns_per_day']:.1f}", f"{after['turns_per_day']:.1f}", _pct_delta(before["turns_per_day"], after["turns_per_day"])),
        ("TotalIn / turn", format_tokens(before["total_in_per_turn"]), format_tokens(after["total_in_per_turn"]), _pct_delta(before["total_in_per_turn"], after["total_in_per_turn"])),
        ("NewIn / turn", format_tokens(before["new_in_per_turn"]), format_tokens(after["new_in_per_turn"]), _pct_delta(before["new_in_per_turn"], after["new_in_per_turn"])),
        ("Output / turn", format_tokens(before["output_per_turn"]), format_tokens(after["output_per_turn"]), _pct_delta(before["output_per_turn"], after["output_per_turn"])),
        ("EffProxy / turn", format_tokens(before["eff_proxy_per_turn"]), format_tokens(after["eff_proxy_per_turn"]), _pct_delta(before["eff_proxy_per_turn"], after["eff_proxy_per_turn"])),
        ("SameModel NewIn / call", format_tokens(before["same_model_new_in_per_call"]), format_tokens(after["same_model_new_in_per_call"]), _pct_delta(before["same_model_new_in_per_call"], after["same_model_new_in_per_call"])),
        ("TotalIn / day", format_tokens(before["total_in_per_day"]), format_tokens(after["total_in_per_day"]), _pct_delta(before["total_in_per_day"], after["total_in_per_day"])),
        ("CacheHit %", f"{before['cache_hit_pct']:.1f}%", f"{after['cache_hit_pct']:.1f}%", _pct_delta(before["cache_hit_pct"], after["cache_hit_pct"])),
        ("MaxPeakCtx", format_tokens(before["max_peak_ctx"]), format_tokens(after["max_peak_ctx"]), _pct_delta(before["max_peak_ctx"], after["max_peak_ctx"])),
        ("Sessions >400k", str(before["sessions_gt_400k"]), str(after["sessions_gt_400k"]), _pct_delta(before["sessions_gt_400k"], after["sessions_gt_400k"])),
        ("/compact count", str(before["compacts"]), str(after["compacts"]), _pct_delta(before["compacts"], after["compacts"])),
    ]
    for name, b_str, a_str, d_val in metrics:
        lines.append(f"{name:<28} {b_str:>12} {a_str:>12} {_fmt_delta(d_val):>10}")
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Monitor Antigravity (CLI & IDE) token usage, cache hits, and compaction impact."
    )
    parser.add_argument(
        "--period",
        choices=("daily", "weekly"),
        default="daily",
        help="Grouping period for the breakdown table (default: daily).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Lookback window in days (0 = all history; default: 14 for daily, 0 for weekly/since/compare).",
    )
    parser.add_argument(
        "--since",
        type=str,
        default=None,
        help="Only include sessions starting at or after YYYY-MM-DD[THH:MM] (local time).",
    )
    parser.add_argument(
        "--compare",
        type=str,
        default=None,
        help="Split sessions at YYYY-MM-DD[THH:MM] and compare Before vs After.",
    )
    parser.add_argument(
        "--env",
        choices=("all", "cli", "ide"),
        default="all",
        help="Transcript source filter (default: all).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON.",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=None,
        help="Override home directory containing .gemini (default: current user home).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.days is not None and args.days < 0:
        raise SystemExit("--days must be >= 0.")

    since_dt = parse_datetime_arg(args.since) if args.since else None
    compare_dt = parse_datetime_arg(args.compare) if args.compare else None

    if args.days is not None:
        effective_days = args.days
    elif since_dt is not None or compare_dt is not None or args.period == "weekly":
        effective_days = 0
    else:
        effective_days = 14

    home_dir = (args.home or Path.home()).expanduser()
    sessions = load_sessions(home_dir, env_filter=args.env)

    if effective_days > 0:
        now_local = datetime.now().astimezone()
        cutoff_days = (now_local - timedelta(days=effective_days - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        sessions = [s for s in sessions if s["first_ts"] >= cutoff_days]

    if since_dt is not None:
        sessions = [s for s in sessions if s["first_ts"] >= since_dt]

    summary = summarize_sessions(sessions)
    periods = group_by_period(sessions, args.period)

    comparison: dict[str, Any] | None = None
    if compare_dt is not None:
        before_sessions = [s for s in sessions if s["first_ts"] < compare_dt]
        after_sessions = [s for s in sessions if s["first_ts"] >= compare_dt]
        before_sum = summarize_sessions(before_sessions)
        after_sum = summarize_sessions(after_sessions)
        comparison = {
            "cutoff": compare_dt.isoformat(),
            "before": before_sum,
            "after": after_sum,
            "deltas_pct": {
                "total_in_per_turn": _pct_delta(before_sum["total_in_per_turn"], after_sum["total_in_per_turn"]),
                "new_in_per_turn": _pct_delta(before_sum["new_in_per_turn"], after_sum["new_in_per_turn"]),
                "output_per_turn": _pct_delta(before_sum["output_per_turn"], after_sum["output_per_turn"]),
                "eff_proxy_per_turn": _pct_delta(before_sum["eff_proxy_per_turn"], after_sum["eff_proxy_per_turn"]),
                "same_model_new_in_per_call": _pct_delta(
                    before_sum["same_model_new_in_per_call"], after_sum["same_model_new_in_per_call"]
                ),
                "total_in_per_day": _pct_delta(before_sum["total_in_per_day"], after_sum["total_in_per_day"]),
            },
        }

    if args.json:
        payload: dict[str, Any] = {
            "filters": {
                "env": args.env,
                "period": args.period,
                "days": effective_days,
                "since": since_dt.isoformat() if since_dt else None,
            },
            "summary": summary,
            "periods": periods,
        }
        if comparison is not None:
            payload["comparison"] = comparison
        print(json.dumps(payload, indent=2))
        return 0

    if not sessions:
        print("No matching Antigravity transcripts with token metrics found.")
        return 0

    print(_render_period_table(periods, args.period))
    print()
    print(_render_summary(summary))
    if comparison is not None:
        print()
        print(_render_comparison(compare_dt, comparison["before"], comparison["after"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
