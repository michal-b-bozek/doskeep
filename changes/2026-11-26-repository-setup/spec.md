# Repository set-up

Set doskeep's repository up to the [CECH](https://github.com/TrialAndTemper/cech) standard for a public, vendor-neutral repository from its first commit: the gates and tool pins, the commit record, releases, the decision records, the Markdown format and the agent instructions.
Once the changes that build doskeep have landed, check the whole history, and check end to end that the games doskeep ships build, install and run.

The rules themselves land in the ADRs, `CONTRIBUTING.md` and the `AGENTS.md` files as the set-up goes; this spec lists what is checked.
`decisions.md` beside it records the choices made where CECH and other guidance disagreed.

## Acceptance criteria

### Clean tree and history

1. No game data, package, disc image, archive, build output or cache is tracked.
   Test: by hand: `git ls-files | grep -iE '\.(rpm|deb|iso|img|bin|cue|pak|exe|zip|7z)$'` is empty, and `git ls-files` reviewed.
2. `.gitignore` covers every kind of media doskeep accepts, build output, caches, and the local overrides contributors keep beside the tree, such as `.claude/settings.local.json` and `mise.local.toml`.
   Test: `tests/unit/test_release_metadata.py` `test_git_ignores_every_kind_of_media`; by hand: read `.gitignore`.
3. Before any push, every commit in the series, its message and its tree, is checked against the maintainer's term list, which is kept outside the tree; nothing matches (ADR 4).
   Test: by hand: run the term list over every commit on `main` and over `git log -p --all`.
4. No file or commit links to an agent session.
   Test: by hand: search every commit's tree and message on `main`, and `git log -p --all`, for the session-link patterns.
5. gitleaks finds nothing in the tree or the history.
   Test: `mise run secrets`

### Gates and pins

6. `mise.toml` is the only entry point for the gates, and `mise run check` runs every gate: `lint`, `format:check`, `typecheck`, `test`, `changelog:check`, `docs:check`, `secrets` and `commits`, as the gates table in `CONTRIBUTING.md` says.
   `make rpm` and `make deb` exist only to assemble packages.
   Test: `mise run check`
7. Every tool in `mise.toml`, Python included, has an exact version, with its checksums in `mise.lock`, a `minimum_release_age` of `168h` and a `min_version`; a locked install succeeds.
   Test: by hand: every `[tools]` entry is a full version, and `MISE_LOCKED=1 mise install` succeeds.
8. The dev dependency group pins pytest, basedpyright and Pillow exactly.
   Each runtime dependency has a lower bound that Fedora 43 and Debian 13 both meet, PyYAML 6.0.2, Typer 0.15.2 and Click 8.1.7, and the lockfile pins those lowest versions, so the unit tests run against what the oldest supported distribution ships (ADR 16).
   Test: by hand: read `pyproject.toml` and `uv.lock`.
9. lefthook owns `.git/hooks`: gitleaks before a commit, cog on the message, and `mise run check` before a push; the hooks are optional, and CI is the authority.
   Test: by hand: read `lefthook.yml`; `mise run hooks:install`, then a commit and a push run the three hooks.
10. CI runs on GitHub on every pull request and every push to `main`, on `ubuntu-24.04`, with `MISE_LOCKED=1`, an exact mise version, read-only permissions and every action pinned by commit, and no scheduled runs.
    Its jobs are `commits`, `check`, with a Polish locale for the date-formatting tests, and the two container suites, all four required on every pull request.
    Test: `mise run lint` for actionlint and zizmor; by hand: read `.github/workflows/ci.yml`.

### Commits

11. Every commit has a Conventional Commits header of one of the ten types, `style` not among them, and its author's sign-off, and no fixup or merge commit is on `main`.
    Test: `mise run commits`
12. Every commit passes `mise run check` when it is checked out alone.
    Test: by hand: check out each commit of the final history in a separate worktree and run `mise run check` there.

### Releases

13. `mise run release` makes a release on `main`: it runs the gates, writes the next version into its four homes, writes `CHANGELOG.md` in the Keep a Changelog form, and makes a signed-off `chore(version): vX.Y.Z` commit and its tag, pushing nothing, as the Releases section of `CONTRIBUTING.md` says.
    There is no publish workflow, cog's `from_latest_tag` stays off until the first tag, and until the first release the repository has no `CHANGELOG.md`.
    Test: by hand: in a scratch clone, `mise run release`, then again after a `fix` commit; read each release commit, its tag and `CHANGELOG.md`, and run `mise run check` afterwards.
14. `CHANGELOG.md` sorts the commits into its sections, Security included, and marks a breaking change and its migration note.
    Test: `mise run changelog:check`

### Records and text

15. The ADRs are numbered from 1 with no gaps, each in CECH's form, under 800 words, citing only earlier ADRs, and listed in `docs/adr/README.md`.
    Test: `tests/unit/test_release_metadata.py` `test_every_adr_is_a_numbered_entry_of_the_index`; by hand: the numbering, and each ADR's length by `wc -w`.
16. Every Markdown file has one sentence per line, and every link resolves.
    Test: `mise run lint`, `mise run format:check`, `mise run docs:check`
17. The root `AGENTS.md` is under 100 lines and answers CECH's five questions; `src/doskeep/`, `tests/`, `recipes/` and `data/` each have their own layer that answers them; `layer-map.md` gives every path the root owns, so every tracked path has one owning layer.
    No `AGENTS.md` names a skill, plugin, marketplace or skill role, and there is no `CLAUDE.md`.
    Test: by hand: count the root file's lines, and walk the five layers and `layer-map.md` against `git ls-files`.

### End to end

18. Both container suites pass on the final history.
    Test: `mise run test:container`, `mise run test:container:deb`
19. A game built from media the maintainer supplies runs as `doskeep-<id>` and saves under `~/.local/share/doskeep/<id>/`.
    Test: by hand: build Dune, Dune II and Polanie from the maintainer's media, install them, and start each.

## Out of scope

- GitHub settings: rulesets, labels and environments.
- Pushing, pull requests, a publish workflow and the first release.
