# Recipes

A recipe is a YAML file that describes one game: where its files are in the media, what to run, and how to set up DOSBox for it.
It holds instructions, never game data.
Each recipe is a folder named after its `id`, which holds the recipe as `recipe.yaml` and, optionally, its icon as `icon.svg`, such as `dune/recipe.yaml` and `dune/icon.svg`.
doskeep refuses a recipe whose folder name differs from its `id`, because commands find a recipe by its folder name ([ADR 14](../adr/0014-layer-recipe-directories-and-validate-them.md)).

## An example

This recipe is for an invented game, and uses most of the fields:

```yaml
id: mygame                     # required
name: My Game                  # required
summary: An invented strategy game from 1993  # required
longname: "My Game: Deluxe Edition"
version: "1.2"
year: 1993
developer: Example Studios
publisher: Example Games
genre: Strategy
icon: MYGAME.ICO
license: LicenseRef-Proprietary-Game-Data
homepage: https://example.com/my-game
maturity: builds
description: |
  Longer text for the package manager, the software centre and the man page.

source:
  hint: A My Game installation directory, or an archive of one.

media:
  type: tree

setup:
  exec: SETUP.EXE

run:
  exec: MYGAME.EXE

dosbox_profiles: [dualopl2]

dosbox_conf: |
  [cpu]
  cpu_cycles = 15000
  cpu_cycles_protected = auto
```

## Top-level fields

| Field | Required | Default | Meaning |
| --- | --- | --- | --- |
| `id` | yes | | Lowercase letters, digits and dashes, starting with a letter or digit; it names the package `doskeep-game-<id>`, the command `doskeep-<id>` and the AppStream id `io.github.michal_b_bozek.doskeep.<id>` |
| `name` | yes | | The game's title |
| `summary` | yes | | One line: the package summary |
| `longname` | no | `name` | The title in the applications menu, such as the edition |
| `version` | no | `1.0` | Letters, digits and `. _ + ~`. For a deb, start with a digit and leave out `_`: dpkg refuses both |
| `year` | no | | A positive year, as a plain whole number, such as `1993` |
| `developer`, `publisher` | no | | Text; the deb copyright file names them |
| `genre` | no | `Game` | Picks the menu category; see [Genres](#genres) |
| `icon` | no | | A file in the media, matched ignoring case; see [Icons](#icons) |
| `license` | no | `LicenseRef-Proprietary-Game-Data` | The package licence |
| `homepage` | no | `https://github.com/michal-b-bozek/doskeep` | One web address, used as the package's homepage |
| `description` | no | `summary` | Longer text for the package, the software centre and the man page |
| `maturity` | no | `untested` | How far the recipe has been tested; see [Maturity](#maturity) |
| `provenance` | no | | Who checked the recipe; see [Maturity](#maturity) |
| `source` | no | | `hint`: what media to supply |
| `media` | no | `type: tree` | Where the game is in the media; see [Media](#media) |
| `install` | for a CD-ROM game, and only there | | The game's own installer; see [Installer](#installer) |
| `setup` | no | | `exec`, and optionally `workdir`: the game's own setup program |
| `run` | yes | | `exec`, and optionally `workdir`: the DOS program that starts the game |
| `dosbox_profiles` | no | | Named DOSBox profiles; see [DOSBox settings](#dosbox-settings) |
| `dosbox_conf` | no | | The recipe's own DOSBox settings; see [DOSBox settings](#dosbox-settings) |

Any other field is refused as an unknown field, and so is any key a block does not list below.
There is no download address and no checksum.
doskeep packages only the media you supply, and never compares it with a checksum, because your own copy of a disc may differ from any published one ([ADR 13](../adr/0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)).
So a recipe with `source.url` or `source.sha256` is refused like any other unknown field.

A text field must hold text.
A list, a block, or `yes` where text belongs is refused.
In a text field, a plain whole number such as `2` is read as the text `2`.
Other number-like forms, such as `010`, `1_0` or `1:30`, also stay text exactly as written.
A decimal number in a text field must be quoted, as in `version: "1.10"`, because YAML would read `1.10` as 1.1; unquoted, it is refused.
Every field except `description` and `source.hint` must be one line.
A blank field takes its default.

## Media

| Key | Meaning |
| --- | --- |
| `type` | `tree`, the default: a game with no installer, whose directory is copied to the game's C: drive folder; `disc`: a CD-ROM game, whose disc image is mounted as D: |
| `root` | For a `tree`: a pattern naming the directory that becomes C:, such as `*/DUNE2`, matched ignoring case |
| `image` | For a `disc`, and required there: a pattern naming the image, such as `*.iso` |

## Installer

| Key | Default | Meaning |
| --- | --- | --- |
| `exec` | | The installer, run from the disc |
| `marker` | | A DOS path the installer leaves on C: when it has finished, such as `DUNECD\DUNE.BAT` |
| `drive` | `D` | The drive the launcher switches to before it runs the installer; DOSBox always mounts the disc as D: |

A CD-ROM game must have an installer ([ADR 11](../adr/0011-run-the-games-own-installer-on-first-launch.md)).
A game with `media.type: tree` cannot have one: its files are copied to C: as they are, and there is no disc for an installer to run from.
`marker` is required wherever `install` is.

## Maturity

| Value | Means |
| --- | --- |
| `untested` | Written, never built; the default |
| `builds` | A package has been built from it |
| `plays` | A person installed the package and played the game |
| `verified` | A person played the game through, and the settings are known to be right |

`plays` and `verified` are claims about a person, so they need `provenance.verified-by`, naming that person.
An answer that names nobody, such as `yes`, `true`, `none` or a bare number, is refused.
`provenance` may also hold `media` and `date`.

## DOSBox settings

`dosbox_profiles` names profiles: shared blocks of DOSBox settings in the profile directory.
Give a list, or one name, without the `.conf` suffix.
A name is lowercase letters, digits and dashes, so it cannot name a path.

`dosbox_conf` is a block of DOSBox settings, under their section headers.
Write it as `dosbox_conf: |`.
The folded form, `dosbox_conf: >`, joins the block onto one line, and DOSBox would ignore everything after the first header, so doskeep refuses it.

The CPU speed belongs here, because each game needs its own:

- `cpu_cycles = N` sets a fixed speed of N cycles.
- `cpu_cycles_protected = auto` makes protected-mode programs, which most later DOS games are, run at the same speed.
  Without it, DOSBox runs them at its default of 60000.

`cpu_cycles` needs DOSBox Staging 0.82 or later, and so do the shipped recipes.

Never write `cycles`, the old name for the CPU speed.
DOSBox Staging has deprecated it, and warns about it at every start.
While any layer sets `cycles`, DOSBox ignores `cpu_cycles` and `cpu_cycles_protected` in every layer, so one `cycles` line would override the speed a recipe sets.

## Genres

`genre` picks a registered menu category, ignoring case.

| Genre | Category |
| --- | --- |
| `action` | `ActionGame` |
| `adventure` | `AdventureGame` |
| `arcade` | `ArcadeGame` |
| `board` | `BoardGame` |
| `card` | `CardGame` |
| `puzzle`, `logic` | `LogicGame` |
| `role playing`, `rpg` | `RolePlaying` |
| `shooter` | `Shooter` |
| `simulation` | `Simulation` |
| `sports` | `SportsGame` |
| `strategy` | `StrategyGame` |

Any other genre puts the game under `Game` alone.

## Icons

`icon` names a file in the media that Pillow can read, such as an `.ico`, `.png` or `.bmp` file, matched ignoring case.

## Errors

Every error names the recipe file by its full path, then the field:

```text
/home/you/recipes/mygame/recipe.yaml: run: must be a block of fields, not str
/home/you/recipes/mygame/recipe.yaml: source.url: unknown field
```
