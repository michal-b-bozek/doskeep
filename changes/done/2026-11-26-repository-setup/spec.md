# Repository set-up

Implemented 2026-12-04; not maintained: the code and its tests are current.

Set doskeep's repository up to the [CECH](https://github.com/TrialAndTemper/cech) standard for a public, vendor-neutral repository from its first commit: the gates and tool pins, the commit record, releases, the decision records, the Markdown format and the agent instructions.
Once the changes that build doskeep have landed, check the whole history, and check end to end that the games doskeep ships build, install and run.

The rules themselves land in the ADRs, `CONTRIBUTING.md` and the `AGENTS.md` files as the set-up goes; this spec lists what is checked.
[`decisions.md`](decisions.md) beside it records the choices made where CECH and other guidance disagreed.

## Acceptance criteria

### Clean tree and history

1. No game data, package, disc image, archive, build output or cache is tracked.
   Test: by hand: `git ls-files | grep -iE '\.(rpm|deb|iso|img|bin|cue|pak|exe|zip|7z)$'` is empty, and `git ls-files` reviewed; done on the final history on 2026-12-03.
2. `.gitignore` covers every kind of media doskeep accepts, build output, caches, and the local overrides contributors keep beside the tree, such as `.claude/settings.local.json` and `mise.local.toml`.
   Test: `tests/unit/test_release_metadata.py` `test_git_ignores_every_kind_of_media`; by hand: read `.gitignore`.
3. Before any push, every commit in the series, its message and its tree, is checked against the maintainer's term list, which is kept outside the tree; nothing matches ([ADR 4](../../../docs/adr/0004-vendor-neutrality.md)).
   Test: by hand on 2026-12-04, with CECH's `scripts/check-terms --all` and the maintainer's list required, over every commit and ref: no term from the list matched.
   The public email rule matched only the Kurale font's copyright line, which NOTICE, `debian/copyright` and CONTRIBUTING.md quote as the font's licence requires.
4. No file or commit links to an agent session.
   Test: by hand on 2026-12-03, for the session-link patterns, over every commit's tree and message on `main` and over `git log -p --all`; nothing matched.
5. gitleaks finds nothing in the tree or the history.
   Test: `mise run secrets`

### Gates and pins

6. `mise.toml` is the only entry point for the gates, and `mise run check` runs every gate: `lint`, `format:check`, `typecheck`, `test`, `changelog:check`, `docs:check`, `secrets` and `commits`, as [the gates table](../../../CONTRIBUTING.md#run-the-gates) in `CONTRIBUTING.md` says.
   `make rpm` and `make deb` exist only to assemble packages.
   Test: `mise run check`
7. Every tool in `mise.toml`, Python included, has an exact version, with its checksums in `mise.lock`, a `minimum_release_age` of `168h` and a `min_version`; a locked install succeeds.
   Test: by hand on 2026-11-26: every `[tools]` entry is a full version, and `MISE_LOCKED=1 mise install` succeeds; the CI `check` job runs the same once the repository is pushed.
8. The dev dependency group pins pytest, basedpyright and Pillow exactly.
   Each runtime dependency has a lower bound that Fedora 43 and Debian 13 both meet, PyYAML 6.0.2, Typer 0.15.2 and Click 8.1.7, and the lockfile pins those lowest versions, so the unit tests run against what the oldest supported distribution ships ([ADR 16](../../../docs/adr/0016-take-runtime-dependencies-from-the-distributions.md)).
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
    Test: `mise run commits`, and by hand on the final history on 2026-12-03: each commit checked out in a separate worktree, where `mise run check` passed.

### Releases

13. `mise run release` makes a release on `main`: it runs the gates, writes the next version into its four homes, writes `CHANGELOG.md` in the Keep a Changelog form, and makes a signed-off `chore(version): vX.Y.Z` commit and its tag, pushing nothing, as [Releases](../../../CONTRIBUTING.md#releases) in `CONTRIBUTING.md` says.
    There is no publish workflow, cog's `from_latest_tag` stays off until the first tag, and until the first release the repository has no `CHANGELOG.md`.
    Test: by hand on 2026-12-03, in a scratch clone: `mise run release` made v0.1.0, then v0.1.1 after a `fix` commit; each time the gates ran first, the `chore(version)` commit carried a sign-off and the tag, `CHANGELOG.md` listed the release under its own heading with an empty Unreleased section and passed rumdl, and `mise run check` passed afterwards.
14. `CHANGELOG.md` sorts the commits into its sections, Security included, and marks a breaking change and its migration note.
    Test: `mise run changelog:check`

### Records and text

15. The ADRs are numbered from 1 with no gaps, each in CECH's form, under 800 words, citing only earlier ADRs, and listed in `docs/adr/README.md`.
    Test: `tests/unit/test_release_metadata.py` `test_every_adr_is_a_numbered_entry_of_the_index`; by hand on 2026-12-03 for numbering (1 to 17) and length (the longest, ADR 3, has 789 words by `wc -w`).
16. Every Markdown file has one sentence per line, and every link resolves.
    Test: `mise run lint`, `mise run format:check`, `mise run docs:check`
17. The root `AGENTS.md` is under 100 lines and answers CECH's five questions; `src/doskeep/`, `tests/`, `recipes/` and `data/` each have their own layer that answers them; `layer-map.md` gives every path the root owns, so every tracked path has one owning layer.
    No `AGENTS.md` names a skill, plugin, marketplace or skill role, and there is no `CLAUDE.md`.
    Test: by hand on 2026-12-04: the root file has 67 lines, and the five layers and `layer-map.md` were walked against `git ls-files`.

### End to end

18. Both container suites pass on the final history.
    Test: `mise run test:container` and `mise run test:container:deb`, both passing on 2026-12-03: Fedora 43 with DOSBox Staging 0.82.2, including two headless DOS sessions, after which no file was written under the home folder outside each game's own folder and the player configs the suite wrote, except DOSBox's command history, the Mesa shader cache and PulseAudio's runtime link; Debian 13 without them, since it packages no DOSBox Staging.
19. A game built from media the maintainer supplies runs as `doskeep-<id>` and saves under `~/.local/share/doskeep/<id>/`.
    Test: by hand on 2026-11-27, in a `fedora:44` container with dosbox-staging 0.82.2-5: Dune, Dune II and Polanie were built from the maintainer's media, installed, and started headless under `SDL_VIDEODRIVER=offscreen`; all three started and kept running, with no deprecated or invalid setting and no abort.
    That run did not check where saves go; the container suites check that path with a synthetic game.
    Playing each game on a desktop, and saving in it, is still to be done by hand.

## Out of scope

- GitHub settings: rulesets, labels and environments.
- Pushing, pull requests, a publish workflow and the first release.
