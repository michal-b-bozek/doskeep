# 12. Prefix game commands with `doskeep-`

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

Every game package installs a command, a short wrapper that runs `doskeep-run <id>`, in `/usr/bin` on Fedora and in `/usr/games` on Debian, as Debian Policy 11.11 requires.
That name is what people type, what the desktop entry runs, and a file path the package owns.
Both directories are namespaces shared with every other package on the system, and a package manager refuses to install two packages that own the same path.

Game titles are short, common words, the kind of name that collides.
Checked on 2026-11-26: on Fedora 43, `/usr/bin/dune` belongs to `ocaml-dune`, the OCaml build tool, so a game package that owned it could not be installed beside it.

The name is hard to change later: it appears in every built package, in desktop entries and man pages, in the documentation, and in the habits of everyone who has installed a game.

## Decision

1. **Each game's command is `doskeep-<id>`,** such as `doskeep-dune`, and every other file a game package owns is named or placed under `doskeep` too.
2. **The command, the man page and the desktop entry share the name,** so what a person sees in the menu is what they type.

## Consequences

- A game package can never collide with a distribution package, since every path it owns is under a name doskeep controls.
- Typing `doskeep-` and pressing Tab lists the games installed on the machine, with no separate index.
- The command is not the name people remember from DOS: `doskeep-dune`, not `DUNE`.
- Reversing this would break installed packages, every documented command line and people's habits; it needs a new ADR and a transition, not an edit.

## Options considered

- **The bare game id, `/usr/bin/dune`:** collides with `ocaml-dune` for the very first CD-ROM game doskeep packages; with common words, a collision is the normal case.
- **No command per game, only `doskeep-run <id>`:** the games would no longer be discoverable by completion, and what a person types would differ from the menu entry.
- **A shorter prefix, such as `dk-`:** saves a few keystrokes, but a short prefix is more likely to collide, and says nothing about where the command came from.
