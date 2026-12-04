# Agent operating contract

## Where am I?

The root of doskeep, a tool that turns DOS-era game media a person owns into RPM and deb packages that run the game under DOSBox Staging ([README](README.md)).
`doskeep` builds the packages; `doskeep-run` launches an installed game.

## What belongs to this layer?

The whole repository, including doskeep's own packaging.
Paths with a nearer `AGENTS.md` are routed below.
The rest are owned here, and listed in [layer-map.md](layer-map.md).
People and agents follow the same rules: [CONTRIBUTING.md](CONTRIBUTING.md) says how to work, and this file routes to it and adds what matters most to agents.

## Local boundaries

A lower `AGENTS.md` adds or narrows rules for its own paths and never weakens one from this file.

- Packages doskeep builds hold the user's game data: never commit, publish or upload one, or any game archive or disc image.
  The release workflow publishes only doskeep's own two packages.
- The version lives in four files, the version homes: `pyproject.toml`, `doskeep.spec`, `Makefile` and `debian/changelog`.
  `mise run release` updates them all, as [CONTRIBUTING.md](CONTRIBUTING.md#releases) says; never run `cog bump` directly.
  `tests/unit/test_release_metadata.py` fails when they disagree.
- doskeep never uses the network, and nothing it ships may download anything.
- Keep files, commit messages, and branch and tag names vendor-neutral: nothing specific to a private organisation, and invented examples such as `example.com`.
- Commit messages and other published text link only to public, lasting pages, never to an agent session.
- The ADRs in `docs/adr/` record decisions and their reasons.
  Read the ones a change touches before you design it, and record a new or changed decision as ADR 1 says.
- Push, open a pull request, or merge one only when a person asks.

## Routing

| Change | Destination | Rule or reference |
| --- | --- | --- |
| A new decision that is costly to reverse, also added to `docs/adr/README.md` | `docs/adr/` | [ADR 1](docs/adr/0001-record-architecture-decisions.md) |
| The detail of a file, command or setting that users or scripts rely on, in the same commit as the behaviour | `docs/reference/` | [ADR 2](docs/adr/0002-where-each-kind-of-text-lives.md) |
| A change's spec, test plan or research, in a folder `YYYY-MM-DD-short-title/`; moved to `done/` once a test or a recorded check by hand covers each criterion | `changes/` | [changes/README.md](changes/README.md) |
| Python code: the two commands, the recipe loader, the builder, the package formats, the launcher | `src/doskeep/AGENTS.md` | [docs/reference/](docs/reference/README.md) |
| Unit tests and the container suites | `tests/AGENTS.md` | [CONTRIBUTING.md](CONTRIBUTING.md#container-suites) |
| Adding or correcting a game recipe or its icon | `recipes/AGENTS.md` | [Proposing a recipe](CONTRIBUTING.md#proposing-a-recipe) and [docs/reference/recipes.md](docs/reference/recipes.md) |
| The base DOSBox config and the named profiles | `data/AGENTS.md` | [ADR 15](docs/adr/0015-name-dosbox-profiles-composed-at-build-time.md) |
| The RPM spec for doskeep itself | `doskeep.spec` | [ADR 16](docs/adr/0016-take-runtime-dependencies-from-the-distributions.md) |
| Debian packaging for doskeep itself | `debian/` | [ADR 16](docs/adr/0016-take-runtime-dependencies-from-the-distributions.md) |
| `make rpm` and `make deb` for doskeep's own packages | `Makefile` | [CONTRIBUTING.md](CONTRIBUTING.md#set-up) |
| A tool pin or a task, then `mise lock` for a pin | `mise.toml` | [CONTRIBUTING.md](CONTRIBUTING.md#run-the-gates) |
| A CI job; a new gate is a task in `mise.toml`'s `check:ci` and needs no workflow change | `.github/workflows/ci.yml` | [ADR 5](docs/adr/0005-gates-and-tool-pins.md) |
| Publishing doskeep's own packages on a release tag | `.github/workflows/release.yml` | [ADR 18](docs/adr/0018-publish-doskeeps-packages-as-release-files.md) |
| A tutorial, a how-to or the architecture page | `docs/` | [docs/README.md](docs/README.md) |
| A rule for contributors | `CONTRIBUTING.md` | [ADR 2](docs/adr/0002-where-each-kind-of-text-lives.md) |
| Any path owned directly by this layer | `layer-map.md` | its ownership table |

## How to work

mise is the task runner.
Use `mise run …` rather than the tools it pins, and run `mise tasks` before you invent a command.

- **Verification:** `mise run check` runs every gate, as CI does.
  After a change to packaging, the launcher or the DOSBox settings, also run `mise run test:container` and `mise run test:container:deb`.
- **Trust:** after a change to `mise.toml`, run `mise trust`.
- **Per-commit checks:** check commits out one by one in a separate `git worktree` and run `mise run check` there.
- **Markdown:** one sentence per line, never wrapped.
- **Commits:** follow [CONTRIBUTING.md](CONTRIBUTING.md#commits): sign off with `git commit -s`, and credit yourself with a `Co-authored-by:` trailer.
- **Releases:** only when a person asks, with `mise run release` as [CONTRIBUTING.md](CONTRIBUTING.md#releases) says; never edit `CHANGELOG.md` by hand.

## Self-update and layer growth

Keep this file on five questions: where an agent is, what the layer owns, which boundaries hold, where a change goes, and how to do and verify it.
Update the routing table and `layer-map.md` in the same change that adds, moves or removes a path.
Past 100 lines, give a directory with its own boundary its own `AGENTS.md` and route to it from here.
