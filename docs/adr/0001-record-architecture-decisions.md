# 1. Record architecture decisions

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

A few doskeep choices are costly to undo, such as package names, installed paths, the recipe format and the commands people type, and contributors need the reason behind each.
A log full of small decisions hides the ones that matter, and parallel branches clash on numbers or leave gaps.
Each record's status must say whether it is in force, and one index must list them all.
Until the first release, nothing outside the repository is built on the records' exact wording.
After that, most work fits accepted records, so two pull requests rarely add one at once.

Written into a record, contributor rules and the detail users rely on, such as recipe fields, flags and messages, hide the decision, pull review towards edge cases, and change whenever the code does.
Agents follow every line of a record as if it were a decision.

doskeep follows [CECH](https://github.com/TrialAndTemper/cech), a public standard for vendor-neutral repositories, in how it records decisions.

## Decision

1. One decision per file, `docs/adr/NNNN-short-title.md`, in a light [MADR](https://adr.github.io/madr/) form: Context, Decision, Consequences, Options considered.
2. **An ADR records a decision that is costly to reverse:** what was chosen, why, what follows, and the options rejected.
   A line belongs there only if changing it would need a new decision: an ADR names a path, command, field or setting only where the decision depends on it, and holds no task names, messages or per-item lists.
   Work that fits accepted ADRs, such as a new recipe, needs none, unless it adds repository-wide machinery, such as a command, a setting or a file format, or settles a disputed boundary.
3. A pull request writes its ADR as `accepted`; merging it is the acceptance.
   `Date` is the day it was written.
   Later statuses: `superseded by ADR N`, `deprecated`.
4. ADR numbers on `main` run from 1 with no gaps.
   A pull request numbers its ADRs right after the highest on `main`, and renumbers if another merges first.
5. Until the first release, an accepted ADR is edited in place, whatever the change; the commit says why.
   From then on, an accepted ADR is not rewritten; typos, links and wording that keeps the meaning may be fixed, and the commit says so.
   - A refinement, such as a parameter, an edge case or a rename, goes in a dated `> **Amendment (YYYY-MM-DD).**` note with its evidence, under the paragraph it changes, and the status gains `Last amended: <date>`.
   - A different option, one an earlier ADR rejected, or a removed or reversed rule needs a new ADR that supersedes the old one, with links both ways.
6. Under 800 words of prose outside code blocks, plain English.
   Past that, split a second decision into its own ADR and move a rule or detail to its home outside the ADRs; keep every rejected option.
   Cross-references use the form `[ADR N](NNNN-title.md)` and point only to earlier ADRs, except a `superseded by` status, so the log reads in order.
7. `docs/adr/README.md` lists every ADR and what it decides.
   A test checks that the index lists every ADR; review checks the numbering and the word limit.

## Consequences

- Each ADR reads in one sitting, and a change to a way of working or to an interface's detail leaves the ADRs alone.
- A branch may have to renumber its ADR before merging.
- Until the first release, an ADR shows only the current decision, and how it got there is in git history.

## Options considered

- **Decisions in pull requests only:** reasons get lost in closed threads, and clones without the host do not have them.
- **An ADR for every notable change:** the decisions get buried.
- **Append-only records from the first one on:** the groundwork would reach the first release as a stack of notes on text nothing yet relied on.
- **Reserve a number when a branch starts:** needs a shared registry, and abandoned branches leave gaps.
- **Dates instead of numbers:** long citations, and records written on the same day can still clash.
- **The pull request's number:** no clashes, but the numbers have gaps and no longer give the reading order.
- **A folder for rejected ADRs:** a rejected idea is kept as an option in the ADR that settled its question, next to the reasons it lost.
- **All detail and contributor rules in the ADRs:** each new field, message or way of working would need an amendment note.
