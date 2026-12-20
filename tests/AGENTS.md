# Agent operating contract: tests

## Where am I?

doskeep's tests, in two tiers.
`unit/` is the pytest suite, one file per module of `src/doskeep/`, plus guards over the repository's own facts.
`container/` holds the end-to-end suites, which build doskeep's own packages in a clean Fedora 43 or Debian 13 container, install them, and use the installed `doskeep` to build, install and launch synthetic games; for Fedora, the same RPMs are also installed and tested in Fedora 45.

## Local boundaries

- No test needs real game data: media is made by the test, in a temporary directory or inside the container, and never written into the repository.
- No test uses the network, except the container suites, whose driver checks the registry for a newer image and whose bodies install distribution packages inside their container.
- A unit test runs with doskeep's settings cleared and `HOME` under its own temporary directory (`unit/conftest.py`), so the developer's environment never changes a result.
- A guard test, such as the network, environment-reader, profile and release-metadata checks, states a rule of the repository: fix the code or the data it catches, not the guard.
- The host driver, `run`, runs on a developer's machine or in CI: bash 4.4 or later, git to list the files, rootless podman, a copy of the checkout's tracked files plus the untracked files git does not ignore, leaving out nested repositories, worktrees and submodules, with symbolic links copied as links, mounted read-only with `:ro,Z` and nothing wider, the image pulled with `--pull=newer`, and `--init`, so bash is not PID 1.
- Ctrl+C or SIGTERM stops a suite at once.
  The driver waits on podman in the background, and its trap stops the podman client, removes the named container and the copy, and ends by the same signal.
  A body's own INT and TERM traps clean up and re-raise.
- The bodies, `in-fedora` and `in-debian`, run only inside their container and may assume that distribution's tools and GNU coreutils; nothing of theirs moves into a driver.
- The two bodies are twins with the same numbered steps; a step added to one is added to the other, or the other says why it is skipped.
- A step or helper both bodies run alike lives in `container/lib.sh`.
  The library starts with `# shellcheck shell=bash`, has no shebang and no strict mode of its own, is guarded against a second sourcing, and is sourced with a `# shellcheck source=` directive.
- `container/lib.sh` is a deliberate exception to the rule that a library never calls `exit`: its job is to end the suite with its exit status, so `fail`, `on_error` and `on_exit` exit, and it says so in a comment.
- DOSBox runs headless only under `SDL_VIDEODRIVER=offscreen` with `mouse_capture = nomouse`; a session fails on any line matching `BAD_SETTING_RE`, never on one subsystem's prefix.
- A headless session proves that DOSBox starts, accepts the layered config and runs DOS commands; it reads back no frame, so whether a game plays stays a check by a person.
- The suites exit 0 when every check passed, 69 when the environment could not be prepared or the packages could not be handed out, and 65 when doskeep produced a wrong result.
  Any other failing command in a body is trapped and exits 65, so the driver reads 125 to 127 only as podman's own failure.
- The suites copy the checkout and build inside the container; no build output is copied back, except that, given an output directory, the last step copies the two doskeep packages the suite built and installed there, for the release workflow.
  The output directory is the driver's only writable mount, `/out` with `:Z`, and must be empty.
- A body's media, recipes, packages and test `HOME` live in one `mktemp -d` directory that the EXIT trap removes.

## Direct ownership

| Path | Responsibility |
| --- | --- |
| `unit/conftest.py` | The cleared settings, the temporary `HOME` and working directory, and shared fixtures such as the recipe writer |
| `unit/test_recipe.py` | Loading recipes into typed values, and each bad field reported against its file and field |
| `unit/test_config.py` | The settings read from the environment, and the guard that only `config.py` reads it |
| `unit/test_builder.py` | Unpacking media safely, case-insensitive DOS paths, the generated files, the composed DOSBox config, icons (converting the media's icon, the recipe's own SVG and its rules, and whether a package declares it MIT), the media survey and draft behind `inspect`, and which diskette and .mds images refuse a build |
| `unit/test_packaging.py` | Choosing the package format and running one build |
| `unit/test_packaging_rpm.py` | The RPM spec, with `%` escaped, and the icon's licence file |
| `unit/test_packaging_deb.py` | The deb layout and control data, and the `copyright` file with the icon stanza |
| `unit/test_game.py` | Reading `game.ini`, seeding, choosing the phase, and the DOSBox command line |
| `unit/test_command.py` | The code both commands share: running a command, flushing or discarding its output, and reporting an unexpected error |
| `unit/test_launcher.py` | `doskeep-run`: its flags, output streams and exit statuses |
| `unit/test_cli.py` | `doskeep`: its commands, output streams and exit statuses |
| `unit/test_log.py` | The plain-text log lines on standard error and their level |
| `unit/test_no_network.py` | The guard that no module imports a network library |
| `unit/test_shipped_recipes.py` | `recipes/` holds only `AGENTS.md` and each recipe's folder with its `recipe.yaml` and `icon.svg`; the shipped recipes load; each has exactly one self-contained icon that passes the builder's rules and carries `LICENSE`'s copyright line after its SPDX line, every icon belongs to a recipe, and the fonts the icons credit are exactly the ones NOTICE lists, each credit followed by the font's copyright lines from NOTICE, which the comment of `debian/copyright`'s icon stanza also gives; the shipped profiles are exactly the named ones and repeat nothing from `base.conf` |
| `unit/test_imports.py` | The guard that each module imports only what `src/doskeep/AGENTS.md` allows |
| `unit/test_lint.py` | The DOSBox probe and the recipe and config checks behind `doskeep validate` |
| `unit/test_release_notes.py` | `scripts/release-notes`: a release's section of the changelog, without its heading, the next section or the reference links, and the failures for a missing or empty section |
| `unit/test_release_metadata.py` | The facts a release repeats across files agree: the version in its four homes and the bump hook that writes them, the MIT licence, SPDX headers, the installed distribution's name, `.gitignore` covering media, and the ADR index |
| `container/run` | The host driver: runs `in-fedora` or `in-debian` in a fresh rootless podman container over a read-only copy of the checkout, with an optional `--from <pkgdir>` for prebuilt Fedora RPMs or an optional output directory for the built packages; its header gives the image overrides and exit statuses |
| `container/in-fedora` | The Fedora body: doskeep's RPMs, two synthetic games, their metadata, a game whose recipe sits in the installed recipes folder and whose RPM carries `LICENSE.icon`, seeding, real headless DOSBox sessions and what they write under the test `HOME`, and `doskeep validate` against the real DOSBox |
| `container/in-debian` | The Debian body, the twin of `in-fedora`, where that game's copyright file carries the icon's MIT stanza; Debian 13 has no DOSBox Staging, so it skips the DOSBox sessions and checks that `validate` says so |
| `container/lib.sh` | What the two bodies share: the helpers, the exit statuses, the error and signal traps, and the steps both run alike, from the preflight and the synthetic media to the shipped-icon game, the dry runs, seeding, output that nobody reads, and handing out doskeep's own packages |

## How to work

- A change to a module changes its `unit/test_<module>.py` in the same commit.
- A test reads as a sentence about behaviour, arranges its own files under `tmp_path`, and asserts on results rather than on calls.
- Verify the unit tier with `mise run test`, `mise run lint`, `mise run format:check` and `mise run typecheck`.
- Verify the end-to-end tier with `mise run test:container` (Fedora 43 build and suite, then Fedora 45 install suite) and `mise run test:container:deb` (Debian 13); each needs rootless podman and the network, and takes a few minutes.
  When to run them is in the root `AGENTS.md`; keep the two suites in step.
- `shellcheck` and `shfmt` check the scripts in `container/` through `mise run lint` and `mise run format:check`.
