# Agent operating contract: src/doskeep

## Where am I?

The `doskeep` Python package: a library with two thin command-line adapters.
`cli.py` is `doskeep`, and `launcher.py` is `doskeep-run`, the launcher; `command.py` holds what the two share.
Every other module is library code.
The tests mirror it in `tests/unit/`, one file per module.

## Local boundaries

- Only `config.py` reads the environment: `load` reads it once into a frozen `Settings`; `drive_c`, for `doskeep-run --where`, reads only `HOME` and `XDG_DATA_HOME`; and `requested_log_level` reads only `DOSKEEP_LOG_LEVEL`, only to report an error that came before the settings exist.
  A unit test fails if any other module reads `os.environ` or `os.getenv`.
- Only the two adapters and `command.py` print or exit, and they do nothing else: they parse arguments, call the library, print its results and map errors to exit statuses.
  Library modules take values, return values or raise their own error types (`RecipeError`, `BuildError`, `GameError`, `ConfigError`), and log through `logging`.
- The adapters keep Typer's output plain: no Rich markup, no pretty tracebacks and no shell-completion options.
- Exit statuses and error lines are as [Commands](../../docs/reference/commands.md) says.
- `command.invoke`, which both adapters use, reports any error nothing else handled.
  Click handles a write that fails, and `invoke` flushes what is still buffered, so that Python's own flush at exit cannot fail with a message.
- Standard output carries only results; log messages and diagnostics go to standard error, one plain line each, through `log.py`.
- No module imports a network library; `tests/unit/test_no_network.py` checks it.
- A name taken from media is shown through `builder.printable`; a value that becomes a path component is pinned to a safe pattern, in `recipe.py` for recipes and in `game.py` for the id `doskeep-run` is given.
- `ID_RE` and `MEDIA_TYPES` are written in both `recipe.py` and `game.py` on purpose.
  `game.ini` is read by a `doskeep-run` that need not be the doskeep that wrote it, so `game.py` does not import `recipe.py`.
  `tests/unit/test_game.py` checks that the two copies agree.
  The keys of `game.ini` may be added, never dropped or given a new meaning ([ADR 11](../../docs/adr/0011-run-the-games-own-installer-on-first-launch.md)).
- Typer and Click stay within what the oldest versions the supported distributions ship offer, the lower bounds in `pyproject.toml` ([ADR 16](../../docs/adr/0016-take-runtime-dependencies-from-the-distributions.md)).
- Imports run one way:
  - `recipe` and `config` import no other doskeep module;
  - `builder` imports `config`, only for where doskeep is installed, and `recipe`;
  - `lint` and `packaging` import `builder` and `recipe`;
  - `game` and `log` import nothing from doskeep;
  - `command` imports `config` and `log`;
  - `launcher` imports `command`, `config`, `game` and `log`;
  - `cli` may import any of them.
  `tests/unit/test_imports.py` checks these rules.
- Every file starts with `# SPDX-License-Identifier: MIT`.

## Direct ownership

| Path | Responsibility |
| --- | --- |
| `__init__.py` | Package docstring and SPDX header; exports nothing |
| `config.py` | `Settings`, read from the environment once; the C: drive path for `--where`; the packager identity lookup |
| `recipe.py` | Loading and checking recipes into typed values; every recipe error names its file and field |
| `builder.py` | Unpacking media safely; surveying it for `inspect` and drafting a recipe from it; telling a disc image from a diskette or .mds image, and refusing the media when those are all it can use; finding the game in the media ignoring case, the files a package holds, and composing the DOSBox config; converting the media's icon or taking the recipe's SVG, and deciding whether a package declares that icon MIT; the running doskeep's version, which a game package requires of `doskeep-runtime` |
| `lint.py` | Checking a DOSBox config with the installed DOSBox, and from its text alone, and a recipe's own icon through `builder.recipe_icon_problem`, for `validate` |
| `packaging/__init__.py` | Choosing the package format and running one build |
| `packaging/rpm.py` | The RPM spec, with `%` escaped, the licence file of a shipped recipe's icon, and `rpmbuild` |
| `packaging/deb.py` | The deb layout, with the command in `/usr/games`; its `copyright` file, with the stanza for a shipped recipe's icon; and `dpkg-deb` |
| `game.py` | Checking a game id, reading `game.ini`, seeding and erasing the C: drive, choosing the phase, the DOSBox command line, and running a launch |
| `log.py` | The logging set-up both adapters use |
| `command.py` | What both adapters share: the plain Typer set-up, running a command for its exit status, and reporting a failure |
| `launcher.py` | The `doskeep-run` adapter |
| `cli.py` | The `doskeep` adapter: `build`, `inspect`, `validate` and `list` |

## How to work

- Make each change and the page that describes it in the same commit:
  - a new setting in `config.py` and `docs/reference/layout-and-configuration.md`;
  - a new recipe field in `recipe.py` and `docs/reference/recipes.md`;
  - a new command or flag in `cli.py` or `launcher.py`, and `docs/reference/commands.md`;
  - a `game.ini` key in `builder.py` and `game.py`, and `docs/reference/layout-and-configuration.md#gameini`.
- Add or change the test in the matching `tests/unit/test_<module>.py` in the same change.
- Verify with `mise run lint`, `mise run format:check`, `mise run typecheck` and `mise run test`; `mise run check` runs every gate.
