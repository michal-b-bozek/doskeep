# Release workflow

Implemented 2026-12-04; not maintained: the code and its tests are current.

Publish doskeep's own packages, `doskeep` and `doskeep-runtime`, as RPM and deb files on a GitHub Release for each release tag, once the maintainer approves, as [ADR 18](../../../docs/adr/0018-publish-doskeeps-packages-as-release-files.md) decides.
The packages published are the ones the container suites built, installed and tested.

On GitHub, set up outside the repository: the `release` environment has the maintainer as its required reviewer and takes deployments only from `v*` tags and from `main`; only admins may create a `v*` tag, and nobody may move or delete one; Releases are immutable once published.

## Acceptance criteria

### The suites hand out what they tested

1. WHEN `tests/container/run <distro> <outdir>` is given an empty directory, THEN, once every step has passed, the suite's last step copies the two packages it built and installed there: `doskeep-<v>-1.fc43.noarch.rpm` and `doskeep-runtime-<v>-1.fc43.noarch.rpm` from Fedora, `doskeep_<v>_all.deb` and `doskeep-runtime_<v>_all.deb` from Debian.
   Test: by hand on 2026-12-04: each suite passed with an empty `<dir>`, which then held exactly those two packages; the v0.1.0 run's suite jobs uploaded the same four.
2. WHEN no output directory is given, THEN the suites behave as before and nothing leaves the container; step 19 says so.
   Test: `mise run test:container` and `mise run test:container:deb`, step 19.
3. IF the output directory is missing, not a directory, not empty, or its path holds `:` or `,`, THEN the driver exits 2, names the directory, and starts no container.
   Test: by hand on 2026-12-04: a missing path, a non-empty directory and a third argument each exited 2 with a message naming the problem, and no container started.
4. IF a step fails, THEN no package is copied to the output directory, since the copy is the last step.
   Test: by hand on 2026-12-04: in both bodies, `main` calls `step_handout` last.
5. The output directory is the only writable mount, at `/out`, with the same private SELinux label as the checkout's copy.
   Test: by hand on 2026-12-04: `tests/container/run` mounts the copy `:ro,Z` and the output directory `/out:Z`, and nothing else.

### Release notes

6. WHEN `scripts/release-notes <version>` runs, THEN it prints the body of `CHANGELOG.md`'s `## [<version>] - <date>` section, without its heading, the next section, or the reference links at the bottom.
   Test: `tests/unit/test_release_notes.py` `test_the_section_is_printed_without_its_heading`, `test_the_next_sections_heading_is_not_included`, `test_the_reference_links_are_not_included`
7. IF the changelog has no section for the version, or the section is empty, THEN it exits 65 and says which; IF the version is not plain `X.Y.Z` or the arguments are wrong, THEN it exits 2; IF the changelog cannot be read, THEN it exits 66.
   Test: `tests/unit/test_release_notes.py` `test_a_missing_version_fails`, `test_a_missing_version_names_the_version`, `test_an_empty_section_fails`, `test_a_wrong_argument_is_refused`, `test_a_missing_changelog_fails`
8. The changelog holds notes for the version `pyproject.toml` states.
   Test: `tests/unit/test_release_notes.py` `test_the_shipped_changelog_has_notes_for_the_current_version`

### The workflow

9. WHEN a tag `v*` is pushed, THEN `.github/workflows/release.yml` runs for that tag; WHEN it is started by hand from `main` with a `tag` input, THEN it runs for the named tag, and the suites check out that tag, not `main`.
   Test: by hand on 2026-12-04: run 47428715038, dispatched from `main` for v0.1.0; both suite jobs checked out `refs/tags/v0.1.0`.
10. IF the tag is not `vX.Y.Z`, does not exist, is not on `main`, differs from the version in `pyproject.toml` at the tag, or has no notes in its changelog, THEN the check job fails and nothing else runs.
    Test: by hand on 2026-12-04: run 47429525345, for `v0.0.9`, failed in the check job with "there is no tag v0.0.9", and the suites and publish were skipped.
11. The publish job runs only once the check and both suites have passed and the maintainer has approved it in the `release` environment.
    Test: by hand on 2026-12-04: in run 47428715038, publish waited for Review deployments after the check and both suites passed, and ran once the maintainer approved.
12. IF the downloaded files are not exactly the four packages for the tag's version, THEN publish fails before writing anything; a game package is never published.
    Test: by hand on 2026-12-04: the packages step compares the downloaded names with the four expected ones and fails on any difference, before the attestations and the Release.
13. WHEN publish runs, THEN it creates the Release for the tag in one step, titled `doskeep <version>`, with the release notes, the four packages and `SHA256SUMS`, and each package carries a build provenance attestation.
    Test: by hand on 2026-12-04: run 47428715038 published the immutable Release `doskeep 0.1.0` with the 0.1.0 notes, the four packages and `SHA256SUMS`; downloaded, `sha256sum -c SHA256SUMS` passed and `gh attestation verify <file> --repo michal-b-bozek/doskeep` passed for each package.
14. IF a Release for the tag already exists, THEN the check job fails and nothing else runs; publish checks again before it attests anything, so a refused run writes nothing.
    Test: by hand on 2026-12-04: run 47430327260, for v0.1.0 after its Release, failed in the check job with "a Release for v0.1.0 already exists", and the suites and publish were skipped.
    Before this check moved into the check job, run 47429538780 had built and attested the packages, and only its release step refused; the Release stayed unchanged.
15. The workflow's token has no permissions by default; only publish may write, with `contents`, `id-token` and `attestations`; every checkout sets `persist-credentials: false`, every action is pinned by commit, every job has a timeout, and runs for one tag never cancel each other.
    Test: `mise run lint` (actionlint and `zizmor --pedantic`), and by hand on 2026-12-04: `permissions: {}` at the top, write permissions only in publish, `persist-credentials: false` on both checkouts, every action pinned by commit, a timeout on each of the three jobs, and `cancel-in-progress: false`.

### Documentation

16. CONTRIBUTING.md's Releases says what happens after the push, how to approve, and what to do when publishing fails; the README and the tutorial give the install path from the Releases page and how to verify a download; SECURITY.md says how to verify one.
    Test: by hand on 2026-12-04: read CONTRIBUTING.md's Releases, the README, the tutorial's first step and SECURITY.md.

## Out of scope

- A package repository, such as COPR or apt, and GPG signatures (ADR 18).
- Packages for other distributions or releases than Fedora 43 and Debian 13.
