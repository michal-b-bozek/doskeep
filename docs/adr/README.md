# Architecture decision records

[ADR 1](0001-record-architecture-decisions.md) sets the form and rules of these records.

## Records

1. [Record architecture decisions](0001-record-architecture-decisions.md)
   - How an ADR is written, numbered, accepted and changed.
2. [Where each kind of text lives](0002-where-each-kind-of-text-lives.md)
   - Where contributor rules, the pages on what doskeep does now, the guides, and a change's working material live.
3. [Licence and contributions](0003-licence-and-contributions.md)
   - MIT for doskeep, SPDX headers on every installed source or data file, the proprietary marker on game packages, DCO sign-off and no CLA, and doskeep shared as-is, as selfware.
4. [Vendor neutrality](0004-vendor-neutrality.md)
   - Nothing specific to a private organisation in the tree or in git metadata, invented examples, and the checks that enforce it.
5. [Gates and tool pins](0005-gates-and-tool-pins.md)
   - mise as the one entry point, CI on Linux as the authority, the container suites, and exact tool pins.
6. [Change record](0006-change-record.md)
   - Rebase merges, the reason for a change in its commit, Conventional Commits and sign-off.
7. [Markdown source format](0007-markdown-source-format.md)
   - Markdown with one sentence per line, checked by rumdl.
8. [Build distribution packages rather than extend game-data-packager](0008-build-distribution-packages-rather-than-extend-game-data-packager.md)
   - A focused tool for DOSBox games on Fedora and Debian; recipes are shareable, game data is not.
9. [Target DOSBox Staging rather than native engines](0009-target-dosbox-staging-rather-than-native-engines.md)
   - One engine for any DOS game, with room in the recipe format for another later.
10. [Seed a writable copy rather than an overlay mount](0010-seed-a-writable-copy-rather-than-an-overlay-mount.md)
    - A per-user copy of the pristine packaged game as C:, with the disc image left read-only.
11. [Run the game's own installer on first launch](0011-run-the-games-own-installer-on-first-launch.md)
    - The installer runs on the player's machine, where the sound card choice belongs; a marker file tells installed from not, and later releases still read `game.ini`.
12. [Prefix game commands with `doskeep-`](0012-prefix-game-commands-with-doskeep.md)
    - Game commands are `doskeep-<id>`, so they never collide with a distribution's commands.
13. [doskeep never uses the network; it packages only media you supply](0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)
    - No download path, and no media URLs or checksums in recipes.
14. [Layer recipe directories, and validate them](0014-layer-recipe-directories-and-validate-them.md)
    - Your recipe directories add to the packaged ones and win, and a wrong path fails.
15. [Name DOSBox profiles, composed at build time](0015-name-dosbox-profiles-composed-at-build-time.md)
    - Shared, categorical DOSBox profiles, the CPU speed per recipe, and the whole configuration in each package.
16. [Take runtime dependencies from the distributions](0016-take-runtime-dependencies-from-the-distributions.md)
    - Runtime dependencies both distributions package, with lower bounds they meet, tested at those bounds.
17. [Plain-text logs on stderr, results on stdout](0017-plain-text-logs-on-stderr-results-on-stdout.md)
    - Results on standard output, plain-text log lines on standard error, one level setting and `--verbose`.
18. [Publish doskeep's packages as release files](0018-publish-doskeeps-packages-as-release-files.md)
    - doskeep's own packages, as tested by the container suites, on a GitHub Release after the maintainer approves, with checksums and build provenance attestations.
