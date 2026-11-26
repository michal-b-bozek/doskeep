# How to package a CD-ROM game

A CD-ROM game usually comes with its own DOS installer.
doskeep packages a CD-ROM game only through its installer: a game that runs straight from the disc, with no installer, is not supported.
The installer copies a few files to the hard disk, and asks which sound card you have.
doskeep runs that installer inside DOSBox on the game's first launch, on your machine, not when it builds the package ([ADR 11](../adr/0011-run-the-games-own-installer-on-first-launch.md)).
The disc image stays in the package, read-only, and DOSBox mounts it as the CD-ROM drive every time the game runs.

This guide uses the CD-ROM edition of Dune, whose recipe ships with doskeep, as its example.
Read [Write a recipe](write-a-recipe.md) first, for the fields every recipe has.

## 1. Make a disc image

doskeep packages a disc image: an `.iso` file, a `.cue` file with the `.bin` files it names, or an archive that holds one of them.
Make the image from your own disc with any disc imaging tool.
If the disc has audio tracks, make a `.cue` and `.bin` pair rather than an `.iso` file, because an `.iso` file holds only the data.
A `.img` file is taken as a disc image too, unless it is the size of a diskette.

doskeep cannot use a Media Descriptor image, a `.mds` file, because DOSBox Staging cannot mount one.
Save the image as `.iso`, or as `.cue` and `.bin`, or convert a `.mds` image you already have to one of them.

## 2. Find the installer and what it writes

`doskeep inspect` reports the disc image itself, not what is on it.
To look inside, you need `7z`, from the `7zip` package, and `strings`, from `binutils`.
List the disc's files with `7z l ~/games/dune.iso`.

The Dune disc holds `INSTALL.EXE`, `DNCDPRG.EXE`, `DUNE.EXE`, `DUNE.DAT`, `README.BAT` and `README.DOC`.
`DUNE.EXE` is only a few kilobytes: it is a small starter program, not the game.
`DUNE.DAT` holds the speech and video, which the game reads from the disc while it runs.

To learn where the installer puts the game and what it leaves behind, extract the installer into a scratch folder and read the text in it:

```sh
7z e -o/tmp/dune-install ~/games/dune.iso INSTALL.EXE
strings -n 4 /tmp/dune-install/INSTALL.EXE | grep -iE '\\|\.bat|\.exe'
```

For Dune, the text shows the directory `C:\DUNECD\`, a batch file `DUNE.BAT` that the installer writes, and the line "Type DUNE at the DOS prompt to run the game."
So the installer installs to `DUNECD`, it writes `DUNE.BAT`, and that batch file is what starts the game.

## 3. Write the recipe

Start from a draft, saved in [your recipe directory](write-a-recipe.md#1-keep-your-recipes-in-a-directory-of-your-own):

```sh
mkdir -p ~/.config/doskeep/recipes/dune
doskeep inspect ~/games/dune.iso --draft > ~/.config/doskeep/recipes/dune/recipe.yaml
```

For a disc image, the draft fills in `media.type` as `disc`, and `media.image` as a pattern for the image's suffix, such as `"*.iso"`.
doskeep does not look inside the image, so the installer, its marker and the program to run stay `TODO`, except for an installer the draft can guess, as [Drafts](../reference/recipes.md#drafts) says.

Fill in the `TODO` fields from what step 2 found.
These are the fields that make Dune a CD-ROM game:

```yaml
media:
  type: disc
  image: "*.iso"

install:
  exec: INSTALL.EXE
  marker: 'DUNECD\DUNE.BAT'

run:
  workdir: DUNECD
  exec: DUNE.BAT
```

- `media.image` names the disc image in what you supply; [Media](../reference/recipes.md#media) says which image doskeep picks.
- DOSBox always mounts the disc as D:, and `install.exec` is the installer on it.
  The launcher runs the installer from D:; set `install.drive` only when the installer must be started from another drive.
- `install.marker` is a file the installer leaves on C: when it has finished.
  The launcher, `doskeep-run`, runs the installer while that file is missing, and the game once it is there.
- `run.workdir` and `run.exec` say what to run once the game is installed.
  `install.marker` and `run.workdir` follow the folder the installer suggests.

Fill in `name`, `summary` and the other fields from [Write a recipe](write-a-recipe.md).
Then check the recipe, and build the package:

```sh
doskeep validate dune
doskeep build dune --source ~/games/dune.iso
```

For a `.cue` and `.bin` pair, [doskeep build](../reference/commands.md#doskeep-build) says what to pass as `--source`.

## 4. The first launch runs the installer

Install the package with the command that `doskeep build` printed, then start the game:

```sh
doskeep-dune
```

The launcher says that it is running the game's own installer first, and where the game's C: drive folder is.
Install to C: when the installer asks, and keep the folder it suggests, `C:\DUNECD`: the recipe's `marker` and `run.workdir` expect it.
Then choose your sound card.
Every later launch starts the game straight away.

## When something goes wrong

If the installer exits without writing its marker file, the launcher says so, and the next launch runs the installer again.

To run the installer again yourself:

```sh
doskeep-dune --install
```

doskeep keeps the game's C: drive folder and the saves in it, but the installer may overwrite the files it installed.
Dune chooses its sound card in the installer, so to change the sound card later, run `--install` and answer again.

To start again from a clean copy, which erases your saves too:

```sh
doskeep-dune --reinstall
```

## Games with a setup program

Some games have a separate setup program.
Their recipe names it in a `setup` block, and `doskeep-<id> --setup` runs it.
It works once the game has been started and its installer has run.
The Dune disc has none, so `doskeep-dune --setup` fails with a message saying so.

Every launcher flag is in [Commands](../reference/commands.md#doskeep-run), and every recipe field is in the [recipe reference](../reference/recipes.md).
