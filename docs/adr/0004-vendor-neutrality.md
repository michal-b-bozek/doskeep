# 4. Vendor neutrality

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

doskeep is public, and anyone may package games with it, contribute to it, or build on it.
If the tree holds one private organisation's names, hosts or products, it is no longer neutral and may leak private details.
A leak in public git history is hard to undo.
doskeep follows [CECH](https://github.com/TrialAndTemper/cech), a public standard for vendor-neutral repositories, here.

## Decision

1. **No content specific to a private organisation** in tracked files or in git metadata (commit messages, branch and tag names, release notes).
   This means its internal names, hosts, emails, products, ids, private tracker keys, and quotes from private sources.
   - Allowed: author, `Signed-off-by:` and co-author identities, the maintainer named in doskeep's own packages, credits allowed by [ADR 3](0003-licence-and-contributions.md), and doskeep's own `#N` issue references.
2. **Examples use invented data:** `example.com`, `*.example`, `*.test`, the company `acme`.
   A document about a public product, such as DOSBox Staging or a distribution, may name it.
3. **Review checks it,** commit messages included, before a change merges.
4. **The secrets scan is a gate.**
   gitleaks checks the history in every run of the gates, since a leaked secret is the worst case of a leak.

## Consequences

- Nothing in the gates knows which names are private, so review is what catches them.

## Options considered

- **A term check with a public list in git:** the list would itself publish the names it guards.
- **Hashed private terms in git:** short terms are easy to guess; extra machinery for little secrecy.
- **A private term list in a CI secret:** pull requests from forks never receive it, and the machinery outweighs what a project with one maintainer gains.
