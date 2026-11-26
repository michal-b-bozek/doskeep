# The doskeep command

Implemented 2026-11-26; not maintained: the code and its tests are current.

`doskeep` is the command that builds game packages and helps a person write recipes: `build`, `inspect`, `validate` and `list`.
It is a thin adapter over the library, like `doskeep-run`, and offers no way to download media ([ADR 13](../../../docs/adr/0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)).

The pull request that builds it adds the `doskeep` sections to [the commands reference](../../../docs/reference/commands.md), adds a Drafts section to [the recipe reference](../../../docs/reference/recipes.md), and adds `src/doskeep/AGENTS.md`.
The criteria point to those sections for the rules.

## Acceptance criteria

### build

1. `doskeep build RECIPE --source MEDIA` behaves as [doskeep build](../../../docs/reference/commands.md#doskeep-build) says, edited with the code.
   WHEN it succeeds, THEN it prints the package, the command that installs it and the command that plays the game.
   Test: `tests/unit/test_cli.py` `test_build_prints_the_package_and_how_to_install_and_play_it`, `test_build_takes_the_format_and_the_directory`, `test_build_uses_the_profile_directory`
2. `--source` is the only way to supply media.
   IF it is left out, THEN that is a usage error with status 2; IF the path it names does not exist, THEN the error includes the recipe's `source.hint`.
   Test: `tests/unit/test_cli.py` `test_a_usage_error_exits_2`, `test_missing_media_is_reported_with_the_recipes_hint`
3. WHEN the recipe is marked `untested`, THEN `build` warns, says to set `maturity: builds` once it builds, and builds it anyway.
   Test: `tests/unit/test_cli.py` `test_building_an_untested_recipe_warns_but_builds`
4. IF the recipe is unknown, a build tool is missing, or the media cannot be copied, THEN `build` reports it on one line with status 1.
   Test: `tests/unit/test_cli.py` `test_an_unknown_recipe_is_reported`, `test_a_missing_build_tool_is_one_line_and_status_1`, `test_media_that_cannot_be_copied_is_one_line_and_status_1`
5. The help says that doskeep never uses the network.
   Test: `tests/unit/test_cli.py` `test_help_says_doskeep_never_uses_the_network`

### inspect

6. `doskeep inspect MEDIA` reports what the media holds, as [doskeep inspect](../../../docs/reference/commands.md#doskeep-inspect) says: the files and their size, the disc images, the programs as candidates for `run.exec` and, beside a disc image, `install.exec`, and the names at the top level.
   Test: `tests/unit/test_cli.py` `test_inspect_reports_discs_programs_and_the_top_level`, `test_inspect_offers_only_run_exec_without_a_disc_image`, `test_inspect_says_how_many_top_level_entries_it_left_out`, `test_inspect_counts_a_single_file_in_the_singular`; `tests/unit/test_builder.py` `test_survey_separates_disc_images_from_programs`, `test_survey_records_every_size_and_directory`
7. IF a name in the media holds a line break or a control character, or cannot be encoded, THEN it is shown with a replacement character, so it cannot fake a line of the report.
   Test: `tests/unit/test_cli.py` `test_a_media_name_cannot_write_lines_into_the_report`, `test_inspect_survives_names_it_cannot_encode`
8. IF the media is a diskette image or a `.mds` image, THEN `inspect` refuses it, as `build` does; WHEN the media holds one beside a disc image or a program, THEN the report names it and says why doskeep does not use it.
   Test: `tests/unit/test_cli.py` `test_inspect_says_a_diskette_image_cannot_be_used`, `test_inspect_says_an_mds_image_cannot_be_used`, `test_inspect_names_a_diskette_beside_a_program`, `test_inspect_names_an_mds_image_beside_a_program`, `test_inspect_names_a_diskette_beside_a_disc_image`
9. WHEN `inspect` ends, whether with a report or an error, THEN it removes the temporary folder it unpacked into, read-only media included.
   Test: `tests/unit/test_cli.py` `test_inspect_reports_missing_media_and_cleans_up`, `test_inspect_cleans_up_after_a_report_too`, `test_inspect_cleans_up_after_read_only_media`

### Drafts

10. WHEN `--draft` is given, THEN `inspect` prints only a recipe skeleton, which names the recipe and marks what it cannot know as [Drafts](../../../docs/reference/recipes.md#drafts) says.
    Test: `tests/unit/test_cli.py` `test_draft_prints_only_the_recipe`; `tests/unit/test_builder.py` `test_a_tree_draft_loads_once_its_todos_are_filled`, `test_a_drafted_id_drops_the_whole_media_suffix`, `test_a_disc_draft_asks_for_the_installer_marker_and_program`, `test_a_draft_invents_nothing_about_the_game`
11. IF a name in the media would break the draft's YAML, THEN the draft quotes it or leaves it out, so a name cannot add keys to the recipe.
    Test: `tests/unit/test_builder.py` `test_the_media_name_cannot_inject_keys_into_the_draft`, `test_a_name_that_cannot_be_written_is_not_drafted`, `test_a_drafted_id_stays_a_string`
12. IF a text field a person fills in is still just `TODO`, THEN the recipe is refused, and the error names every such field at once.
    Test: `tests/unit/test_recipe.py` `test_every_drafted_placeholder_is_named_at_once`, `test_a_drafted_placeholder_is_refused_in_every_text_field`, `test_a_finished_recipe_is_not_taken_for_a_draft`

### validate

13. `doskeep validate RECIPE...` checks the base config, then each recipe's composed DOSBox settings, against the installed DOSBox, as [doskeep validate](../../../docs/reference/commands.md#doskeep-validate) says, and checks every recipe named even after one fails.
    Test: `tests/unit/test_cli.py` `test_validate_checks_every_recipe_and_the_base_conf`, `test_a_recipe_that_does_not_load_fails_once_and_the_rest_still_run`, `test_validate_reads_a_checkouts_base_conf`
14. IF a config holds a setting, value or section DOSBox rejects, or a fault in its text the section lists, THEN that config fails, naming its file, or the profile the fault is in, and the exit status is 1.
    Test: `tests/unit/test_cli.py` `test_validate_fails_on_a_setting_dosbox_rejects_and_names_its_file`, `test_validate_reports_a_profile_that_does_not_exist`; `tests/unit/test_lint.py` `test_lint_names_unknown_settings_and_where_they_are`, `test_lint_reads_rejected_values_and_where_they_came_from`, `test_a_profile_fault_names_the_profile`, `test_static_problems_need_no_dosbox`
15. IF a config sets `cycles` under `[cpu]`, THEN it fails, naming the line and saying what to write instead, as the table in [`cycles`](../../../docs/reference/commands.md#cycles) gives.
    Test: `tests/unit/test_cli.py` `test_validate_fails_on_cycles_and_names_the_settings_that_replace_it`; `tests/unit/test_lint.py` `test_cycles_in_the_cpu_section_fails_saying_what_replaces_it`, `test_cycles_beside_cpu_cycles_is_one_failure_naming_what_it_hides`, `test_cycles_beside_only_cpu_cycles_protected_still_says_what_to_write`
16. WHEN a setting or value is only renamed, THEN `validate` warns and does not fail.
    Test: `tests/unit/test_cli.py` `test_validate_warns_about_renamed_settings_without_failing`; `tests/unit/test_lint.py` `test_lint_reports_renamed_settings_and_values`
17. doskeep trusts DOSBox's silence about a config only after DOSBox rejects a made-up setting.
    WHEN DOSBox cannot be run or stops partway, THEN the text checks still run and the line says so.
    Test: `tests/unit/test_lint.py` `test_lint_does_not_take_silence_for_approval`, `test_a_dosbox_that_stopped_early_is_not_a_clean_answer`; `tests/unit/test_cli.py` `test_without_dosbox_the_text_checks_still_run`, `test_a_truncated_check_says_so`
18. IF the base config is missing or unreadable, THEN `validate` warns.
    Test: `tests/unit/test_cli.py` `test_validate_says_when_the_base_conf_is_missing_or_unreadable`
19. IF a recipe's own icon breaks a rule a build would refuse it for, THEN `validate` fails that recipe and still checks its settings.
    Test: `tests/unit/test_cli.py` `test_validate_fails_on_a_recipe_icon_a_build_would_refuse`; `tests/unit/test_lint.py` `test_a_recipe_icon_problem_fails_the_recipe_and_its_config_is_still_checked`

### list

20. `doskeep list` lists the recipes doskeep can see, grouped by directory in search order, each with its maturity.
    IF a recipe does not load, or a recipe directory holds a folder with no `recipe.yaml` or a loose `.yaml` file, THEN it is named in a warning and skipped; IF no directory holds a recipe, THEN `list` fails, naming the directories it searched.
    Test: `tests/unit/test_cli.py` `test_list_groups_recipes_by_directory_in_precedence_order`, `test_one_bad_recipe_is_skipped_with_a_warning`, `test_list_says_recipes_are_folders`, `test_list_fails_when_there_are_no_recipes`

### Output

21. Results go to standard output, and log messages and errors to standard error, as [Output and exit statuses](../../../docs/reference/commands.md#output-and-exit-statuses) says; the help is plain text and offers no shell completion.
    Test: `tests/unit/test_cli.py` `test_verbose_shows_info_on_stderr_and_keeps_stdout_for_results`, `test_help_is_plain_and_offers_no_completion`
22. IF a setting is bad, THEN `doskeep` fails with one line naming the variable before anything happens; IF an error is unexpected, THEN it is one line with status 1, and `--verbose` adds the traceback.
    Test: `tests/unit/test_cli.py` `test_a_bad_setting_is_one_line_naming_the_variable`, `test_a_bad_log_level_fails_before_anything_happens`, `test_an_unexpected_error_in_doskeep_is_one_line_and_status_1`, `test_verbose_shows_the_traceback_of_an_error_before_logging`
23. WHEN nobody reads the output, THEN `doskeep` stops quietly with status 1; IF the output cannot be written, THEN that is reported once; WHEN standard output is closed, THEN that is no error.
    Test: `tests/unit/test_cli.py` `test_output_nobody_reads_ends_the_real_command_quietly`, `test_output_that_cannot_be_written_is_reported_once`, `test_a_closed_standard_output_is_no_error`

## Out of scope

- The recipes doskeep ships, and their profiles.
