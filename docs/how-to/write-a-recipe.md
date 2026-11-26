# How to write a recipe for a new game

A recipe is a YAML file that says where a game's files are in its media and how to run them.
It holds no game data, so you can share a recipe, but not the packages built from it.
This guide takes a game with no installer, one you copy to the hard disk and run.
For a game that came on diskettes, read [A game on diskettes](#a-game-on-diskettes) first.
For a CD-ROM game with its own installer, read [Package a CD-ROM game](package-a-cd-rom-game.md) as well.

Every field is described in the [recipe reference](../reference/recipes.md).

## 1. Keep your recipes in a directory of your own

Make a directory for your recipes, and tell doskeep about it:

```sh
mkdir -p ~/.config/doskeep/recipes
export DOSKEEP_RECIPE_DIR=~/.config/doskeep/recipes
```

The setting lasts until you close the terminal.
To keep it, add the `export` line to `~/.bashrc`.

Each recipe is a folder in that directory, named after the game's id, that holds `recipe.yaml`.
Your directory is searched before the installed recipes, so a recipe of yours with the same id wins; [the search order](../reference/layout-and-configuration.md#environment-variables) has the details.
`doskeep list` shows every recipe doskeep can see, grouped by directory in the order doskeep searches them.

## 2. Start from a draft

```sh
mkdir -p ~/.config/doskeep/recipes/mygame
doskeep inspect ~/games/mygame.zip --draft > ~/.config/doskeep/recipes/mygame/recipe.yaml
```

The draft takes its `id` from the media's name, as [Drafts](../reference/recipes.md#drafts) says, so `My Game 2.zip` gives `my-game-2`.
A recipe's folder must be named after its `id`.
If the draft's `id` is `my-game-2`, rename the folder to `my-game-2`, or change `id` to `mygame` to match the folder.
The draft starts with the line `# SPDX-License-Identifier: MIT`, which a recipe you share needs.

For a game with no installer, the draft fills in:

- `media.type`, as `tree`;
- `run.exec`, the program that starts the game;
- `media.root`, a pattern naming the directory that becomes C:, when more than one directory holds that program.

Then work through the draft:

1. Check that `run.exec` is the program that starts the game.
2. Check that `media.root`, if the draft set it, names the game's directory, not a demo or a backup.
3. If the draft has `# root: TODO`, it could not write a pattern that matches only one directory: write the pattern yourself.
4. Replace every `TODO` that is a field's value, such as `name: TODO`.
   The recipe does not load while any field still holds `TODO`.
   doskeep does not guess a title or a developer: a guessed one would look finished, and be wrong.
5. The optional fields are commented-out examples.
   Some, such as `year` and `genre`, hold a sample value instead of `TODO`.
   Check each one against the game before you uncomment it.

[Drafts](../reference/recipes.md#drafts) lists the fields that must not stay `TODO`.
For a disc image, the draft differs: see [Package a CD-ROM game](package-a-cd-rom-game.md).

Without `--draft`, `doskeep inspect` prints a report of what the media holds.
`--limit` sets how many programs the report lists.

## 3. Say what the game is

Replace `TODO` in `name` and `summary`.
The draft already has `id`, `media` and `run`.
Filled in, the smallest recipe looks like this:

```yaml
id: mygame
name: My Game
summary: One line, shown in the package manager
media:
  type: tree
run:
  exec: GAME.EXE
```

`media.type: tree` means a game with no installer: its directory is copied to C:.
A CD-ROM game uses `disc` instead.
The `id` becomes the package name, `doskeep-game-mygame`, and the command, `doskeep-mygame`.
Uncomment `year`, `developer`, `publisher` and `genre` and fill them in, and add a `description: |` block of a few lines, as in the [reference example](../reference/recipes.md#an-example).
To uncomment a line, remove its `#` and the space after it.
Choose `genre` from the [Genres](../reference/recipes.md#genres) table; it sets the game's menu category.
Any other value puts the game under Game only.
The draft's `Strategy` is only an example.
Add a `homepage` that describes the game, such as its encyclopedia entry, and never a page that offers the game for download.

Add a `source` block whose `hint` says what media to supply:

```yaml
source:
  hint: A My Game installation directory, or an archive of one.
```

When the path given to `doskeep build --source` does not exist, the error shows the hint.

If the game has a setup program, such as a `SETUP.EXE` that chooses the sound card, name it in a `setup` block yourself, because the draft never writes one:

```yaml
setup:
  exec: SETUP.EXE
```

The player then runs it with `doskeep-mygame --setup`.

For the menu icon, name an icon file in the media with `icon`, or put an SVG file named `icon.svg` in the recipe's folder, beside `recipe.yaml`.
The package uses the SVG file when the media gives no icon; [Icons](../reference/recipes.md#icons) has the rules for both.

## 4. Leave out `run.workdir` unless you need it

doskeep finds the directory that holds `run.exec`, and its contents become drive C:, copied into the game's C: drive folder on the first launch.
So the recipe works whatever your archive calls the folder around the game.
Set `run.workdir` only when the program must run from a directory below the game's directory.

## 5. Set the game's CPU speed

Games of this time have no speed limit of their own, so they run as fast as the emulated CPU lets them.
Give the game a fixed speed in the recipe's own DOSBox block:

```yaml
dosbox_conf: |
  [cpu]
  cpu_cycles = 15000
  cpu_cycles_protected = auto
```

The draft holds this block as a comment, which reminds you to set a speed.
Uncomment each of its lines, as in step 3.
Start near 15000 for an early-1990s game, play it, and adjust the number until the game runs at the right pace.
Step 7 shows how to try a speed without building again.
[DOSBox settings](../reference/recipes.md#dosbox-settings) says what `cpu_cycles_protected = auto` does, and why you should never write `cycles`.

Do not repeat settings that the base config, `/usr/share/doskeep/base.conf`, already has with the same value.
If the game needs hardware that one of the [shipped DOSBox profiles](../../data/profiles/README.md#shipped-profiles) describes, name the profile in `dosbox_profiles` rather than copying its settings.

## 6. Check it

```sh
doskeep validate mygame
```

This loads the recipe, and asks the DOSBox installed on your machine about every setting the package will hold: the base config, the profiles the recipe names, and its own block.
It fails on any setting DOSBox reports as invalid, and on an `icon.svg` in the recipe's folder that breaks a rule in [Icons](../reference/recipes.md#icons).
It cannot tell you that a value is right for the game: only playing it does that.

## 7. Build, install and try it

```sh
doskeep build mygame --source ~/games/mygame.zip
```

Install the package with the command doskeep prints, then:

```sh
doskeep-mygame --dry-run
doskeep-mygame
```

`--dry-run` prints the DOSBox command line, and runs nothing.
To change a setting for yourself only, without building again, put it in `~/.config/doskeep/mygame.conf`; see [Layout and configuration](../reference/layout-and-configuration.md#dosbox-configuration-layers).
That is the quickest way to try a CPU speed: once it is right, copy it into the recipe.

After you change the recipe and build again, the package has the same version, so `dnf install` and `apt install` skip it.
To install it anyway, run the install command doskeep printed with `reinstall` in place of `install`.
For example, run `sudo dnf reinstall out/doskeep-game-mygame-1.0-1.fc44.noarch.rpm` or `sudo apt reinstall ./out/doskeep-game-mygame_1.0_all.deb`.
Or raise `version` in the recipe, and install the new package.
Either way, your saves stay.
The new DOSBox settings apply at the next launch.
`doskeep-mygame --reinstall` picks up new files and erases your saves.

## 8. Say how far you have tested it

Set `maturity` to what you have tried, as [Maturity](../reference/recipes.md#maturity) says; `plays` and `verified` need `provenance.verified-by`.

## A game on diskettes

doskeep does not take diskette images, so give it a directory instead.
What counts as a diskette image is in [doskeep build](../reference/commands.md#doskeep-build).

1. Copy the files of every diskette into one folder, such as `~/games/mygame-disks`.

2. If the game has no installer, that folder is your media.

3. If it has an installer, run it once in DOSBox Staging, with that folder as A: and an empty folder as C:.
   Use the installer's name in place of `install`:

   ```sh
   mkdir -p ~/games/mygame-c
   dosbox -c "mount a ~/games/mygame-disks" -c "mount c ~/games/mygame-c" -c "a:" -c "install"
   ```

   If you set `DOSKEEP_DOSBOX` rather than linking `dosbox` ([tutorial](../tutorials/getting-started.md#2-on-debian-or-ubuntu-get-dosbox-staging)), run `"$DOSKEEP_DOSBOX"` in its place.
   Install the game to C:, then type `exit` to close DOSBox.

4. Give doskeep the C: folder, `~/games/mygame-c`, as the media, in place of the archive in the steps above.

## Share it

You can propose your recipe for the repository, through the Proposal issue form or as a pull request, as [Proposing a recipe](../../CONTRIBUTING.md#proposing-a-recipe) says.
Never include any of the game's files.
