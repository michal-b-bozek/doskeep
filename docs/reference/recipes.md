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
| `license` | no | `LicenseRef-Proprietary-Game-Data` | The package licence; a package that holds the icon of a recipe doskeep ships adds MIT, as [Icons](#icons) says |
| `homepage` | no | `https://github.com/michal-b-bozek/doskeep` | One web address, used as the package's homepage |
| `description` | no | `summary` | Longer text for the package, the software centre and the man page |
| `maturity` | no | `untested` | How far the recipe has been tested; see [Maturity](#maturity) |
| `provenance` | no | | Who checked the recipe; see [Maturity](#maturity) |
| `source` | no | | `hint`: what media to supply, shown when the path given to `--source` does not exist |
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

Without `root`, the directory that becomes C: is the one that holds `run.workdir`.
When there is no `run.workdir`, it is the one that holds `run.exec`.
When several directories hold it and no `root` is set, doskeep uses the first in sorted order.
So the recipe works whatever your archive calls the folder around the game.
When several directories match a `root` pattern, doskeep uses the first in sorted order.

doskeep picks the disc image from the files that match `image`, or, when none matches, from every disc image in the media.
Among them it takes a `.cue` file first, and otherwise the first in sorted order.
A diskette image or a `.mds` file never counts, even when `image` names it: see [the images doskeep cannot use](commands.md#doskeep-build).
A `.cue` file is packaged with exactly the track files its `FILE` lines name, found beside it.

## Installer

| Key | Default | Meaning |
| --- | --- | --- |
| `exec` | | The installer, run from the disc |
| `marker` | | A DOS path the installer leaves on C: when it has finished, such as `DUNECD\DUNE.BAT` |
| `drive` | `D` | The drive the launcher switches to before it runs the installer; DOSBox always mounts the disc as D: |

A CD-ROM game must have an installer, which `doskeep-run` runs on the game's first launch ([ADR 11](../adr/0011-run-the-games-own-installer-on-first-launch.md)).
A game with `media.type: tree` cannot have one: its files are copied to C: as they are, and there is no disc for an installer to run from.
`marker` is required wherever `install` is: until that file exists, each launch runs the installer.
doskeep matches paths on C: ignoring case, as DOS does.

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
[Shipped profiles](../../data/profiles/README.md#shipped-profiles) lists the ones doskeep ships.
Give a list, or one name, without the `.conf` suffix.
A name is lowercase letters, digits and dashes, so it cannot name a path.

When doskeep builds the package, it combines the profiles in the order named, then the recipe's own `dosbox_conf`, and puts the result in the package as `dosbox.conf` ([ADR 15](../adr/0015-name-dosbox-profiles-composed-at-build-time.md)).
Each part starts with a comment naming where it came from, so a problem with a line can name its source.

`dosbox_conf` is a block of DOSBox settings, under their section headers.
Write it as `dosbox_conf: |`.
The folded form, `dosbox_conf: >`, joins the block onto one line, and DOSBox would ignore everything after the first header, so doskeep refuses it.
Do not repeat a setting the base config already has with the same value.

The CPU speed belongs here, because each game needs its own:

- `cpu_cycles = N` sets a fixed speed of N cycles.
- `cpu_cycles_protected = auto` makes protected-mode programs, which most later DOS games are, run at the same speed.
  Without it, DOSBox runs them at its default of 60000.

`cpu_cycles` needs DOSBox Staging 0.82 or later, and so do the shipped recipes.

Never write `cycles`, the old name for the CPU speed.
DOSBox Staging has deprecated it, and warns about it at every start.
While any layer sets `cycles`, DOSBox ignores `cpu_cycles` and `cpu_cycles_protected` in every layer, so one `cycles` line would override the speed a recipe sets.
A `cycles` under `[cpu]` fails [`doskeep validate`](commands.md#cycles), which says what to write instead.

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
doskeep writes it as PNG files at 32, 48, 64, 128 and 256 pixels.
It skips the sizes larger than the source, except the smallest.
When the file is missing or cannot be read, or Pillow is not installed, the package uses the recipe's own icon, and the build goes on.
doskeep's packages recommend Pillow, so the package manager installs it with doskeep: `python3-pillow` on Fedora and `python3-pil` on Debian.
From a clone, `mise run setup` installs it.

A recipe's own icon is the SVG file `icon.svg` in the recipe's folder, beside `recipe.yaml`.
doskeep installs it as the game's scalable icon when the media gives none.
A recipe with neither gets the standard games icon.
The icon of a recipe doskeep ships stays under the MIT licence, and a package that holds it says so.
The RPM licence adds `AND MIT`, and the RPM carries the MIT text as the licence file `LICENSE.icon`, in `/usr/share/licenses/doskeep-game-<id>/`.
The deb copyright file has a stanza for the icon file, with the MIT text.
Both say that any lettering in the icon is drawn with letter outlines from fonts under the SIL Open Font License, which keep their own licence.
They also say that a comment in the icon names each such font.
A recipe doskeep ships is one in `/usr/share/doskeep/recipes`, or in the `recipes` directory of the source tree doskeep runs from.
An icon beside any other recipe, such as one of yours, is packaged under the package's own licence, with no claim of MIT.

The file must be plain SVG in UTF-8 with no NUL byte, at most 1 MiB, with no `<!DOCTYPE>` or `<!ENTITY>`.
It may start with an XML declaration, but must hold no other processing instruction, such as `<?xml-stylesheet?>`.
Its first start tag, after the declaration, whitespace and comments, must be the root element, written `<svg` with no namespace prefix such as `<s:svg`.
That tag must start in the first 256 bytes, because GNOME and GTK look only there.
Every element must be an SVG element, or one in the metadata namespaces that drawing editors write: Inkscape, Sodipodi, RDF, Dublin Core and Creative Commons.
It must not hold a `script`, `image`, `foreignObject`, `use`, `a` or `style` element, nor an animation element: `set`, `animate`, `animateMotion` or `animateTransform`.
No attribute name, read without its prefix and ignoring case, may hold `href`, as `xlink:href` does, or start with `on`, such as `onload`.
Every `url()` in an attribute's value, in any letter case and with CSS escapes read, must point inside the file, as in `fill="url(#shade)"` or `style="fill:url(#shade)"`.
It must be a regular file, not a symbolic link.
An icon that breaks any of these rules is left out with a warning saying why, and the package gets the standard games icon.
`doskeep validate` fails a recipe whose own icon breaks one.

## Drafts

`doskeep inspect <media> --draft` writes a recipe from what the media shows, with `TODO` in most of the fields it cannot know.

The draft takes its `id` from the media's file or directory name.
It lowercases the name, and drops a suffix that [`--source`](commands.md#doskeep-build) takes for a disc image or an archive, such as `.zip` or `.iso`.
`.tar.gz`, `.tar.bz2` and `.tar.xz` each count as one suffix.
It then makes each run of characters other than ASCII letters and digits one dash, and drops a dash at either end.
So `My Game 2.zip`, or a directory `My Game 2`, gives `my-game-2`, and `mygame.tar.gz` gives `mygame`.
A name with no letters or digits gives `id: TODO`.
Save the draft as `<id>/recipe.yaml` in a recipe directory.

doskeep does not look inside a disc image, so a draft for a disc leaves `install.marker` and `run.exec` as `TODO`.
It leaves `install.exec` as `TODO` too, unless the folder or archive that holds the image also holds an `INSTALL` or `SETUP` program.
Then the draft guesses that program, but the installer runs from the disc, so check that the disc has it: list the `.iso` or `.bin` file with `7z l`, not the `.cue` file.
A recipe is refused while any text field a person fills in is still just `TODO`, and the error names every such field at once.
Those fields are `id`, `name`, `summary`, `version`, `longname`, `developer`, `publisher`, `genre`, `icon`, `license`, `homepage`, `description`, `source.hint`, `media.image`, `media.root`, `install.exec`, `install.marker`, `run.exec`, `run.workdir`, `setup.exec`, `setup.workdir`, `dosbox_conf` and every `provenance` field.
A `TODO` inside a comment is only a reminder, and the loader never sees it.
The draft's commented-out examples, such as `# year: 1992` and `# genre: Strategy`, are not marked `TODO`: check each one against the game before you uncomment it.

## Errors

Every error names the recipe file by its full path, then the field:

```text
/home/you/recipes/mygame/recipe.yaml: run: must be a block of fields, not str
/home/you/recipes/mygame/recipe.yaml: source.url: unknown field
```
