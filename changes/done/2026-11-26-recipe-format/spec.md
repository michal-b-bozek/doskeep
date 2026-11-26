# Recipe format

Implemented 2026-11-26; not maintained: the code and its tests are current.

`recipe.py` loads a recipe, the one place where data from outside the code enters doskeep, into typed values, and reports each bad field against its file and field.
`config.py` reads doskeep's settings from the environment once, into one frozen settings object, and fails before any side effect; recipe directories are layered and checked ([ADR 14](../../../docs/adr/0014-layer-recipe-directories-and-validate-them.md)), and a recipe holds no download address and no checksum ([ADR 13](../../../docs/adr/0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)).

The pull request that builds it adds [the recipe reference](../../../docs/reference/recipes.md), which holds the recipe format.
No reference page describes the settings yet, so this spec writes them in full.

## Acceptance criteria

### Finding a recipe

1. A recipe is a folder named after its `id` that holds `recipe.yaml`.
   WHEN a command names a recipe by its id, THEN doskeep looks in each recipe directory in turn and takes the first folder of that name that holds `recipe.yaml`; WHEN it names a folder or a `recipe.yaml` file, THEN doskeep takes it as given.
   Test: `tests/unit/test_recipe.py` `test_find_looks_a_name_up_as_a_folder_in_each_directory_in_turn`, `test_find_takes_a_name_only_as_a_folder_holding_recipe_yaml`, `test_find_takes_a_recipe_folder_as_given`, `test_find_takes_a_recipe_file_as_given`
2. IF a recipe's folder is not named after its `id`, or its file is not named `recipe.yaml`, THEN loading it fails and names the file.
   Test: `tests/unit/test_recipe.py` `test_a_recipe_whose_folder_is_not_named_after_its_id_is_refused`, `test_a_recipe_file_not_named_recipe_yaml_is_refused`
3. IF no recipe directory holds the recipe named, THEN the error names every directory searched.
   Test: `tests/unit/test_recipe.py` `test_find_says_where_it_looked`
4. WHEN every recipe in a directory is loaded, THEN a recipe that fails is reported and the rest still load; a folder without `recipe.yaml` and a loose `.yaml` or `.yml` file are each reported too.
   Test: `tests/unit/test_recipe.py` `test_load_all_keeps_going_past_a_bad_recipe`, `test_load_all_reports_a_folder_without_a_recipe_and_a_loose_yaml_file`

### Fields

5. The fields, their defaults and what each means are as [the recipe reference](../../../docs/reference/recipes.md) says, edited with the code; a recipe with only the required fields takes every default.
   Test: `tests/unit/test_recipe.py` `test_a_minimal_recipe_loads_with_every_default`, `test_a_disc_game_loads`, `test_profiles_may_be_a_list_or_one_name`, `test_a_literal_dosbox_conf_block_loads`
6. IF a recipe has a field, or a key inside a block, that the page does not list, THEN it is refused as an unknown field.
   `source.url`, `source.sha256` and `checksum` are refused this way, since no recipe holds a download address or a checksum.
   Test: `tests/unit/test_recipe.py` `test_an_unknown_field_is_refused`
7. IF a required field, `run.exec` included, is missing or blank, THEN the error names it.
   Test: `tests/unit/test_recipe.py` `test_a_required_field_left_out_or_blank_is_named`, `test_run_exec_is_required`
8. IF an `id`, a `version` or a profile name, each of which becomes part of a path or a package name, does not match its safe pattern, THEN the recipe is refused.
   Test: `tests/unit/test_recipe.py` `test_an_id_that_is_not_a_safe_name_is_refused`, `test_a_version_a_package_cannot_carry_is_refused`, `test_a_bad_profile_list_is_refused`
9. IF a CD-ROM game has no `media.image` or no installer, an installer has no `exec` or no `marker`, or a game with no disc has an installer, THEN the recipe is refused.
   Test: `tests/unit/test_recipe.py` `test_a_disc_game_needs_an_image_and_an_installer`, `test_an_install_block_needs_its_program_and_marker`, `test_a_tree_game_with_an_installer_is_refused`
10. A text field holds text: a plain whole number is read as the text it is written as.
    IF a list, a block, `yes` or an unquoted decimal number stands where text belongs, THEN the recipe is refused.
    Test: `tests/unit/test_recipe.py` `test_a_whole_number_where_text_belongs_is_read_as_text`, `test_a_number_yaml_1_1_would_rewrite_reaches_text_as_written`, `test_a_decimal_number_where_text_belongs_is_refused`, `test_a_value_of_the_wrong_shape_is_named`
11. IF `maturity` is `plays` or `verified` and `provenance.verified-by` names nobody, or `maturity` is not one of the four values, THEN the recipe is refused.
    Test: `tests/unit/test_recipe.py` `test_a_claim_that_someone_played_it_must_say_who`, `test_an_answer_that_names_nobody_is_not_a_name`, `test_an_unknown_maturity_is_refused`
12. IF `dosbox_conf` is written in YAML's folded form, THEN the recipe is refused, since DOSBox would ignore everything after its first section header.
    Test: `tests/unit/test_recipe.py` `test_a_folded_dosbox_conf_is_refused`
13. Every error names the recipe file by its whole path, then the field.
    IF the file is missing or unreadable, is not valid YAML, or does not hold a recipe, THEN the error names the file.
    Test: `tests/unit/test_recipe.py` `test_an_error_names_the_file_by_its_whole_path`, `test_a_missing_or_unreadable_file_is_reported`, `test_an_impossible_date_is_invalid_yaml`, `test_a_file_that_is_not_a_recipe_is_reported`

### Settings

14. Only `config.py` reads the environment, once, when a command starts, into a frozen settings object that the rest of the code takes as a value.
    Test: `tests/unit/test_config.py` `test_no_module_but_config_reads_the_environment`, `test_the_guard_sees_every_way_of_reading_the_environment`
15. WHEN nothing is set, THEN recipes are searched in `recipes` in the current folder, then `/usr/share/doskeep/recipes`; profiles are read from `data/profiles` in the current folder if it exists, else `/usr/share/doskeep/profiles`; games are looked up in `/usr/share/doskeep/games`; the base config is `/usr/share/doskeep/base.conf`; DOSBox is `dosbox`; the log level is `warning`; and the games' C: drives and the players' own settings are under `~/.local/share` and `~/.config`.
    Test: `tests/unit/test_config.py` `test_nothing_set_gives_the_defaults`
16. WHEN `DOSKEEP_RECIPE_DIR` is set, THEN its directories, separated by `:`, are searched first, in the order given, and a directory named twice is searched once; `DOSKEEP_PROFILE_DIR` replaces the profile directory; `DOSKEEP_GAMES_DIR`, `DOSKEEP_BASE_CONF`, `DOSKEEP_DOSBOX` and `DOSKEEP_LOG_LEVEL` replace their defaults; `XDG_DATA_HOME` and `XDG_CONFIG_HOME` move the per-user paths, and a relative one is ignored.
    A variable set to an empty value counts as unset.
    Test: `tests/unit/test_config.py` `test_recipe_dirs_come_first_and_keep_the_packaged_ones`, `test_one_directory_under_two_spellings_is_searched_once`, `test_the_profile_dir_setting_replaces_the_search`, `test_each_simple_setting_is_read`, `test_the_log_level_is_read`, `test_a_relative_xdg_directory_is_ignored`, `test_a_blank_recipe_dir_is_unset`
17. IF a `DOSKEEP_RECIPE_DIR` entry or `DOSKEEP_PROFILE_DIR` is not a directory, `DOSKEEP_LOG_LEVEL` is not `debug`, `info`, `warning` or `error`, a `~` names no user, or there is no home folder, THEN reading the settings fails with a message naming the variable, before any side effect.
    Test: `tests/unit/test_config.py` `test_a_recipe_dir_that_is_not_a_directory_is_refused`, `test_a_recipe_dir_of_separators_only_is_refused`, `test_a_profile_dir_that_is_not_a_directory_is_refused`, `test_a_bad_log_level_names_the_variable`, `test_a_tilde_naming_no_user_is_refused_naming_the_variable`, `test_no_home_at_all_is_refused_naming_home`
18. The packager of a game package is `Name <email>`: each half comes from `DEBFULLNAME` and `DEBEMAIL`, then `NAME` and `EMAIL`, then `git config`, and is `doskeep <doskeep@localhost>` when either half is still missing.
    IF a name or address holds a line break, THEN it is refused.
    Test: `tests/unit/test_config.py` `test_the_debian_variables_name_the_packager`, `test_name_and_email_come_next`, `test_git_fills_in_what_the_environment_leaves_out`, `test_an_unidentified_machine_gets_the_placeholder`, `test_an_identity_with_a_line_break_is_refused`
19. The settings also hold the two that only a later config check uses: WHEN the current folder holds `data/base.conf` and `DOSKEEP_BASE_CONF` is unset, THEN that file is the base config to check; and the environment DOSBox is run in for that check has `SDL_VIDEODRIVER=offscreen`.
    Test: `tests/unit/test_config.py` `test_validate_checks_a_checkouts_base_conf_unless_one_is_set`, `test_the_probe_environment_forces_a_headless_video_driver`

### Guards

20. A guard pins which doskeep modules each module may import, so the library never reaches the command-line adapters.
    Test: `tests/unit/test_imports.py` `test_a_module_imports_only_what_its_rule_allows`, `test_every_module_has_a_rule`
21. Every Python source file starts with its SPDX header.
    Test: `tests/unit/test_release_metadata.py` `test_every_source_file_under_src_starts_with_the_spdx_header`

## Out of scope

- Using a recipe: staging, packaging and the commands come in later changes.
- The fields `doskeep inspect --draft` leaves as `TODO`, which come with that command.
