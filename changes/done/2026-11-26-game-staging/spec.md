# Game staging

Implemented 2026-11-26; not maintained: the code and its tests are current.

`builder.py` turns a recipe and the media a person supplies into a staged tree that either package format can wrap: it finds the game in the media, unpacks it safely, and writes the files a game package holds.
It knows nothing of RPM or Debian, so one staging pass serves both, and it never uses the network ([ADR 13](../../../docs/adr/0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)).

The pull request that builds it edits [Media](../../../docs/reference/recipes.md#media) and [Icons](../../../docs/reference/recipes.md#icons) in the recipe reference.
No reference page describes the staged tree or `game.ini` yet, so this spec says what they hold.

## Acceptance criteria

### Reading the media

1. The media is a directory, a disc image (`.iso`, `.cue`, `.bin` or `.img`) or an archive: `.zip`, `.tar` and its compressed forms, and, through `7z`, `.7z`, `.rar`, `.lha`, `.arj` and `.cab`.
   Test: `tests/unit/test_builder.py` `test_extract_copies_a_directory`, `test_extract_places_a_bare_disc_image`, `test_extract_unpacks_a_zip_and_a_tar`
2. IF an archive member would land outside the unpacking folder, THEN the build fails; WHEN a member's name merely contains `..`, such as `V1..0`, THEN it is kept; WHEN a member's name is absolute, THEN it lands inside the folder.
   Test: `tests/unit/test_builder.py` `test_extract_refuses_a_member_that_would_escape`, `test_extract_keeps_a_zip_member_whose_name_merely_contains_dots`, `test_extract_contains_an_absolute_member`
3. IF the media is missing, of an unknown format or damaged, or needs a `7z` that is not installed, THEN the build fails with one error that says what to do.
   Test: `tests/unit/test_builder.py` `test_extract_reports_an_unknown_format_and_missing_media`, `test_extract_reports_a_damaged_archive`, `test_extract_reports_an_archive_damaged_mid_stream`, `test_a_7z_archive_without_7z_says_what_it_needs`
4. DOS paths in a recipe match the media ignoring case, and a pattern that matches several directories picks the first in sorted order; without `media.root`, the directory that becomes C: is the one that holds the program the recipe runs.
   Test: `tests/unit/test_builder.py` `test_media_root_matches_ignoring_case_and_picks_the_same_one`, `test_locate_disc_image_matches_ignoring_case`, `test_locate_tree_root_follows_the_program`, `test_the_icon_is_found_ignoring_case`
5. IF the program the recipe runs is not in the media, THEN the build fails and says so.
   Test: `tests/unit/test_builder.py` `test_locate_tree_root_says_when_the_program_is_absent`
6. WHEN a CD-ROM game's media holds several disc images, THEN a `.cue` file wins; WHEN it is a `.cue` file, THEN the package holds it and exactly the track files its `FILE` lines name, found beside it.
   Test: `tests/unit/test_builder.py` `test_locate_disc_image_prefers_a_cue_sheet`, `test_extract_places_a_cue_sheet_with_the_tracks_it_names`, `test_staging_a_cue_rip_keeps_the_tracks_with_the_sheet`
7. IF a track a `.cue` file names is missing, lies outside its folder, or matches two files ignoring case, THEN the build fails.
   Test: `tests/unit/test_builder.py` `test_extract_refuses_a_cue_sheet_whose_track_is_missing`, `test_extract_refuses_a_cue_sheet_naming_a_file_in_another_folder`, `test_extract_refuses_a_cue_track_that_matches_two_files_ignoring_case`, `test_staging_a_cue_rip_whose_track_is_missing_fails_the_build`
8. A diskette image, a `.img` or `.ima` file of a standard diskette size, and a Media Descriptor `.mds` image are never taken for a disc image.
   IF one is the media itself, or a CD-ROM game's media holds no other disc image, THEN the build fails, names the images it skipped and says what to give instead.
   Test: `tests/unit/test_builder.py` `test_a_diskette_sized_image_is_a_diskette`, `test_an_mds_image_is_not_a_disc_image`, `test_a_bare_diskette_image_is_refused`, `test_a_bare_mds_image_is_refused`, `test_locate_disc_image_refuses_a_diskette_image`, `test_locate_tree_root_refuses_media_of_only_diskette_images`
9. IF the media cannot be read or copied, or the work folder cannot be made, THEN the build fails with an error naming the path.
   Test: `tests/unit/test_builder.py` `test_media_that_cannot_be_read_is_a_build_error_naming_the_source`, `test_a_directory_that_cannot_be_copied_is_a_build_error`, `test_a_destination_that_cannot_be_made_is_a_build_error`, `test_a_staging_failure_is_a_build_error_naming_the_work_tree`
10. Names taken from media are shown with line breaks and control characters replaced, so a crafted file name cannot forge a line of output.
    Test: `tests/unit/test_builder.py` `test_printable_cannot_forge_a_line`

### The staged tree

11. WHEN a game is staged, THEN the tree holds the game's files under `payload/`, `game.ini`, `dosbox.conf`, the desktop entry `doskeep-<id>.desktop`, the AppStream file `io.github.michal_b_bozek.doskeep.<id>.metainfo.xml`, the man page `doskeep-<id>.6` and the icons, with folders at mode 0755 and files at 0644.
    Test: `tests/unit/test_builder.py` `test_staging_a_tree_game_lays_out_every_file`, `test_a_staged_tree_has_predictable_modes`
12. `game.ini` names the game, its media, and the installer, setup program and program to run, with their folders, as the recipe gives them.
    Test: `tests/unit/test_builder.py` `test_game_ini_for_a_tree_game`, `test_game_ini_for_a_disc_game`
13. `dosbox.conf` holds the recipe's profiles in the order named, then its own `dosbox_conf`, each part opened by a comment naming where it came from.
    IF a profile is not in the profile directory, THEN the build fails and lists the profiles there.
    Test: `tests/unit/test_builder.py` `test_profiles_come_in_order_then_the_recipes_own_block`, `test_an_unknown_profile_lists_the_real_ones`, `test_a_directory_named_like_a_profile_is_not_one`, `test_staging_composes_the_profiles_the_host_points_at`
14. The desktop entry starts `doskeep-<id>` and uses only registered menu categories, picked by the [genre](../../../docs/reference/recipes.md#genres).
    Test: `tests/unit/test_builder.py` `test_the_desktop_entry_starts_the_game_command`, `test_desktop_categories_use_only_registered_names`, `test_the_default_genre_is_simply_a_game`
15. The AppStream file is well formed whatever the recipe's text holds, and WHEN a recipe has no homepage, THEN it gets the repository's address.
    Test: `tests/unit/test_builder.py` `test_the_metainfo_is_well_formed_for_hostile_prose`, `test_a_recipe_without_a_homepage_gets_the_repository`
16. The man page is `doskeep-<id>(6)`, and the recipe's text cannot inject roff requests into it.
    Test: `tests/unit/test_builder.py` `test_the_man_page_heading_names_the_command_in_section_6`, `test_roff_escape_neutralises_requests_and_escapes`

### Icons

17. WHEN the recipe names an icon in the media that Pillow can read, THEN it is written as PNG files at the sizes [Icons](../../../docs/reference/recipes.md#icons) lists, never scaled up past the source but for the smallest.
    Test: `tests/unit/test_builder.py` `test_icons_are_rendered_without_upscaling`, `test_a_tiny_icon_still_gets_the_smallest_size`
18. WHEN the media gives no icon, THEN the recipe's own `icon.svg` becomes the scalable icon, and with neither the game gets the standard games icon; a missing or unreadable icon, or no Pillow, is not a build failure.
    Test: `tests/unit/test_builder.py` `test_staging_uses_the_recipes_own_svg_when_the_media_has_none`, `test_the_medias_icon_wins_over_the_recipes_svg`, `test_staging_falls_back_to_a_stock_icon`, `test_a_corrupt_png_falls_back_to_the_stock_icon`, `test_without_pillow_the_recipes_svg_is_still_the_icon`
19. IF a recipe's own icon breaks a rule in [Icons](../../../docs/reference/recipes.md#icons), such as holding a script or a link to another file, or being a symbolic link, THEN it is left out with a warning saying why.
    Test: `tests/unit/test_builder.py` `test_a_recipe_icon_that_is_not_a_plain_svg_is_refused_with_a_warning`, `test_an_svg_that_could_run_code_or_reach_another_file_is_refused`, `test_a_recipe_icon_that_is_a_symlink_is_refused`, `test_an_svg_tag_after_the_first_256_bytes_is_refused`

### Guards

20. No doskeep module imports a network library.
    Test: `tests/unit/test_no_network.py` `test_no_module_imports_a_network_library`, `test_the_guard_sees_a_network_import`
21. `.gitignore` covers every kind of media doskeep accepts, so none is committed by mistake.
    Test: `tests/unit/test_release_metadata.py` `test_git_ignores_every_kind_of_media`

## Out of scope

- Wrapping the tree in an RPM or a deb, and which licence a package declares for an icon.
- Reading the media for `doskeep inspect` and drafting a recipe from it, which come with that command.
