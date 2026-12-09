#!/usr/bin/env python3
"""unit-test-coverage.py -- The `### Unit tests` section of a /recce-dev-review summary.

Runs recce-ut-cover on the changed models and prints the section, ready to
show.

Args:    --nodes ID[,ID...]  the node IDs select_nodes returned for
                             "state:modified state:new"; only `model.`
                             IDs are used
         [--project DIR]     (default: .)
Stdout:  the section, or nothing when no node is a model.
Exit:    0 always.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

RESOLVE_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_resolve-bin.sh")
HEADING = "### Unit tests"

SKIP_TEXT = {
    "changed_since_dbt_test": "not measured, changed since the last dbt test. Run dbt test again.",
    "no_compiled_unit_test_sql": "not measured, its unit tests are not compiled. Run dbt test again.",
}


def resolve_cli(project: str) -> str | None:
    result = subprocess.run(
        ["bash", "-c", '. "$1" && resolve_bin recce-ut-cover', "_", RESOLVE_BIN],
        cwd=project,
        capture_output=True,
        text=True,
    )
    path = result.stdout.strip()
    return path if result.returncode == 0 and path else None


def skip_text(skip: dict) -> str:
    reason = skip.get("reason") or ""
    if reason in SKIP_TEXT:
        return SKIP_TEXT[reason]
    if reason == "engine_error":
        return f"not measured, recce-ut-cover could not read its SQL: {skip.get('detail', '')}"
    return f"not measured: {reason}"


def test_line(test: dict) -> list[str]:
    line = f"- {test['name']}: {test['sides_covered']}/{test['sides_total']} sides covered"
    findings = test.get("findings") or []
    unknown = sum(1 for f in findings if f.get("state") == "unknown")
    if unknown:
        line += f", {unknown} not measurable by recce-ut-cover"
    lines = [line]
    for finding in findings:
        if finding.get("state") == "uncovered-reachable":
            lines.append(f"  - not covered: `{finding.get('sql', '')}`")
    return lines


def render(index: dict, models: list[str]) -> list[str]:
    scored = {m["model"]: m.get("unit_tests") or [] for m in index.get("models") or []}
    skipped: dict[str, list[dict]] = {}
    for skip in index.get("skipped") or []:
        skipped.setdefault(skip.get("model", ""), []).append(skip)

    order = models + sorted((set(scored) | set(skipped)) - set(models))
    lines = []
    for model in order:
        tests, skips = scored.get(model, []), skipped.get(model, [])
        if not tests and not skips:
            continue
        if any(s.get("reason") == "no_unit_tests" for s in skips):
            lines.append(f"{model}: no unit tests")
            continue
        if not tests:
            reasons = list(dict.fromkeys(skip_text(s) for s in skips))
            lines.append(f"{model}: " + " ".join(reasons))
            continue
        count = len(tests) + len(skips)
        lines.append(f"{model}: {count} unit test{'s' if count != 1 else ''}")
        for test in tests:
            lines.extend(test_line(test))
        for skip in skips:
            lines.append(f"- {skip.get('unit_test', '')}: {skip_text(skip)}")
    return lines


def section(project: str, models: list[str]) -> list[str]:
    cli = resolve_cli(project)
    if not cli:
        return ["Not measured: recce-ut-cover is not installed."]

    # A fresh directory each run: an index.json left by an earlier run would
    # be read as this run's result when this one writes none.
    out = tempfile.mkdtemp(prefix="recce-ut-cover.")
    try:
        try:
            result = subprocess.run(
                [cli, "--project", project, "--models", ",".join(models), "--out", out],
                capture_output=True,
                text=True,
                timeout=600,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [f"Not measured: recce-ut-cover failed: {exc}"]

        index_path = os.path.join(out, "index.json")
        if os.path.isfile(index_path):
            try:
                with open(index_path, encoding="utf-8") as fh:
                    return render(json.load(fh), models)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                return [f"Not measured: recce-ut-cover failed: unreadable index.json, {exc}"]

        stderr = [line.strip() for line in result.stderr.splitlines() if line.strip()]
        if stderr and stderr[0].startswith("no unit tests in"):
            return ["No unit tests in this project."]
        first = stderr[0] if stderr else f"exit {result.returncode}"
        return [f"Not measured: recce-ut-cover failed: {first}"]
    finally:
        shutil.rmtree(out, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", required=True)
    ap.add_argument("--project", default=".")
    args = ap.parse_args()

    models = []
    for node in args.nodes.split(","):
        parts = node.strip().split(".")
        if len(parts) >= 3 and parts[0] == "model" and parts[2] not in models:
            models.append(parts[2])
    # recce-ut-cover reads an empty --models as "use git change detection",
    # which this review must not do.
    if not models:
        return 0

    print(HEADING)
    print()
    print("\n".join(section(os.path.abspath(args.project), models)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
