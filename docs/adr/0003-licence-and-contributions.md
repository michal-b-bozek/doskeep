# 3. Licence and contributions

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

Two kinds of thing carry licence terms here, and they are easy to confuse.
doskeep itself, the tool with its recipes and documents, is ordinary software that its contributors own.
The packages doskeep builds hold someone's game data, which the project neither owns nor may distribute, and which the person who builds them may not share either.

People must know that they may use, change and share doskeep, and contributors must know what they agree to.
Most contributions are expected to be recipes, small YAML files that each describe one game, so contributing should be as easy as a licence allows.
doskeep has little that could be patented: it parses YAML, copies files, fills in templates and runs other tools.
The tool exists to produce packages, so its licence should raise no question about them.
Shipped recipes' original icons, some lettered in fonts under the SIL Open Font License, end up in game packages.

The Python package is installed into `site-packages`, where the repository's `LICENSE` file does not follow it.
A package whose licence is spelled differently in the places packaging tools read it misreports its own terms.

doskeep is written by one person, for their own machines, with an AI coding assistant.
Nobody is paid or has the time to support it, so nothing in the repository may promise support, a roadmap or a response time.

## Decision

1. **MIT** covers everything in the repository unless a file says otherwise.
   The identifier is spelled `MIT` in every place a packaging tool reads it: `LICENSE`, `pyproject.toml`, `doskeep.spec` and `debian/copyright`.
   A test keeps them equal.
2. **Every installed source or data file carries an SPDX header,** `SPDX-License-Identifier: MIT`, so a file read on its own still names its licence.
   `LICENSE`, `NOTICE` and the README carry none, and nor do tests and other files that are never installed.
3. **Game packages are marked `LicenseRef-Proprietary-Game-Data`.**
   Each game package's licence field says that it holds game data under its publisher's terms; doskeep claims no licence over that data.
   doskeep never offers such a package for download.
   A shipped recipe's icon in a game package stays MIT, and the package says so ([Icons](../reference/recipes.md#icons)).
4. **DCO, no CLA.**
   Every commit carries `Signed-off-by:` (`git commit -s`), stating that the author may submit it under the licence that covers the file ([developercertificate.org](https://developercertificate.org/)).
   A gate rejects commits without it.
5. **Third-party material.**
   Write in your own words, and draw your own artwork.
   Text or code copied or closely adapted from another project, and font outlines used in artwork, need a licence whose terms doskeep can meet, and their notice goes in the root `NOTICE` file, in the same change.
   A font's copyright lines are also copied into each icon lettered in it and into `debian/copyright`.
6. **doskeep is selfware, shared as-is.**
   The README says that it is written for one person's machines with an AI coding assistant, has no support or roadmap, and is tested only as its table of games says.
   Issues and security reports are read when there is time, and a fix goes to `main`, with no deadline.
   Security reports go through a private GitHub advisory.
   Anyone who needs it to work differently may fork it under the licence.

## Consequences

- Anyone can read the licence in a minute, and a recipe contributor needs no legal review.
- No copyleft question attaches to the packages doskeep builds, so the game data's licence stays apart from the tool's.
- There is no explicit patent grant; if doskeep grows a part that could be patented, a new ADR revisits this one.
- Contributors add `-s` to every commit.
- Relicensing later needs the agreement of every contributor whose work remains.
- People know before they start what they can and cannot expect, and the contributing guide and the security policy promise no response times.

## Options considered

- **Apache-2.0:** an explicit patent grant, but four pages of terms protecting something doskeep hardly has.
- **GPL-3.0-or-later:** its copyleft invites an argument over whether a package derives from the tool that made it.
- **One licence field for game packages, such as doskeep's own:** a package would claim terms over data the project does not own.
- **No marker, an empty licence field:** packaging tools reject or guess, and a reader cannot tell that the data is not free to share.
- **A CLA:** allows relicensing, but puts contributors off and needs a bot.
- **No SPDX headers, only the `LICENSE` file:** an installed module would carry no licence of its own.
- **A maintained project, with response times and a process for each issue:** promises one person cannot keep.
