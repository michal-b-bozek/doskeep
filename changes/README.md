# Working material for changes

`changes/` holds the working material of each change, written by people and agents alike: specs, test plans, briefs, research and the results of quick experiments ([ADR 2](../docs/adr/0002-where-each-kind-of-text-lives.md) item 3).
It is not a changelog: release notes are written from the commits.
What doskeep does now is in [`docs/reference/`](../docs/reference/README.md) and in the code, and the reasons are in the [ADRs](../docs/adr/README.md).

## Layout

```text
changes/YYYY-MM-DD-short-title/        a change in progress
  spec.md                              its rules and test plan, or specs/ for several
  brief.md, research/, spikes/         anything else the change needs
changes/done/YYYY-MM-DD-short-title/   a finished change, kept as history
```

The date is the day the folder is created, and it stays when the folder moves.

Only `spec.md` or `specs/` has a fixed name.
Add other files and subfolders as the change needs them.

## When a change needs a folder

A change needs a folder when it adds or alters a rule that users, scripts or later changes rely on, such as a key, a flag, an exit status or a message.

- If a page in `docs/reference/` describes that behaviour, the change edits the page, and the edit is its spec.
  The folder's spec then lists the criteria with their tests and points to the page for the rule itself.
- Any other rule, such as how a gate behaves or what a command not yet built must do, is written in full in the folder's spec.

A bug fix that restores what a spec, a reference page or a test already says, and any change not listed above, needs no folder.
Add a brief, research or spike results when they help review, or help the next person or session pick the change up.

## A spec

Keep it short: someone writing by hand should not face a form.

```markdown
# <Change title>

<Goal: one to three sentences, or a link to the issue.>

## Acceptance criteria

1. <A rule that always holds, such as a format or a layout.>
   Test: `tests/unit/test_<module>.py` `test_<case>`
2. WHEN <input or event>, THEN <result>.
   Test: `tests/unit/test_<module>.py` `test_<case>`
3. IF <bad input or failure>, THEN <exit status and what it reports>.
   Test: `tests/unit/test_<module>.py` `test_<case>`
4. <See docs/reference/<page>.md#<section>, edited with the code, plus anything the page does not say.>
   Test: by hand: <how>

## Out of scope

- <What this change leaves alone on purpose.>

## Open questions

- <Each is answered before the folder moves to done/.>
```

- The goal, the criteria and their `Test:` lines are required, and the last two sections are optional.
  Until the test exists, a criterion's line is `Test: to be written`.
- Write each criterion, or the part a reference page does not say, in one of three forms:
  - a plain sentence, for a rule that always holds;
  - `WHEN …, THEN …`, for behaviour that something triggers;
  - `IF …, THEN …`, for unwanted behaviour: bad input, such as a malformed recipe, or a failure, such as a missing build tool.
- Each `IF` criterion has at least one test that gives the bad input or causes the failure.
- Where a criterion says what input is valid, an `IF` criterion says what happens to input it rejects.
- A test is named by its file and its function, and a container suite by its task and step, such as `mise run test:container`, step 13.
- Number the criteria, so commits and test comments can cite them.
- Group the criteria under subheadings, or add a section such as an example, where that helps.
- The reasons for a decision belong in its ADR or commit message.
  The steps and raw results behind its findings go in research beside the spec.
- Write a new spec from this template, not from an older spec.
- A spec in an open change that predates this template may keep its form, and link and typo fixes do not change that; specs in `done/` keep theirs.
- A task list may sit beside the spec as its own file while the change is in progress.

## From start to done

- Write the spec before or with the code, and review it like code.
- Change the folder with the code until a test, or a recorded check by hand that says how, covers every criterion.
- The pull request that finishes the change fills in the last `Test:` lines, moves the folder with `git mv` to `done/`, updates links to it in the tree, and adds the line `Implemented YYYY-MM-DD; not maintained: the code and its tests are current.` under the spec's title, dated the day that pull request is written.
- A check by hand that the done copy records says when it was made and what it found.
- A folder without a spec moves to `done/` with the pull request that finishes its change, with no `Implemented` line.
- Never edit a folder in `done/`, apart from typos and links.
  A later change starts a new folder.

## Rules for everything here

- Never commit notes that quote private or unpublished sources.
  Write their findings again in your own words ([ADR 4](../docs/adr/0004-vendor-neutrality.md)).
- Nothing outside `changes/` links here, as [ADR 2](../docs/adr/0002-where-each-kind-of-text-lives.md) item 5 says, since folders here move.
- A commit message links here only at a fixed commit, for the same reason.
