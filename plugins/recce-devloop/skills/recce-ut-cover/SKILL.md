---
name: recce-ut-cover
description: >
  Measure how much of a dbt model's logic its unit tests cover, with the
  recce-ut-cover CLI. Triggers when: the developer changed a dbt model and works
  on its unit tests, or asks which branches, CASE arms, or conditions of a model
  its unit tests do not cover yet, or how much of the model they test. Reads
  target/ only; it does not query the warehouse.
---

# recce-ut-cover: unit test coverage of a dbt model

`recce-ut-cover` scores each dbt unit test (dbt 1.8+) by the parts of its model's SQL the test's `given:` rows run: each side of a `CASE` arm, `WHERE`, `JOIN`, and similar conditions. It reads `target/manifest.json` and the compiled unit test SQL under `target/compiled/`. It sends nothing anywhere.

## Find the CLI

It is normally in the project's virtualenv, which this shell has not activated. Resolve it from the dbt project root:

```bash
bash -c '. ${CLAUDE_PLUGIN_ROOT}/skills/recce-dev-review/scripts/_resolve-bin.sh && resolve_bin recce-ut-cover'
```

It prints the path, or nothing when the CLI is not installed. Then tell the developer it is not installed, and that `pip install recce-ut-cover` in the project venv adds it. Do not install it yourself.

## Run it

The scores are only as new as the last `dbt test --select test_type:unit`, which writes the compiled unit test SQL. Run, with the path you resolved:

```bash
"<path>" --project . --models <model>[,<model>...]
```

- `--models` names the models to score. Use it when you know which model the developer works on.
- Without `--models`, it scores the models that changed against `--base <branch>` (default `main`), uncommitted changes included. Pass `--base` when the project's default branch is not `main`.
- `--out <dir>` sets where the reports go. The default is `coverage/` in the project.

Exit codes: `0` when at least one unit test was scored. `1` when nothing was scored, and also when there is no manifest, the manifest has no unit tests, or a git command failed. `2` for a bad argument. On exit 1, check whether `<out>/index.json` was written in this run: when it was, read it; when it was not, show the developer the first line of stderr.

## Read `<out>/index.json`

Report only what this file says. Do not compute a number it does not hold.

- `models[]`: one entry per model with a scored unit test: `model` and `unit_tests[]`.
- Each unit test: `name`, `sides_covered` / `sides_total` (its score; there is no score per model), `status` (`ok`, `warning`, `unmeasurable`, or `error`), and `findings[]`.
- Each finding: `state`, `sql` (the condition), `start_line`, and `branch_detail.suggested_test_row` when there is one.
  - `uncovered-reachable` is a test gap: no `given:` row reaches that side. List each one by its `sql`, with the suggested row when present.
  - `unknown` is a limit of the tool, not a gap in the test. Give how many there are, as one number.
- `skipped[]`: what was not scored, each with `model`, `reason`, and `detail`:
  - `no_unit_tests`: the model has no unit tests.
  - `no_compiled_unit_test_sql` or `changed_since_dbt_test`: the compiled unit test SQL is missing or older than a file it depends on. The fix is `dbt test --select test_type:unit`. Say so; run it only if the developer asks.
  - `engine_error`: the tool could not read the SQL. Quote `detail`.

Each scored unit test also has a `report.html` under `<out>/<model>/<unit test>/`, which shows the SQL with each side marked.
