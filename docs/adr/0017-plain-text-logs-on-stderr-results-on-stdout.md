# 17. Plain-text logs on stderr, results on stdout

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

doskeep's two commands, `doskeep` and `doskeep-run`, are command-line tools.
A command-line tool's standard output is its output.
A person reads it, and so does a script: for example, a recipe skeleton written to a file with `doskeep inspect --draft > recipe.yaml`, or the DOSBox command line that `--dry-run` prints.
Anything else written there mixes with that output and breaks the script.

The library modules have things worth reporting along the way, such as which directory the game's files were found in, or whether a launch runs the installer or the game.
Most runs want only warnings and errors, and someone working out why a build or a launch went wrong wants more.
The person reading these messages is at a terminal, or reading a game launcher's error output.

## Decision

1. **Results go to standard output; log messages and diagnostics go to standard error.**
   Only the two command-line front ends print.
   The library modules report through the standard library's `logging`, and never print.
2. **Log messages are plain text,** one line per message, configured once by each adapter.
3. **`DOSKEEP_LOG_LEVEL` sets the level:** `debug`, `info`, `warning` or `error`, with `warning` the default.
   A bad value fails before anything else happens, with a message naming the setting.
4. **`--verbose` on either command shows informational messages,** overriding the setting with `info`.

## Consequences

- A script can read standard output and trust that it holds only results.
- A person sees warnings and errors by default, and more with one flag.
- A log line has no fields for a machine to parse; anything a script needs belongs in a command's output, which is a documented result.

## Options considered

- **Structured JSON logs on standard output:** they would mix with the output people and scripts read, and break both.
- **JSON logs on standard error:** standard output stays clean, but the reader of standard error is a person, for whom one JSON object per line is harder to read than a sentence, and nothing in doskeep's use hands its standard error to a log collector.
- **Several verbosity flags, such as `-v`, `-vv` and `--quiet`:** more surface for little gain; one setting covers every level, and one flag covers the common case.
- **Messages printed directly by the library:** output could not be redirected or silenced in one place, and tests would have to capture it everywhere.
