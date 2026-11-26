# Game packages

Implemented 2026-11-26; not maintained: the code and its tests are current.

`doskeep.packaging` wraps a staged tree in an RPM, with `rpmbuild`, or a deb, with `dpkg-deb`, one module per format, so a game installs, upgrades and uninstalls like any other package ([ADR 8](../../../docs/adr/0008-build-distribution-packages-rather-than-extend-game-data-packager.md)).
A game package holds data its owner may not pass on, so it is marked as proprietary game data ([ADR 3](../../../docs/adr/0003-licence-and-contributions.md)), and its command starts with `doskeep-` ([ADR 12](../../../docs/adr/0012-prefix-game-commands-with-doskeep.md)).

The pull request that builds it edits [Icons](../../../docs/reference/recipes.md#icons) in the recipe reference and adds to ADR 3 that a shipped recipe's icon stays MIT inside a game package.
No reference page describes the installed layout yet, so this spec names the paths.

## Acceptance criteria

### Choosing the format

1. The formats are `rpm` and `deb`.
   WHEN no format is asked for, THEN it is deb when `ID`, or a word of `ID_LIKE`, in `/etc/os-release` is `debian` or `ubuntu`, and RPM otherwise, including when that file cannot be read.
   Test: `tests/unit/test_packaging.py` `test_the_format_names_are_the_two_formats`, `test_the_native_format_comes_from_os_release`, `test_an_unreadable_os_release_means_rpm`
2. IF the format's build tool is missing, or a deb's version is one dpkg refuses, THEN the build fails before the media is unpacked, and a missing tool's error names the package that provides it.
   Test: `tests/unit/test_packaging.py` `test_a_missing_tool_is_reported_before_the_media_is_unpacked`, `test_a_version_dpkg_refuses_is_reported_before_the_media_is_unpacked`; `tests/unit/test_packaging_rpm.py` `test_a_missing_build_tool_names_the_package`; `tests/unit/test_packaging_deb.py` `test_a_missing_dpkg_deb_says_where_it_comes_from`, `test_a_version_dpkg_refuses_is_named_before_the_build`

### What a package holds

3. Each game package is `doskeep-game-<id>`, built for every architecture, depends on a `doskeep-runtime` at least as new as the doskeep that built it, and carries the recipe's licence, `LicenseRef-Proprietary-Game-Data` unless the recipe sets another.
   Test: `tests/unit/test_packaging_rpm.py` `test_the_spec_names_the_package_paths_and_dependency`; `tests/unit/test_packaging_deb.py` `test_control_carries_the_fields_dpkg_and_apt_read`
4. The game's files go to `/usr/share/doskeep/games/<id>/`, its command to `/usr/bin/doskeep-<id>` in an RPM and `/usr/games/doskeep-<id>` in a deb, as Debian Policy 11.11 asks, its man page to section 6, its desktop entry to `/usr/share/applications/`, its AppStream file to `/usr/share/metainfo/`, and its icons to `/usr/share/icons/hicolor/`.
   Test: `tests/unit/test_packaging_rpm.py` `test_the_spec_names_the_package_paths_and_dependency`, `test_no_icon_line_without_icons`; `tests/unit/test_packaging_deb.py` `test_the_layout_puts_the_command_in_usr_games`, `test_the_layout_carries_a_recipes_scalable_icon`, `test_no_icon_directory_without_icons`
5. `%` is escaped in every value RPM parses, so a summary such as `costs %version dollars` reaches the package as written.
   Test: `tests/unit/test_packaging_rpm.py` `test_rpm_escape_doubles_every_percent`, `test_the_spec_escapes_every_value_rpm_parses`
6. A deb's description cannot start another control field, and the package holds the documents Debian requires, its compressed files carrying no timestamp.
   Test: `tests/unit/test_packaging_deb.py` `test_the_description_body_is_indented_and_blank_lines_are_dots`, `test_the_description_cannot_start_another_field`, `test_the_documents_debian_requires_are_shipped`, `test_the_gzipped_files_carry_no_timestamp`, `test_installed_size_counts_whole_kib_per_file`, `test_the_copyright_names_who_holds_the_rights`
7. Changelog dates are written in English in the form each format asks for, whatever the locale.
   Test: `tests/unit/test_packaging_rpm.py` `test_the_changelog_date_is_the_fixed_english_form`, `test_the_changelog_date_names_each_weekday`, `test_the_changelog_date_names_each_month`; `tests/unit/test_packaging_deb.py` `test_the_changelog_date_is_rfc_2822_in_english`
8. WHEN a package holds the icon of a recipe doskeep ships, THEN it also names MIT for that icon: the RPM licence adds `AND MIT` and the RPM carries `LICENSE.icon`, and the deb copyright file has a stanza for the icon; WHEN the icon is beside any other recipe, THEN no MIT is claimed.
   Test: `tests/unit/test_packaging_rpm.py` `test_the_licence_adds_mit_only_for_a_shipped_recipes_icon`, `test_the_spec_names_mit_only_when_a_shipped_recipes_icon_is_packaged`, `test_the_icon_licence_file_holds_doskeeps_own_licence`; `tests/unit/test_packaging_deb.py` `test_the_copyright_says_a_shipped_recipes_icon_is_mit`, `test_the_icon_stanza_holds_doskeeps_own_licence`, `test_the_copyright_names_no_mit_for_an_icon_doskeep_does_not_ship`

### Building

9. WHEN a build succeeds, THEN the package is in the output folder and the build folder is removed, even for read-only media; WHEN the build folder is kept, THEN the log says where.
   Test: `tests/unit/test_packaging.py` `test_an_rpm_build_runs_rpmbuild_and_copies_the_package_out`, `test_a_deb_build_runs_dpkg_deb_into_the_output_directory`, `test_a_build_from_read_only_media_leaves_nothing_behind`, `test_keep_leaves_the_build_tree_where_the_log_says`
10. IF the output folder is a file or cannot be written, or the build tool cannot start or fails, THEN the build fails with one error.
    Test: `tests/unit/test_packaging.py` `test_an_outdir_that_is_a_file_is_a_build_error`, `test_an_unwritable_outdir_is_a_build_error`, `test_a_build_tool_that_cannot_start_is_a_build_error`; `tests/unit/test_packaging_rpm.py` `test_a_failed_rpmbuild_is_a_build_error`; `tests/unit/test_packaging_deb.py` `test_a_failed_dpkg_deb_is_a_build_error`
11. The command that installs a package quotes its path for the shell where it needs quoting, and gives apt a path rather than a package name.
    Test: `tests/unit/test_packaging_rpm.py` `test_the_install_hint_quotes_a_path_for_the_shell`; `tests/unit/test_packaging_deb.py` `test_the_install_hint_gives_apt_a_path`
12. ADR 3 says that a shipped recipe's icon stays MIT inside a game package.
    Test: by hand: read ADR 3.

## Out of scope

- The `doskeep build` command that drives a build, and what it prints.
- doskeep's own packages, `doskeep` and `doskeep-runtime`.
