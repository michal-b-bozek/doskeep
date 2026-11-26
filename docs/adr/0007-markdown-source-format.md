# 7. Markdown source format

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

People review changes as raw source in diffs, often on a phone.
The layout of the source decides how readable those diffs are and how much of a paragraph a small edit marks as changed.

Checked on 2026-11-26 with rumdl 0.3.5 (MIT licence): rumdl, a Markdown linter based on markdownlint's rules, checks Markdown for one sentence per line and reformats it to match.
It is still at 0.x, so a new release may format files differently.

doskeep follows [CECH](https://github.com/TrialAndTemper/cech) ADR 7 here.

## Decision

1. **Scope.**
   The rule covers the body of every tracked Markdown file: the README and contributing guide, the agent instructions, the guides and reference pages, the ADRs and the change folders.
   YAML frontmatter, text copied word for word from upstream, and `CHANGELOG.md`, which is generated from the commits at each release, are outside it.
2. **One sentence per line.**
   A sentence is never broken across lines.
   A sentence that is too long is shortened by rewriting it, not by wrapping it.
3. **rumdl checks and fixes it**, set to sentence-per-line reflow with no line-length limit.
   Its lint and its format check are gates ([ADR 5](0005-gates-and-tool-pins.md)).

## Consequences

- Diffs show whole changed sentences, and nothing else.
- Line lengths vary; sentences with several links run long, and soft-wrap on a narrow screen.
- One more check tool to pin and upgrade.
- If rumdl goes a year without a release, or splits sentences wrongly in a way its configuration cannot fix, a new ADR chooses another tool for the same rule.

## Options considered

- **Wrap at a fixed width:** folds into odd fragments on narrow screens, and a one-word edit reflows the whole paragraph.
- **One line per paragraph:** hard to read in an editor, and every diff is as large as the paragraph.
- **Sentences plus breaks at clauses:** brings back the short fragments, and where to break is a matter of taste.
- **A reflow script of doskeep's own:** code doskeep would have to maintain for something a tool already does.
- **Prettier with a sentence-per-line markdownlint rule:** two tools and a Node toolchain for the same result.
