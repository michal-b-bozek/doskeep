# 6. Change record

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

People reading the history later need to know what changed and why.
Pull request text lives on GitHub, not in git: forks, mirrors and offline clones do not have it.
Links to pages that need a login or expire break the same way.
Squash merges fold a pull request into one commit and lose its steps; merge commits make the history hard to read and bisect.
The changelog needs commits it can sort by kind.

doskeep follows [CECH](https://github.com/TrialAndTemper/cech) ADR 6 here, without its merge queue rules.

## Decision

1. **Rebase merge only.**
   `main` takes only rebase merges, so its history stays linear, and refuses force pushes; the host enforces both.
2. **Commits are the record.**
   Anything that must last (the reason for a change, evidence, rejected options) goes in a commit message or an ADR.
   The pull request description summarises and links; it is not the only place for any of that.
   A link in a commit message points only to a public page that lasts.
3. **One logical change per commit.**
   Each commit leaves the gates passing ([ADR 5](0005-gates-and-tool-pins.md)).
   Review fixes are pushed as fixup commits aimed at the commit they fix, and folded in before merge.
4. **Messages follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/),** with a fixed set of ten types and no `style`, so the changelog can sort commits by kind.
   At each release, the changelog is generated from the commits in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) form, and never edited by hand.
5. **Every commit is signed off by its author** ([ADR 3](0003-licence-and-contributions.md)), since the DCO is the author's statement.
   That includes the release commit, which `mise run release` makes.
   A gate checks each commit's header and sign-off, and that no fixup or merge commit reaches `main`; the rest of the message rules are for reviewers.

## Consequences

- The reason for each change is in its commit.
- Authors spend some time shaping commits before merge.
- Pull request reviewers read commits, not only the final diff.
- Folding fixups in changes the commits a reviewer approved, and GitHub shows no readable diff across a force push; a reviewer who needs one runs `git range-diff`.
- A pull request with a fixup commit left in fails the gate until it is folded in.

## Options considered

- **Squash merge, message from the pull request:** one commit per pull request hides its steps, and the message is edited at merge time, outside the reviewed diff.
- **Merge commits:** keep every step, including fix-ups, and make the history non-linear.
- **Free-form messages:** nothing for the changelog to sort by.
- **A `style` type:** formatting is enforced by the gates, so a commit that only reformats is rare and fits `chore`.
- **A changelog written by hand:** it drifts from the commits it describes.
- **cocogitto's own bump commit and changelog:** the commit has no sign-off, and the changelog is not in the Keep a Changelog form.
