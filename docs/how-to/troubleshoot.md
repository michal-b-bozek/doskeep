# How to find out why something does not work

doskeep is shared as-is, with no support, so these steps are for finding the cause yourself.

## A build fails

1. Run `doskeep inspect` on your media, and compare what it lists with the recipe's `run`, `install` and `media` fields:

   ```sh
   doskeep inspect ~/games/mygame.zip
   ```

2. Check the recipe and its DOSBox settings:

   ```sh
   doskeep validate mygame
   ```

3. Build again with `--verbose`, which shows what doskeep does at each step:

   ```sh
   doskeep --verbose build mygame --source ~/games/mygame.zip
   ```

## A game does not start

1. Print what the launcher would run, without running it:

   ```sh
   doskeep-mygame --dry-run
   ```

2. Start it with `--verbose`, from a terminal, to see the messages a menu launch hides:

   ```sh
   doskeep-mygame --verbose
   ```

3. Check that DOSBox is Staging 0.82 or later.
   `--dry-run` shows the program doskeep runs; run that program with `--version`, such as:

   ```sh
   "${DOSKEEP_DOSBOX:-dosbox}" --version
   ```

4. If the game itself goes wrong, start again from a clean copy with `--reinstall`, which erases your saves for that game.
   For a game with an installer, `--install` runs it again and keeps the game's C: drive folder, although the installer itself may overwrite files it installed.

## Sharing what you found

If doskeep does not work as documented, you can report it through the Bug report issue form, as [CONTRIBUTING](../../CONTRIBUTING.md) says, and it is read when there is time.

Before you paste any output, remove what you would not want to publish, such as your user name and home path.
Never attach game files, disc images, or packages built from them.
Describe the media instead: the game, its edition, and the names of its files.
