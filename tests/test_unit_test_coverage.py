"""unit-test-coverage.py.

A fake recce-ut-cover in the project's .venv stands in for the real CLI: it
records its arguments, writes the index.json it is given, and exits as told.
"""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SCRIPT = (
    Path(__file__).parent.parent
    / "plugins"
    / "recce-devloop"
    / "skills"
    / "recce-dev-review"
    / "scripts"
    / "unit-test-coverage.py"
)

NODES = "model.shop.customer_segments,model.shop.customers,model.shop.finance_revenue,unit_test.shop.customers.t"


def _fake_cli(project, *, index=None, stderr="", exit_code=0):
    bin_dir = project / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    cli = bin_dir / "recce-ut-cover"
    cli.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            import json, os, sys
            args = sys.argv[1:]
            out = args[args.index("--out") + 1]
            json.dump({{"argv": args, "out_was_empty": os.listdir(out) == []}},
                      open({str(project / "argv.json")!r}, "w"))
            index = {index!r}
            if index is not None:
                json.dump(index, open(os.path.join(out, "index.json"), "w"))
            sys.stderr.write({stderr!r})
            sys.exit({exit_code})
            """
        )
    )
    cli.chmod(0o755)


def _run(project, nodes=NODES):
    env = dict(os.environ, PATH="/usr/bin:/bin")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--nodes", nodes],
        cwd=project,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def _test(name, covered, total, findings=()):
    return {"name": name, "sides_covered": covered, "sides_total": total, "findings": list(findings)}


INDEX = {
    "models": [
        {
            "model": "customer_segments",
            "unit_tests": [
                _test(
                    "customer_segments_two_customers",
                    12,
                    15,
                    [{"state": "uncovered-reachable", "sql": "WHEN number_of_orders BETWEEN 5 AND 10 THEN 'Occasional Buyer'"}],
                )
            ],
        },
    ],
    "skipped": [
        {"scope": "unit_test", "model": "customers", "reason": "changed_since_dbt_test", "unit_test": "customers_one"},
        {"scope": "model", "model": "finance_revenue", "reason": "no_unit_tests"},
    ],
}


def test_reads_index_json_into_one_line_per_model_and_unit_test(tmp_path):
    index = json.loads(json.dumps(INDEX))
    index["models"][0]["unit_tests"][0]["findings"] += [
        {"state": "unknown", "sql": "LEFT JOIN a"},
        {"state": "unknown", "sql": "LEFT JOIN b"},
    ]
    _fake_cli(tmp_path, index=index)

    assert _run(tmp_path) == [
        "### Unit tests",
        "",
        "customer_segments: 1 unit test",
        "- customer_segments_two_customers: 12/15 sides covered, 2 not measurable by recce-ut-cover",
        "  - not covered: `WHEN number_of_orders BETWEEN 5 AND 10 THEN 'Occasional Buyer'`",
        "customers: not measured, changed since the last dbt test. Run dbt test again.",
        "finance_revenue: no unit tests",
    ]


def test_passes_only_model_names_and_a_fresh_out_dir_it_then_removes(tmp_path):
    _fake_cli(tmp_path, index=INDEX)
    _run(tmp_path)

    called = json.loads((tmp_path / "argv.json").read_text())
    argv = called["argv"]
    assert argv[argv.index("--models") + 1] == "customer_segments,customers,finance_revenue"
    assert called["out_was_empty"]
    out = argv[argv.index("--out") + 1]
    assert not Path(out).exists()
    assert not Path(out).is_relative_to(tmp_path)


def test_index_json_wins_over_exit_1(tmp_path):
    index = {"models": [], "skipped": [{"model": "finance_revenue", "reason": "no_unit_tests"}]}
    _fake_cli(tmp_path, index=index, stderr="no unit tests scored. See x.\n", exit_code=1)

    assert _run(tmp_path)[2:] == ["finance_revenue: no unit tests"]


def test_project_with_no_unit_tests_at_all(tmp_path):
    _fake_cli(tmp_path, stderr="no unit tests in /p/target/manifest.json, and no YAML declares it.\n", exit_code=1)

    assert _run(tmp_path)[2:] == ["No unit tests in this project."]


def test_other_failure_quotes_the_first_stderr_line(tmp_path):
    _fake_cli(tmp_path, stderr="\n/p/target/manifest.json lists no unit tests, but the project declares 3:\n  x\n", exit_code=1)

    assert _run(tmp_path)[2:] == [
        "Not measured: recce-ut-cover failed: /p/target/manifest.json lists no unit tests, but the project declares 3:"
    ]


def test_cli_not_installed(tmp_path):
    assert _run(tmp_path)[2:] == ["Not measured: recce-ut-cover is not installed."]


def test_no_changed_model_prints_nothing_and_does_not_run_the_cli(tmp_path):
    _fake_cli(tmp_path, index=INDEX)

    assert _run(tmp_path, nodes="seed.shop.raw,unit_test.shop.customers.t") == []
    assert not (tmp_path / "argv.json").exists()


def test_added_model_from_the_session_node_list_gets_a_line(tmp_path):
    # The shape a Cloud session returns for "state:modified state:new".
    nodes = ",".join(
        [
            "model.shop.customer_segments",
            "source.shop.data.raw_orders",
            "model.shop.finance_revenue",
            "source.shop.data.raw_payments",
            "model.shop.customers",
        ]
    )
    _fake_cli(tmp_path, index=INDEX)

    lines = _run(tmp_path, nodes=nodes)

    argv = json.loads((tmp_path / "argv.json").read_text())["argv"]
    assert argv[argv.index("--models") + 1] == "customer_segments,finance_revenue,customers"
    assert "finance_revenue: no unit tests" in lines
