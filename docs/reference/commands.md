# Commands

`doskeep-run`, the launcher, starts a game you have installed.
Each game package also installs a command named `doskeep-<id>`, such as `doskeep-dune`, which runs `doskeep-run <id>` for you.

## Output and exit statuses

`doskeep-run` writes its results to standard output.
It writes errors, warnings and log messages to standard error, as plain text, one line each ([ADR 17](../adr/0017-plain-text-logs-on-stderr-results-on-stdout.md)).
A warning looks like `doskeep-run: warning: message`.
An error that ends the command looks like `doskeep-run: message`.

The log level comes from `DOSKEEP_LOG_LEVEL`.
`--verbose` sets it to `info`.

`doskeep-run` reads its settings first, except with `--where` (see [doskeep-run](#doskeep-run)).
A bad setting fails the command with status 1, naming the variable.

An error the command did not expect is still reported on one line, with status 1:

```text
doskeep-run: unexpected error: <type>: <message> (rerun with --verbose to see the traceback)
```

The `: <message>` part is left out when the error has no message.
`doskeep-run` says `rerun with --verbose` instead.
With `--verbose`, or with `DOSKEEP_LOG_LEVEL` set to `info` or `debug`, the hint is left out and the traceback follows the line.

If the output goes to a program that stops reading early, such as `head`, the command stops quietly with status 1.
Output that cannot be written for another reason, such as a full disk, is an unexpected error, reported once.
When standard output is closed, there is nothing to write, and that is not an error.

## doskeep-run

```text
doskeep-run [--setup] [--install] [--reinstall] [--dry-run] [--where] [--verbose] ID
```

`doskeep-run <id>` starts an installed game, and `doskeep-<id>` runs it for you.
`ID` must be a game id: lowercase letters, digits and dashes.
Anything else is refused before any file is read or touched.

Each launch does this:

1. With `--reinstall`, it erases the game's C: drive folder.
2. For a game with no installer, it copies the game's files to the game's C: drive folder if that folder is empty.
   It copies them into a folder beside it first, and renames that folder into place when the copy is complete.
   So a copy that was interrupted is done again at the next launch.
3. It chooses what to run:
   - the game's setup program, with `--setup`, which wins over `--install`;
   - the game's installer, if the game has one, and any of these is true:
     - you passed `--install`;
     - you passed `--reinstall`;
     - the file the installer leaves behind, its marker, is missing;
   - otherwise, the game.
4. It runs DOSBox, with the game's C: drive folder mounted as C:, and the disc image, if any, mounted as D:.

A program whose name ends in `.BAT`, in any case, is started with `CALL`, so DOSBox exits when the batch file ends.

| Flag | Effect |
| --- | --- |
| `--setup` | Run the game's own setup program, ignoring `--install`; see below |
| `--install` | Run the game's installer again, even when its marker is there, and keep the game's C: drive folder and the saves in it; a game with no installer fails with a message |
| `--reinstall` | Erase the game's C: drive folder, saves included, and start again: a game with an installer runs it again, and a game with no installer is copied afresh |
| `--dry-run` | Print what would run and the DOSBox command line, and change nothing: one item per line, with the game's C: drive folder and the added environment between them |
| `--where` | Print the path of the game's C: drive folder and exit 0; see below |
| `-v`, `--verbose` | Show informational messages |
| `--help` | Show the usage and exit |

`--setup` fails with a message for a game without a setup program.
It also fails for a game whose installer has not run yet, and the message says to start the game once first.

`--where` prints the path as `--dry-run` reports it.
It reads only `HOME` and `XDG_DATA_HOME` from the environment, needs no installed game, and copies and starts nothing.

A new version of a game's package brings its DOSBox settings to the next launch, but does not change the files already in the game's C: drive folder.
`--reinstall` puts the new version's files there, and erases the saves; upgrading or reinstalling the package with dnf or apt keeps them.
With both `--install` and `--reinstall`, the C: drive folder is erased first, and then the installer runs.
`--setup` with `--reinstall` works only for a game with no installer, because an installer must run before the setup program.
A launch that cannot run fails before `--reinstall` erases anything.
It cannot run in six cases:

- `--install` for a game with no installer;
- `--setup` for a game with no setup program;
- `--setup` with `--reinstall` for a game with an installer;
- a game with no installer whose packaged files are missing;
- a CD-ROM game whose packaged disc image is missing;
- DOSBox not installed, unless it is a dry run.

After an installer runs, `doskeep-run` checks for its marker.
If the marker is missing, the launch fails, and the message names `--install` as the way to try again and `--reinstall` as the way to start over.
The next plain launch runs the installer again too.

| Exit status | Means |
| --- | --- |
| 0 | The game ran and DOSBox exited 0, `--dry-run` printed the command, or `--where` printed the path |
| 1 | A failure: a bad environment variable, an id that is not a game id, an unknown game, a broken `game.ini` or one naming another game, a flag the game cannot honour, a C: drive folder that cannot be copied to or erased, DOSBox missing, an installer that left no marker, or DOSBox exiting with a non-zero status; also an unexpected error, and output cut short |
| 2 | A usage error, such as an unknown flag or a missing id |
| 130 | Interrupted with Ctrl+C, reported as `doskeep-run: interrupted` |

Unexpected errors and output cut short are handled as [Errors and cut-short output](#errors-and-cut-short-output) says.

Standard output holds only the lines of `--dry-run` and the path from `--where`.
Errors, the notice that the installer is running, and log messages go to standard error.

## Errors and cut-short output

`doskeep` and `doskeep-run` handle both the same way.

An error the command did not expect is still reported on one line, with status 1:

```text
doskeep: unexpected error: <type>: <message> (rerun as doskeep --verbose <command> to see the traceback)
```

The `: <message>` part is left out when the error has no message.
`doskeep-run` says `rerun with --verbose` instead.
With `--verbose`, or with `DOSKEEP_LOG_LEVEL` set to `info` or `debug`, the hint is left out and the traceback follows the line.

If the output goes to a program that stops reading early, such as `head`, the command stops quietly with status 1.
Output that cannot be written for another reason, such as a full disk, is an unexpected error, reported once.
When standard output is closed, there is nothing to write, and that is not an error.
