"""Compare local-model window settings without starting the API server."""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.analysis.llm import InvalidModelOutput, analyze_window
from app.analysis.pairs import candidate_pairs
from app.analysis.prompts import render_pair_messages
from app.analysis.rules import analyze
from app.analysis.windows import build_windows
from app.config import Settings
from app.parsers.docx import parse_docx
from app.providers.base import ProviderError
from app.providers.ollama import OllamaProvider

# Model-only target IDs from docs/CampusBook-SRS-answer-key.md.
TARGET_BLOCKS = ("E-022", "E-026")


def parse_configs(value: str) -> list[tuple[int, int]]:
    try:
        configs = [tuple(map(int, item.split(":"))) for item in value.split(",")]
        if not configs or any(len(pair) != 2 or min(pair) <= 0 for pair in configs):
            raise ValueError
        return configs
    except ValueError as exc:
        raise argparse.ArgumentTypeError("configs must look like 1000:3,1500:4") from exc


def classify_findings(findings: list[dict], rule_findings: list) -> tuple[list[dict], int]:
    def identity(f):
        if isinstance(f, dict):
            return f["location"]["excerpt_id"], f["category"]
        location = f.location
        excerpt_id = location["excerpt_id"] if isinstance(location, dict) else location.excerpt_id
        return excerpt_id, f.category

    rules = {identity(f) for f in rule_findings}
    novel = [f for f in findings if (f["location"]["excerpt_id"], f["category"]) not in rules]
    return novel, len(findings) - len(novel)


def rank_results(results: list[dict]) -> list[dict]:
    return sorted(results, key=lambda row: (-row["targets_hit"], -row["novel_findings"], row["seconds"]))


def target_hit_map(cited_ids: set[str]) -> dict[str, bool]:
    return {target: target in cited_ids for target in TARGET_BLOCKS}


def write_results(results: list[dict], output_dir: Path = BACKEND / "tools" / "out") -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"tune-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return path


def run(args, provider=None) -> list[dict]:
    started = time.monotonic()
    deadline = started + args.timeout_s
    raw = Path(args.doc or BACKEND / "tests" / "fixtures" / "CampusBook-SRS-sample.docx").read_bytes()
    base = Settings.from_env()
    doc = parse_docx(raw, base.max_text_chars)
    model = args.model or base.model
    provider = provider or OllamaProvider(replace(base, model=model))
    try:
        installed = provider.list_models()
    except Exception as exc:
        raise ConnectionError("Ollama is unreachable; start Ollama and retry.") from exc
    if model not in installed:
        raise ConnectionError(f"Ollama model '{model}' is not installed.")
    rule_findings = analyze(doc).findings
    results = []
    try:
        for window_chars, max_findings in args.configs:
            if time.monotonic() >= deadline:
                break
            windows, _ = build_windows(doc, limit=window_chars)
            cache: dict = {}
            found, dropped, failed = [], 0, 0
            interrupted = False
            for window in windows:
                if time.monotonic() >= deadline:
                    break
                if hasattr(provider, "timeout"):
                    remaining = max(0.1, deadline - time.monotonic())
                    provider.timeout = httpx.Timeout(connect=min(base.connect_timeout, remaining), read=min(base.read_timeout, remaining), write=min(base.read_timeout, remaining), pool=min(base.connect_timeout, remaining))
                try:
                    output, invalid = analyze_window(provider, doc, window, model, cache, lambda: False, window_chars, max_findings, base.num_predict)
                    found.extend(output)
                    dropped += invalid
                except InvalidModelOutput:
                    failed += 1
                except KeyboardInterrupt:
                    print("Interrupted; summarizing collected results.")
                    interrupted = True
                    break
                except Exception:
                    failed += 1
                    raise
            pairs = []
            if args.pairs and time.monotonic() < deadline:
                for a, b in candidate_pairs(doc):
                    if time.monotonic() >= deadline:
                        break
                    if hasattr(provider, "timeout"):
                        remaining = max(0.1, deadline - time.monotonic())
                        provider.timeout = httpx.Timeout(connect=min(base.connect_timeout, remaining), read=min(base.read_timeout, remaining), write=min(base.read_timeout, remaining), pool=min(base.connect_timeout, remaining))
                    call_start = time.monotonic()
                    try:
                        result = provider.chat_json(render_pair_messages(a.text, b.text), {"type": "object", "properties": {"conflict": {"type": "boolean"}, "reason": {"type": "string"}}, "required": ["conflict", "reason"], "additionalProperties": False}, {"num_ctx": 4096, "num_predict": 100, "temperature": 0})
                    except KeyboardInterrupt:
                        print("Interrupted; summarizing collected results.")
                        interrupted = True
                        break
                    elapsed = round(time.monotonic() - call_start, 2)
                    pairs.append({"excerpt_ids": [a.id, b.id], "conflict": bool(result.get("conflict")), "seconds": elapsed})
            novel, duplicates = classify_findings(found, rule_findings)
            cited = {f["location"]["excerpt_id"] for f in found}
            target_hits = target_hit_map(cited)
            row = {"config": f"{window_chars}:{max_findings}", "window_chars": window_chars, "max_findings": max_findings, "windows": len(windows), "seconds": round(time.monotonic() - started, 2), "model_findings": len(found), "dropped_invalid": dropped, "windows_failed": failed, "distinct_blocks_cited": len(cited), "rule_duplicates": duplicates, "novel_findings": len(novel), "novel_ids": [f["location"]["excerpt_id"] for f in novel], "target_hits": target_hits, "targets_hit": sum(target_hits.values()), "pairs": pairs}
            if args.show_titles:
                row["novel_titles"] = [{"excerpt_id": f["location"]["excerpt_id"], "category": f["category"], "severity": f["severity"], "title": f["title"]} for f in novel]
            results.append(row)
            print(f"{row['config']} windows={row['windows']} seconds={row['seconds']} model_findings={row['model_findings']} dropped_invalid={dropped} windows_failed={failed} blocks={row['distinct_blocks_cited']} rule_duplicates={duplicates} novel={row['novel_findings']} novel_ids={row['novel_ids']} targets={row['target_hits']}")
            for pair in pairs:
                print(f"pair {pair['excerpt_ids'][0]} {pair['excerpt_ids'][1]} conflict={pair['conflict']} seconds={pair['seconds']}")
            if args.show_titles:
                for finding in row["novel_titles"]:
                    print(f"{finding['excerpt_id']} {finding['category']} {finding['severity']} {finding['title']}")
            if interrupted:
                break
    except KeyboardInterrupt:
        print("Interrupted; writing collected results.")
    path = write_results(results)
    print(f"Results: {path}")
    print("Ranking: " + ", ".join(row["config"] for row in rank_results(results)))
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc")
    parser.add_argument("--model")
    parser.add_argument("--configs", type=parse_configs, default=parse_configs("1000:3,1000:5,1500:4,2800:5"))
    parser.add_argument("--pairs", action="store_true")
    parser.add_argument("--show-titles", action="store_true")
    parser.add_argument("--timeout-s", type=int, default=2400)
    args = parser.parse_args()
    try:
        run(args)
    except (ConnectionError, OSError, httpx.HTTPError, ProviderError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
