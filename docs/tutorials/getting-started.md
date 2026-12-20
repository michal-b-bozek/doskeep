# Getting started: package your first game

In this tutorial you install doskeep, turn your own copy of a DOS game into a package, install it, and play it.
At the end, the game is in your applications menu and starts like any other program.

You need:

- Fedora 43 or later, or Debian 13;
- on Debian, DOSBox Staging 0.82 or later, which you supply yourself, as [step 2](#2-on-debian-or-ubuntu-get-dosbox-staging) explains;
- a copy of a DOS game you own, as a directory or an archive of one.

For a CD-ROM game, see [Package a CD-ROM game](../how-to/package-a-cd-rom-game.md).
For a game on diskettes, see [A game on diskettes](../how-to/write-a-recipe.md#a-game-on-diskettes).

Ubuntu should take the Debian steps, but nobody has checked it.

This tutorial uses Dune II, whose recipe ships with doskeep, as a plain directory or archive.
Another game with no installer takes the same steps once it has a recipe; [Write a recipe](../how-to/write-a-recipe.md) shows how to make one.

## 1. Install doskeep

doskeep is not in the distributions yet.
Each release puts its own packages on the [Releases page](https://github.com/michal-b-bozek/doskeep/releases): an RPM for Fedora and a deb for Debian of each of `doskeep`, which builds game packages, and `doskeep-runtime`, which runs the games.

### From the Releases page

Download the two packages for your system from the newest release, with `SHA256SUMS`, into an empty folder, and go there.

Check that the downloads are whole:

```sh
sha256sum -c --ignore-missing SHA256SUMS
```

If you have GitHub's `gh` command, check too that each package was built by doskeep's release workflow:

```sh
gh attestation verify doskeep-runtime-0.1.1-1.noarch.rpm --repo michal-b-bozek/doskeep
```

Use the name of each file you downloaded in place of `doskeep-runtime-0.1.1-1.noarch.rpm`.

On Fedora 43 or later:

```sh
sudo dnf install ./doskeep-*.rpm
```

On Debian 13:

```sh
sudo apt install ./doskeep*_all.deb
```

The RPMs are built on Fedora 43, verified on Fedora 43 and 45, and install outside `site-packages` so they survive Fedora upgrades across Python versions; the debs are built and tested on Debian 13.

### Or build them yourself

To build the packages from a copy of doskeep's repository instead, with git, on Fedora:

```sh
sudo dnf install git make rpm-build
git clone https://github.com/michal-b-bozek/doskeep.git
cd doskeep
sudo dnf builddep ./doskeep.spec
make rpm
sudo dnf install ./build/RPMS/noarch/doskeep-*.rpm
```

This installs the same two packages, built from the clone.

On Debian or Ubuntu:

```sh
sudo apt install git build-essential
git clone https://github.com/michal-b-bozek/doskeep.git
cd doskeep
sudo apt build-dep ./
make deb
sudo apt install ./build/DEBS/doskeep_*.deb ./build/DEBS/doskeep-runtime_*.deb
```

Fedora's DOSBox Staging comes with the runtime.

If you built the packages, leave the clone, so that doskeep uses the recipes and DOSBox settings it installed rather than the clone's:

```sh
cd ~
```

## 2. On Debian or Ubuntu, get DOSBox Staging

Skip this step on Fedora.

Debian 13 does not package DOSBox Staging, so `doskeep-runtime` only recommends it.
Nobody has played a game with doskeep on Debian or Ubuntu yet.

The Flathub build of DOSBox Staging does not work with doskeep as it is.
Flatpak lets that build see only your home folder, so it cannot read the game files and settings that game packages install under `/usr/share/doskeep`.

Do not install Debian's `dosbox` package: it is DOSBox 0.74, which doskeep cannot use.

DOSBox Staging offers a [Linux download](https://www.dosbox-staging.org/download/linux/) of its own, which runs outside Flatpak.
To try it, download version 0.82 or later and unpack it in your home folder.
Rename the folder it unpacks to `dosbox-staging`, so that its program is `~/dosbox-staging/dosbox`.

doskeep runs the program named `dosbox` on your `PATH`; a shell alias is not enough.
So do one of these two things.

Either link the program as `dosbox` on your `PATH`:

```sh
sudo ln -s ~/dosbox-staging/dosbox /usr/local/bin/dosbox
```

Or set `DOSKEEP_DOSBOX` to the program's path.
For a game started from the applications menu to see it, put it in a file in `~/.config/environment.d/`, then log out and back in:

```sh
mkdir -p ~/.config/environment.d
echo "DOSKEEP_DOSBOX=$HOME/dosbox-staging/dosbox" > ~/.config/environment.d/doskeep.conf
```

The systemd user session reads these files at login.
GNOME passes them on to the programs it starts.
On another desktop, if a game started from the menu cannot find DOSBox, use the link in `/usr/local/bin` above instead.

## 3. Look at what you have

Ask doskeep what your media holds before you build:

```sh
doskeep inspect ~/games/dune2.zip
```

Use the path of your own copy in place of `~/games/dune2.zip`.

It reports the number of files and their size, and lists the DOS programs it found.
For Dune II you see `DUNE2.EXE`, the game, and `SETUP.EXE`, which sets up the sound.
When a program is in a folder, the report shows the folder too, such as `DUNE2/DUNE2.EXE`.
Those are the programs the shipped recipe expects.
A recipe names the program that starts the game in its `run.exec` field.

## 4. Build the package

```sh
doskeep build dune2 --source ~/games/dune2.zip
```

doskeep finds the game in your media and builds a package in your system's own format: an RPM on Fedora, a deb on Debian and Ubuntu.
The package holds the game, its DOSBox settings, a menu entry and a manual page.
doskeep prints where the package is, the command that installs it, and the command that starts the game.
The package goes in `out/` under the current folder; `--outdir` chooses another.

Nothing leaves your machine, because doskeep never uses the network.
The package holds your copy of the game, so it is for you alone: do not share it.

## 5. Install and play

Run the install command doskeep printed, then start the game:

```sh
doskeep-dune2
```

The game is also in your applications menu.

To choose the sound card, run the game's own `SETUP.EXE` instead of the game:

```sh
doskeep-dune2 --setup
```

## 6. Find your saves

On the first launch, doskeep copies the game into its C: drive folder, `~/.local/share/doskeep/dune2/c/`, which DOSBox mounts as C:.
Your saves and settings go there, never into the package.
So they survive upgrading, removing or reinstalling the package with dnf or apt.
Each person on the machine has their own.

To print the path of that folder:

```sh
doskeep-dune2 --where
```

A new version of the package does not change the files already in that folder.
The game's DOSBox settings, though, are read from the package at each launch, so a new version's settings apply at once.
To start again from a clean copy of the installed package:

```sh
doskeep-dune2 --reinstall
```

This picks up a new version's files, but it also erases your saves.

To keep your saves, copy the game's save files out of the C: drive folder first, and back into it afterwards.

To see the DOSBox command line without starting the game:

```sh
doskeep-dune2 --dry-run
```

## Where next

- A game with no shipped recipe: [Write a recipe](../how-to/write-a-recipe.md).
- A CD-ROM game with its own installer: [Package a CD-ROM game](../how-to/package-a-cd-rom-game.md).
- Every command and flag, `doskeep-dune2`'s included: [Commands](../reference/commands.md).
- Where each file goes, and how to change DOSBox settings for yourself: [Layout and configuration](../reference/layout-and-configuration.md).
- When something does not work: [Troubleshooting](../how-to/troubleshoot.md).
