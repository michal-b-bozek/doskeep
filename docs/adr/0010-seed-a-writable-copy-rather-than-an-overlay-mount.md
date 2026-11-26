# 10. Seed a writable copy rather than an overlay mount

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

DOS games write savegames and settings next to their own data files.
A package installs that data under `/usr/share`, owned by root and read-only to the person playing, so the game needs a writable place of its own.

Saves must survive upgrading, removing or reinstalling the package with dnf or apt, and two people on one machine must not share or overwrite each other's saves.
When a game's files go wrong, through an aborted installer, a bad patch or a corrupted save, there must be a way back to a clean start that can be trusted.
CD-ROM games keep most of their bulk on the disc, hundreds of megabytes of speech and video the game streams at run time.

DOSBox Staging offers an overlay mount: drive C: mounted from the packaged data, with every write sent to a separate directory.
Checked on 2026-11-26 with DOSBox Staging 0.82.2: under `SDL_VIDEODRIVER=offscreen`, with mouse capture off, it boots a real DOS session headless, so either mechanism can be tested in a container.

## Decision

1. **Each game gets a writable C: drive in `$XDG_DATA_HOME/doskeep/<id>/c/`,** which DOSBox mounts as C:.
   On the first launch of a game with no installer, the launcher copies the packaged game there.
   A CD-ROM game's C: drive starts empty.
   Every later launch uses the same drive, and the packaged data is never written.
2. **The packaged copy stays pristine,** so copying from it again always gives a clean start.
   `--reinstall` deletes the person's C: drive and fills it again.
3. **Each person has their own copy,** a writable C: drive in their own data directory, so saves are per user and survive upgrading, removing or reinstalling the package with dnf or apt.
4. **A disc image is never copied.**
   It stays in the package, read-only, mounted as the CD-ROM drive at every launch.

## Consequences

- `--reinstall` is trustworthy: the source it copies from cannot have been changed by a game.
- Saves are per user without any extra mechanism.
- A person may patch or mod their copy without touching the package.
- A game with no installer has its files stored twice, once in the package and once per user.
  Games that came on diskettes are a few megabytes, and CD-ROM games keep their bulk on the disc image, which is not copied.
- A package upgrade does not reach an existing copy.
  `--reinstall` picks it up, at the cost of the saves in that copy.

## Options considered

- **A DOSBox overlay mount:** no second copy, but the person's state is split between the package and an overlay directory, and a clean start depends on DOSBox's handling of the overlay rather than on a plain copy anyone can inspect.
  The disk saved is small next to that, since the large games keep their bulk on a disc image either way.
- **Install game data into the home directory directly:** a package cannot write into each user's home, and the files would not belong to the package manager.
- **Make the packaged data writable to a group:** saves would be shared between users, and a clean start would need a fresh install of the package.
- **Copy the disc image too:** hundreds of megabytes per user for data the game only reads.
