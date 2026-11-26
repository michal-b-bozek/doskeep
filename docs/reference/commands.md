# Commands

doskeep has two commands.
`doskeep` builds game packages and helps you write recipes.
`doskeep-run`, the launcher, starts a game you have installed.
Each game package also installs a command named `doskeep-<id>`, such as `doskeep-dune`, which runs `doskeep-run <id>` for you.

## Output and exit statuses

Both commands write their results to standard output.
They write errors, warnings and log messages to standard error, as plain text, one line each ([ADR 17](../adr/0017-plain-text-logs-on-stderr-results-on-stdout.md)).
A warning looks like `doskeep: warning: message`.
An error that ends the command looks like `doskeep: message`.
`doskeep-run` writes the same lines, starting `doskeep-run:`.

The log level comes from `DOSKEEP_LOG_LEVEL`.
`--verbose` sets it to `info`.

Both commands read their [environment variables](layout-and-configuration.md#environment-variables) first, except `doskeep-run --where` (see [doskeep-run](#doskeep-run)).
A bad value fails the command with status 1, naming the variable.

[Errors and cut-short output](#errors-and-cut-short-output) says how unexpected errors and output cut short are reported.

## Options for every doskeep command

```text
doskeep [--verbose] COMMAND [ARGS]...
```

| Option | Effect |
| --- | --- |
| `-v`, `--verbose` | Show informational messages; it goes before the command, as in `doskeep --verbose build` |
| `--help` | Show the usage and exit; after a command, show that command's usage |

| Exit status | Means |
| --- | --- |
| 0 | Success |
| 1 | A failure, reported on standard error, or a check that found a problem; also an unexpected error, and output cut short |
| 2 | A usage error: an unknown command or option, a missing argument, or a bad option value |
| 130 | Interrupted with Ctrl+C, reported as `doskeep: interrupted` |

## doskeep build

```text
doskeep build RECIPE --source MEDIA [--format {rpm,deb}] [--outdir DIR] [--keep]
```

Builds a package of a game from a recipe and media you supply.
`RECIPE` is a recipe id, or a path to a recipe's folder or its `recipe.yaml`.
doskeep looks an id up in the [recipe directories](layout-and-configuration.md#environment-variables), in order, and uses the first folder of that name that holds `recipe.yaml` ([Recipes](recipes.md)).

| Option | Default | Effect |
| --- | --- | --- |
| `-s`, `--source MEDIA` | required | Your media: a directory, a disc image or an archive; see below |
| `--format {rpm,deb}` | this machine's | The package format; see below |
| `-o`, `--outdir DIR` | `out` | Where to write the package |
| `--keep` | off | Keep the build folder, and warn with its path. Without it, doskeep warns with the path only when it cannot remove the folder |

`--source` takes a directory, a disc image or an archive.
A disc image is a `.iso`, `.cue`, `.bin` or `.img` file.

doskeep cannot use two kinds of image:

- a diskette image: a `.img` or `.ima` file of a standard diskette size, from 160 KB to 2.88 MB;
- a Media Descriptor image, a `.mds` file, which DOSBox Staging cannot mount.

Given as `--source`, either kind is refused.
Give diskettes as a directory of their files, and a disc as `.iso`, or as `.cue` and `.bin`.
Inside a directory or an archive, doskeep skips both kinds when it looks for the disc image.
If a disc recipe is then left with no disc image, the error names the skipped images and says why, even if the media holds a program.
A tree recipe gets that error only when the media holds no program and no disc image.

An archive is a `.zip` file, a `.tar` file or a compressed one (`.tgz`, `.gz`, `.bz2` or `.xz`), or, through `7z`, a `.7z`, `.rar`, `.lha`, `.arj` or `.cab` file.
For a cue sheet, pass the `.cue` file itself, or the folder or an archive that holds it.
Each way, doskeep packages the `.cue` file and exactly the files its `FILE` lines name, found beside it, matching names ignoring case.
It refuses a named file that is missing, a name outside the `.cue` file's folder, and a name that two files match ignoring case.

The default format is deb when `ID`, or a word of `ID_LIKE`, in `/etc/os-release` is `debian` or `ubuntu`.
Otherwise it is RPM, including when that file cannot be read.

The output names the package, the command that installs it, and the command that starts the game.
The install command quotes the path for the shell where it needs quoting.

```text
Built out/doskeep-game-dune2-1.00-1.fc44.noarch.rpm (1.2 MiB)
Install with: sudo dnf install out/doskeep-game-dune2-1.00-1.fc44.noarch.rpm
Then play: doskeep-dune2
```

doskeep never uses the network, so `--source` is the only way to supply media ([ADR 13](../adr/0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)).
A file in an archive that would land outside the unpacking folder is refused.
A name that contains `..` but is not `..` itself, such as `V1..0`, is kept.
When the path given to `--source` does not exist, the error includes the recipe's `source.hint`.
Leaving out `--source` is a usage error, and shows no hint.
doskeep warns about a recipe marked `untested`, and builds it anyway.
The warning says to set `maturity: builds` once it builds.

An RPM needs `rpmbuild` and `tar`, and a deb needs `dpkg-deb`.
doskeep checks for them before it unpacks the media.

## doskeep inspect

```text
doskeep inspect MEDIA [--limit N] [--draft]
```

Reports what your media holds, so you can write a recipe for it: the number of files and their size, the disc images, the DOS programs, and the names at the top level.
The report lists the programs as candidates for `run.exec` and `install.exec`, or for `run.exec` alone when the media holds no disc image, since only a disc game has an installer.

| Option | Default | Effect |
| --- | --- | --- |
| `--limit N` | 25 | How many programs to list; the rest are counted |
| `--draft` | off | Print a recipe skeleton instead of the report, and nothing else, so `--draft > recipe.yaml` writes a file to edit |

doskeep shows names from the media with line breaks and control characters replaced by `�`.
That way a crafted file name cannot fake a line of the report.
When doskeep cannot remove a temporary folder, it warns, naming the folder.

`inspect` refuses a diskette image or a `.mds` file given as `MEDIA`, as `build` does.
When the media holds such images, the report and the draft name the first of each kind and count the rest.
Beside a disc image or a program, they say only why doskeep does not use them, such as `GAME.IMG is a diskette image, which doskeep does not use`.
When the media holds nothing else doskeep can use, they also say what to give it instead: a directory of the diskettes' files, or the disc as `.iso`, or as `.cue` and `.bin`.

A draft fills in what the media shows and marks the rest `TODO`; [Drafts](recipes.md#drafts) says how it names the recipe and when it loads.

## doskeep validate

```text
doskeep validate RECIPE...
```

Checks the base config, and each recipe's DOSBox settings, against the DOSBox installed on this machine.
It also fails a recipe whose own SVG icon breaks a rule in [Icons](recipes.md#icons).
A recipe's settings are its profiles and its own block, combined as the package will hold them.
doskeep checks every recipe you name, even after one fails.
The output has one line per config:

```text
ok   /usr/share/doskeep/base.conf
ok   dune             Dune (CD-ROM)
FAIL mygame:
       unknown setting 'cpu_cylces'
FAIL /home/you/recipes/my-game-2/recipe.yaml: name, summary: still a drafted TODO; fill these in from the game itself
```

A recipe that does not load fails on one line, naming its file.

A config fails on:

- a setting DOSBox does not know;
- a value DOSBox does not accept;
- a section header DOSBox does not know;
- a shader DOSBox does not have;
- a setting above every section header;
- settings on the same line as a section header;
- a `cycles` setting under `[cpu]`.

A problem in a profile names the profile.
Any other renamed setting or value draws only a warning, because it still works.

### `cycles`

A `cycles` line fails because it hides `cpu_cycles` and `cpu_cycles_protected` ([DOSBox settings](recipes.md#dosbox-settings)).
The failure names the line and says what to write instead, as DOSBox Staging 0.82 reads the old value:

| `cycles` | Write instead |
| --- | --- |
| `fixed N`, or `N` | `cpu_cycles = N` and `cpu_cycles_protected = auto` |
| `max`, or `max 100%` | `cpu_cycles = max` and `cpu_cycles_protected = auto` |
| `max limit L` | `cpu_cycles = L`, `cpu_cycles_protected = auto` and `cpu_throttle = true` |
| `max P%`, or `max P% limit L`, where P is not 100 | The same as without the percentage, with a note that `cpu_cycles` has no percentage |
| `auto`, optionally with `max` or `100%` | `cpu_cycles = 3000` and `cpu_cycles_protected = max` |
| `auto N`, optionally with `max` or `100%` | `cpu_cycles = N` and `cpu_cycles_protected = max` |
| Anything else, such as `auto` with a limit or a percentage other than 100%, or a speed, limit or percentage of zero | Remove the `cycles` line, or set `cpu_cycles` and `cpu_cycles_protected` to the speed the game needs |

When `cpu_cycles` is also set, the failure names the lines that `cycles` hides, and says to remove the `cycles` line.
When only `cpu_cycles_protected` is also set, the failure names that line, and still says what to write, leaving out the setting that is already there.
Removing the `cycles` line alone would then leave the game at DOSBox's default speed.

### How DOSBox is asked

doskeep runs DOSBox with `SDL_VIDEODRIVER=offscreen` and the mouse set to `nomouse`.
DOSBox then opens no window, and reaches the end of its start-up.
First, doskeep gives DOSBox a made-up setting.
Only if DOSBox rejects it does doskeep trust DOSBox's silence about the real ones.

When DOSBox cannot be run, the checks that need only the text still run, and a clean line ends `(DOSBox settings unchecked)`.
When DOSBox stops partway, a clean line ends `(checked only as far as DOSBox got)`.
When the base config is missing, doskeep warns.
The exit status is 1 when any config failed.

## doskeep list

```text
doskeep list
```

Lists the recipes doskeep can see, grouped by directory in the order doskeep searches them, each with its maturity:

```text
/usr/share/doskeep/recipes:
  dune             Dune (CD-ROM) (1992)  [builds]
  dune2            Dune II: The Building of a Dynasty (1992)  [builds]
  polanie          Polanie (1996)  [builds]
```

A recipe that does not load is named in a warning and skipped.
So is a folder with no `recipe.yaml`, and a `.yaml` or `.yml` file loose in a recipe directory, since each recipe is a folder.
When no directory holds a recipe, `list` fails, naming the directories it searched.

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
