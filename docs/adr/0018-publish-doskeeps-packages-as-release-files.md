# 18. Publish doskeep's packages as release files

- Status: accepted (Last amended: 2026-12-20)
- Date: 2026-12-04
- Deciders: Michał Bogusław Bożek

## Context

doskeep ships as its own two packages, `doskeep` and `doskeep-runtime`, for Fedora and Debian ([ADR 8](0008-build-distribution-packages-rather-than-extend-game-data-packager.md)), with dependencies from the distributions ([ADR 16](0016-take-runtime-dependencies-from-the-distributions.md)).
Until now, a person built them from a clone, with the build tools, for every release.

The container suites already build those packages in fresh Fedora 43 and Debian 13 containers, install them, and test the installed tool ([ADR 5](0005-gates-and-tool-pins.md)).
A package built anywhere else would be a different file from the one the tests passed.

A release is a signed-off commit and a tag `vX.Y.Z` made by `mise run release` and pushed by the maintainer ([ADR 6](0006-change-record.md)).
On GitHub, only the repository's admins may create a `v*` tag, nobody may move or delete one, and a published Release is immutable: its files and tag cannot change.

doskeep is selfware with one maintainer ([ADR 3](0003-licence-and-contributions.md)).
A signing key or an outside package service is one more thing to keep safe and running.
The packages doskeep builds for a game hold the person's own game data and must never be shared ([ADR 8](0008-build-distribution-packages-rather-than-extend-game-data-packager.md)).

## Decision

1. **Only doskeep's own packages are published:** `doskeep` and `doskeep-runtime`, as an RPM built in Fedora 43 and a deb built in Debian 13, four files in all.
   Never a game package, and never any game data.

   > **Amendment (2026-12-20).**
   > Fedora 45 moved Python from 3.14 to 3.15, so `%pyproject_install`'s `python(abi) = 3.14` made `dnf system-upgrade` erase `doskeep-runtime`, `doskeep` and every game package.
   > RPMs now install into `/usr/share/doskeep/lib/` with versionless `python3dist(...)` requires, drop `%{?dist}`, and are also verified in Fedora 45.

2. **They are files on a GitHub Release for the tag,** with a `SHA256SUMS` file over them and the release's section of the changelog as its notes.
   There is no package repository.

3. **What is published is what was tested.**
   A release workflow runs both container suites on the tag's sources, and each hands out the two packages it built, installed and tested, only once every step has passed.
   Nothing rebuilds them.

4. **Checksums and build provenance attestations, not GPG signatures.**
   Each package gets a GitHub build provenance attestation, which ties the file to the workflow run and commit that built it, so a download can be verified without the maintainer's key.

5. **The maintainer approves each publication.**
   The job that publishes runs in a `release` environment whose required reviewer is the maintainer, and which takes deployments only from `v*` tags and from `main`.
   It is the only job of any workflow with write permissions: to create the Release and to attest its files.
   This is the one exception to ADR 5's read-only workflows.

6. **The tag is checked first:** it must have the form `vX.Y.Z`, be on `main`, match the version in `pyproject.toml` at the tag, and have a section in the changelog.

7. **A Release is made whole, once.**
   It is created with every file in one step, and the workflow fails if a Release for the tag already exists.
   A tag older than the workflow is published by starting the workflow by hand from `main`, naming the tag.
   A publication that went wrong is never edited: it is fixed by a new patch release.

## Consequences

- A person on Fedora 43 or 44, or Debian 13, can install doskeep from two downloads, without the build tools.
- Every published package passed the same suites as a pull request, in the same container image.
- Updates do not arrive through `dnf` or `apt`: a person downloads each release again.
- Verifying a download needs `sha256sum`, and the `gh` command for the attestation; a person without them trusts GitHub's download.
- The `release` environment and the tag rules live on GitHub, outside the repository.
- The suites must stay able to build the packages from the tag, so a suite change that a released tag cannot meet blocks publishing that tag.
- A later ADR may add a package repository, such as COPR, beside the release files.

## Options considered

- **COPR, Fedora's build service:** updates through `dnf`, but an outside service builds and signs packages that the suites never tested, and it covers only the RPMs.
- **An apt repository on GitHub Pages:** needs a signing key kept in CI, and repository metadata kept current by hand or by another workflow.
- **GPG-signed packages:** the private key would have to live in CI as a secret, which ADR 5 rules out, or on the maintainer's machine, which makes every release a manual build.
- **Publishing without approval:** a pushed tag alone would publish; the approval gives the maintainer one last look before files that cannot change go out.
- **Building the packages in a separate job from the suites:** simpler, but the published files would not be the ones the suites installed and tested.
