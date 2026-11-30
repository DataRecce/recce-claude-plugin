---
name: recce-pr-prep
description: >
  Prepare the Recce part of a pull request. Prints this branch's review
  findings and what the developer decided about each one, as a markdown
  table to paste into the PR description. Triggers when: user is
  opening or creating a PR, is about to commit and push for a PR, asks to
  bring the Recce findings into the PR, asks what was decided about the
  findings, or asks for the findings table. Prints that table, and
  offers the hidden tag that links this branch's Recce Cloud dev session
  to the PR. It does not write the PR description, does not open or edit
  a PR, and reviews nothing. To run a review, use /recce-dev-review.
---

# /recce-pr-prep — bring the review findings into your PR description

This is the PR-preparation step. A review has already run on this branch and you answered it round by round. This skill prints what you decided, as markdown you paste into the PR description.

**It prints the decisions and leaves out the fixes.** A fix is in the diff, and the reviewer sees it there. A decision is not in the diff. It is your judgment, the reviewer may disagree with it, and that makes it the part worth writing down.

**This step records what you decided. It gathers no new information about the code or the data.** The findings record and the dev session that `/recce-dev-review` saved are its only inputs. It runs Step 1's one command, and Step 3 reads the suggested actions on that dev session. It does not read the models, run a query, check what a file says now, or call out to anything else. To have the code looked at, use `/recce-dev-review`.

**In particular, do not compare what you said against what the code currently says.** Listing which of the described fixes are or are not in the working tree is a check on the code, so it is outside this step even though it looks useful. If the code disagrees with a decision, a review finds that; this table does not.

---

## Step 1: Print the table

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/recce-dev-review/scripts/findings.py pr-table
```

Its output is finished markdown, except a last `DEV_SESSION_TAG=` line, which Step 2 handles. Print everything above that line unchanged: do not add a row, do not drop one, do not reword a cell, do not sort it differently, and do not add a column. Every row was decided in front of you during a review round, and the script reads it back from the record — so one record gives one table, and no part of it is written from memory of the conversation.

**On exit 2** the script prints one `ERROR=` line and there is no table. Say one line. If the output has a `DEV_SESSION_TAG=` line:

> No findings yet, but this branch has a dev session.

If it does not:

> There is no findings record for this branch, so there is nothing to write up. Run `/recce-dev-review` first.

Then go to Step 2.

---

## Step 2: Offer the dev session tag

**Only when the output ends with a `DEV_SESSION_TAG=` line.** No such line means there is no Cloud dev session for this branch: ask nothing, and never write a tag yourself.

Show the text after `DEV_SESSION_TAG=` in a code block, character for character, and ask:

> This hidden line lets Recce Cloud link this branch's dev session to the PR. It must be in the PR description when the PR is created, because CI reads the description only then. Add it to the PR description?

Then do Step 3, and end your turn after it. Write no PR description before the user answers.

This skill runs no PR command, before or after the answer. It does not push, and it does not open, create, or edit a PR.

- **Yes**: a PR description that is written in this conversation, by you or by another skill, contains the line unchanged. If no description is written here, tell the user to paste the line in themselves.
- **No**: leave the line out of everything you write.

---

## Step 3: Choose the suggested actions for the PR

**Only when the output ends with a `DEV_SESSION_TAG=` line.** A suggested action is work a Recce check cannot do, which `/recce-dev-review` created on the dev session. Recce Cloud carries every action on the dev session to the PR, so the developer chooses which ones stay.

The session ID is the UUID after `RECCE_CLOUD_DEV_SESSION: ` in that line. Attach the Recce MCP server to it, and check it. Call `set_backend` alone, in its own message, and wait for its result before the next call:

> `mcp__plugin_recce-devloop_recce__set_backend(mode="cloud", session_id="<SESSION_ID>")`
> `mcp__plugin_recce-devloop_recce__get_server_info()` → require `mode=cloud` and this `session_id`
> `mcp__plugin_recce-devloop_recce__list_suggested_actions()`

These may be deferred tools that are not loaded yet. Then load each one with `ToolSearch` (`select:<tool name>`) before its first call. The suggested-action tools appear only after `set_backend` returns, so run this `ToolSearch` after that call. A `ToolSearch` that ran before `set_backend` does not count.

**When the tool is not found, retry once.** If a suggested-action call returns `No such tool available`, or `ToolSearch` returns `No matching deferred tools found`, do this:

1. Call `mcp__plugin_recce-devloop_recce__set_backend(mode="cloud", session_id="<SESSION_ID>")` again, alone in its own message, and wait for its result.
2. Call `mcp__plugin_recce-devloop_recce__get_server_info` and require `mode=cloud` and this `SESSION_ID`.
3. Run `ToolSearch` once for the tool.
4. Call the tool once more.

Retry once, never more. Only when the tool is still not found, take the "no such tool" path below.

- **No such tool, even after the retry** — this `recce` has no suggested actions. Say nothing about them.
- **A call fails, or the server reports another session** — say one line: "Could not read the suggested actions on the dev session: {the error}." Change no action.
- **The list is empty** — say nothing about suggested actions. No "no actions" line.
- **It holds one or more** — show every action, done and open, each with its state, title and description, and ask once:

  > These suggested actions are on your dev session. Recce Cloud carries them to the PR.
  >
  > - **Done:** Add a unique test on `invoices.invoice_id`
  >   invoices.invoice_id has 12 repeated values after this change, and no test catches it.
  > - **Open:** Ask the billing team whether duplicate invoice ids are expected
  >   Two invoices can now share one invoice_id.
  >
  > Which of these should go to the PR? I will delete the others from the dev session.

**Change nothing on the session before the developer answers.**

Then delete each action the developer did not pick, with their reason when they gave one, otherwise "Not picked for the PR". The MCP server can restart between turns, so first attach the session again as above, with `set_backend` alone, then `get_server_info`, and take each `id` from a new `list_suggested_actions`:

> `mcp__plugin_recce-devloop_recce__delete_suggested_action(action_id="<id>", reason="<reason>")`

Keep every action they picked, and do not mark any done or open. When the answer does not say which actions go to the PR, delete nothing. After each delete, save its title, so a later review does not create it again:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/recce-dev-review/scripts/findings.py deleted-action <<'ACTION'
<title> | <description>
ACTION
```

Show one line per action deleted: "Deleted: <title>."

---

## Step 4: Stop

The script's output is **the whole of this skill's product**. It is built from the findings record, and it is the only part of any answer that is. Anything else an answer contains came from somewhere else, was not checked against the record, and carries none of this skill's guarantees.

**A finding under `Not decided` stays there.** Nobody said anything about it during the review, and silence is not acceptance. Do not write a decision for it now: this step has not looked at the code, so it has nothing to decide from. To settle it, run `/recce-dev-review` and answer it there.

Separately from gathering nothing, this step also **changes** nothing on its own. The one exception is Step 3, which deletes the actions the developer did not pick and saves their titles. Do not commit, do not push, do not open or edit a PR, do not write the findings, and do not run `dbt` — `dbt build` and `dbt run` write tables into the warehouse, and `dbt test` queries it. The table is markdown for you to paste; whether it becomes a PR body, a comment, or a file is your call.
