# doskeep

[![CI](https://github.com/michal-b-bozek/doskeep/actions/workflows/ci.yml/badge.svg)](https://github.com/michal-b-bozek/doskeep/actions/workflows/ci.yml)

doskeep turns DOS game media you own into RPM and deb packages that run the game under DOSBox Staging.
You install the game with your package manager, find it in your applications menu, and start it like any other program.
On Fedora, DOSBox Staging comes with doskeep; elsewhere, [Limits](#limits) says what to expect.

doskeep never uses the network.
It packages only the media you give it: a directory, an archive or a disc image.

A recipe is a short YAML file that tells doskeep where a game's files are in its media and how to run the game.
Recipes ship for Dune (CD-ROM), Dune II and Polanie.
For another game, you write one.

## About this project

This is selfware: a tool written for my own machines and shared as-is.

- All of the code and docs were written with an AI coding assistant (Claude Code).
- There is no support and no roadmap.
- It has been tested only as the table below says.
- You are welcome to use or fork it under the [MIT licence](LICENSE).

## Tested games

| Game | Media tested with | Status | Tested |
| --- | --- | --- | --- |
| Dune (CD-ROM) | A disc image of the CD-ROM | Played through | Fedora 44, December 2026 |
| Dune II | The release, as a directory | Played through | Fedora 44, December 2026 |
| Polanie | The release, as a directory | Played through | Fedora 44, December 2026 |

"Played through" means a person built and installed the package and played the game through on a desktop, so the recipe's `maturity` is `verified`.

## Quick start

Download doskeep's two packages for your system, `doskeep` and `doskeep-runtime`, from the newest release on the [Releases page](https://github.com/michal-b-bozek/doskeep/releases), into an empty folder, and install them from there.
On Fedora 43 or later:

```sh
sudo dnf install ./doskeep-*.rpm
```

On Debian 13, where you also supply DOSBox Staging, as [Limits](#limits) says:

```sh
sudo apt install ./doskeep*_all.deb
```

To check a download, run `sha256sum -c --ignore-missing SHA256SUMS` beside the release's `SHA256SUMS`, and `gh attestation verify <file> --repo michal-b-bozek/doskeep` for each package.

Or, on Fedora, clone this repository, build doskeep's packages and install them:

```sh
sudo dnf install git make rpm-build
git clone https://github.com/michal-b-bozek/doskeep.git
cd doskeep
sudo dnf builddep ./doskeep.spec
make rpm
sudo dnf install ./build/RPMS/noarch/doskeep-*.rpm
# leave the clone, so that doskeep uses the recipes and DOSBox settings it installed rather than the clone's
cd ~
```

Then build a package from your own copy of a game:

```sh
doskeep build dune2 --source ~/games/dune2.zip
```

Use the path of your own copy in place of `~/games/dune2.zip`.

`doskeep build` prints the command that installs the package.
Run that command, then start the game:

```sh
doskeep-dune2
```

Your saves stay outside the package, in `~/.local/share/doskeep/dune2/c/`, as [Find your saves](docs/tutorials/getting-started.md#6-find-your-saves) explains.

The [tutorial](docs/tutorials/getting-started.md) takes you through each step, on Debian too, including how to [check a download](docs/tutorials/getting-started.md#from-the-releases-page).

## Limits

- DOS games only, and only under DOSBox Staging.
- No downloads and no network: you supply the media.
- No copy-protection removal: doskeep packages the files you give it, and changes none of them.
- Linux only, with RPM and deb packages.
- No diskette or `.mds` images.
  Give a game on diskettes as a directory ([A game on diskettes](docs/how-to/write-a-recipe.md#a-game-on-diskettes)), and a disc as `.iso`, or as `.cue` and `.bin` ([doskeep build](docs/reference/commands.md#doskeep-build)).
- A CD-ROM game is packaged only through its own installer: a game that runs straight from the disc, with no installer, is not supported.
- Debian 13 does not package DOSBox Staging, so on Debian you supply it yourself, and nobody has played a game there yet.
  Ubuntu has not been checked.
  The [tutorial](docs/tutorials/getting-started.md#2-on-debian-or-ubuntu-get-dosbox-staging) says how to supply it, and why the Flathub build does not work as it is.

## Undo

Remove the game's package, such as `sudo dnf remove doskeep-game-dune2` or `sudo apt remove doskeep-game-dune2`.
Delete `~/.local/share/doskeep/<id>/` too if you no longer want your saves.
To remove the builder but keep your games, remove only `doskeep`.
Removing `doskeep-runtime` also removes `doskeep` and every game package; your saves stay.

## If something does not work

[Troubleshooting](docs/how-to/troubleshoot.md) has the checks to run, and how to share what you find.
There is no support, but issues are read when there is time.

## Already using game-data-packager?

Keep it.
Where [game-data-packager](https://wiki.debian.org/Games/GameDataPackager) supports your game through a native engine, such as ScummVM adventures, id shooters and Infocom games, it is the better answer.
doskeep is for the DOSBox case, which game-data-packager does not cover.
[ADR 8](docs/adr/0008-build-distribution-packages-rather-than-extend-game-data-packager.md) compares the two.

## Where to go next

- New here: [Package your first game](docs/tutorials/getting-started.md).
- Everything else: [the documentation](docs/README.md).
- Working on doskeep: [CONTRIBUTING](CONTRIBUTING.md).
  Security reports go through the [security policy](SECURITY.md).

## Licence

doskeep is licensed under the [MIT License](LICENSE), and [NOTICE](NOTICE) says what that licence does not cover.
It is provided as-is, with no warranty, as the licence says.

The game data you package is not yours to share.
doskeep builds packages on your machine, marks the game data in them `LicenseRef-Proprietary-Game-Data`, and never offers downloads.
Do not share the packages you build.

Game titles, and names such as DOSBox Staging, Fedora, Debian and Ubuntu, belong to their owners.
doskeep is not affiliated with or endorsed by any of them.
