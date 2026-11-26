# Game launcher

Implemented 2026-11-26; not maintained: the code and its tests are current.

`doskeep-run <id>`, which every game's `doskeep-<id>` command runs, starts an installed game under DOSBox Staging ([ADR 9](../../../docs/adr/0009-target-dosbox-staging-rather-than-native-engines.md)).
It gives each player a writable copy of the game ([ADR 10](../../../docs/adr/0010-seed-a-writable-copy-rather-than-an-overlay-mount.md)), runs a CD-ROM game's own installer on its first launch ([ADR 11](../../../docs/adr/0011-run-the-games-own-installer-on-first-launch.md)), and keeps its log lines on standard error, apart from its results ([ADR 17](../../../docs/adr/0017-plain-text-logs-on-stderr-results-on-stdout.md)).
`data/base.conf` holds the DOSBox settings every game starts from.

The pull request that builds it adds [`docs/reference/commands.md`](../../../docs/reference/commands.md), with `doskeep-run`, its output and its exit statuses, and [`docs/reference/layout-and-configuration.md`](../../../docs/reference/layout-and-configuration.md), with the installed layout, `game.ini`, the per-user paths, the environment variables and the DOSBox configuration layers.
The criteria point to those pages for the rules.

## Acceptance criteria

### A launch

1. Each launch does the steps, and each flag has the effect, that [doskeep-run](../../../docs/reference/commands.md#doskeep-run) gives, edited with the code.
   Test: `tests/unit/test_launcher.py` `test_a_tree_game_runs_quietly_with_status_0`, `test_dosbox_starts_the_games_program_and_exits`
2. WHEN a game with no installer first runs, THEN its files are copied into the player's C: drive folder, made writable, once; the copy goes into a folder beside it, renamed into place when complete, so an interrupted copy is done again at the next launch.
   Test: `tests/unit/test_game.py` `test_seeding_copies_the_tree_writable_and_only_once`, `test_an_interrupted_seed_is_redone`, `test_a_failed_seed_leaves_no_drive`, `test_a_seed_another_live_run_is_copying_is_left_alone`; `tests/unit/test_launcher.py` `test_the_first_run_seeds_the_c_drive`
3. WHEN a CD-ROM game launches and its installer's marker is missing from C:, THEN the installer runs from the disc, mounted as D:, and the game runs once the marker is there.
   Test: `tests/unit/test_game.py` `test_a_disc_game_installs_first_then_plays`, `test_a_disc_games_drive_starts_empty`; `tests/unit/test_launcher.py` `test_a_disc_game_runs_its_installer_first`
4. IF an installer leaves no marker, THEN the launch fails with status 1, and the message names `--install` as the way to try again and `--reinstall` as the way to start over.
   Test: `tests/unit/test_launcher.py` `test_an_installer_that_leaves_no_marker_fails`
5. WHEN `--install` is given, THEN the installer runs again and the C: drive folder is kept; WHEN `--reinstall` is given, THEN the folder is erased first; WHEN both are given, THEN the folder is erased and then the installer runs.
   IF `--install` is given for a game with no installer, THEN the launch fails with a message.
   Test: `tests/unit/test_launcher.py` `test_install_reruns_the_installer_and_keeps_the_drive`, `test_reinstall_erases_the_drive_and_starts_again`, `test_reinstall_reruns_a_disc_games_installer`, `test_install_with_reinstall_erases_the_drive_then_installs`, `test_install_fails_for_a_game_without_an_installer`
6. WHEN `--setup` is given, THEN the game's setup program runs, and `--install` is ignored.
   IF the game has no setup program, its installer has not run yet, or `--reinstall` is also given for a game with an installer, THEN the launch is refused, and before the installer has run the message says to start the game once first.
   Test: `tests/unit/test_launcher.py` `test_setup_runs_the_setup_program`, `test_setup_before_the_installer_has_run_is_refused`, `test_a_dry_run_of_setup_before_the_installer_has_run_is_refused`, `test_reinstall_with_setup_is_refused_when_the_installer_must_run_first`, `test_reinstall_with_setup_reseeds_a_tree_game_and_runs_setup`; `tests/unit/test_game.py` `test_setup_wins_over_install`
7. IF a launch cannot run, in any of the six cases the page lists, THEN it fails before `--reinstall` erases anything, so the saves are kept.
   Test: `tests/unit/test_launcher.py` `test_reinstall_keeps_the_saves_when_the_launch_cannot_run`, `test_reinstall_keeps_the_saves_when_dosbox_or_the_game_is_missing`

### DOSBox

8. DOSBox gets `--noprimaryconf --nolocalconf`, then `base.conf`, the game's `dosbox.conf` and the player's own file, as [DOSBox configuration layers](../../../docs/reference/layout-and-configuration.md#dosbox-configuration-layers) says, and never a file from the current folder.
   Test: `tests/unit/test_launcher.py` `test_dosbox_reads_no_config_of_its_own_and_the_base_first`, `test_the_players_own_config_layers_last`, `test_a_base_conf_in_the_working_directory_is_ignored`; `tests/unit/test_game.py` `test_the_configs_layer_base_then_game_then_player`
9. DOSBox gets the caller's environment, with the window class set to `doskeep-<id>` so the window groups with its menu entry, and a program whose name ends in `.bat` is started with `CALL`, so DOSBox exits when it ends.
   Test: `tests/unit/test_launcher.py` `test_dosbox_gets_the_window_class_and_the_callers_environment`; `tests/unit/test_game.py` `test_each_game_gets_its_own_window_class`, `test_only_a_batch_file_is_called_so_dosbox_exits_after_it`, `test_a_percent_reaches_the_command_line_unchanged`
10. `data/base.conf` holds only defaults that suit every early-1990s DOS game, and sets no CPU speed.
    Test: by hand: check every setting against DOSBox Staging 0.82.2 as Fedora 43 ships it.

### Flags that start nothing

11. WHEN `--dry-run` is given, THEN `doskeep-run` prints what would run and the DOSBox command line, changes nothing, and needs no DOSBox.
    Test: `tests/unit/test_launcher.py` `test_dry_run_prints_the_command_and_changes_nothing`; `tests/unit/test_game.py` `test_a_dry_run_plan_touches_nothing_and_needs_no_dosbox`
12. WHEN `--where` is given, THEN `doskeep-run` prints the C: drive folder as the dry run reports it, reading only `HOME` and `XDG_DATA_HOME`, needing no installed game, and starting nothing.
    Test: `tests/unit/test_launcher.py` `test_where_prints_the_drive_the_dry_run_reports_and_nothing_else`, `test_where_needs_no_other_setting_and_no_installed_game`, `test_where_reports_an_unusable_home`; `tests/unit/test_config.py` `test_drive_c_reads_only_the_data_home`

### Failures and output

13. IF the id is not a game id, THEN it is refused before any file is read or touched.
    Test: `tests/unit/test_launcher.py` `test_an_id_that_is_a_path_is_refused_before_anything_is_touched`, `test_where_refuses_an_id_that_is_not_a_path_component`
14. IF the game is not installed, its `game.ini` is broken or names another game, or DOSBox is missing or exits with a non-zero status, THEN the launch fails with status 1 and one line on standard error.
    Test: `tests/unit/test_launcher.py` `test_an_unknown_game_is_one_line_and_status_1`, `test_a_missing_dosbox_is_reported`, `test_a_failing_dosbox_is_status_1`; `tests/unit/test_game.py` `test_an_unknown_game_lists_the_installed_ones`, `test_a_broken_game_ini_is_named`, `test_a_game_ini_naming_another_game_is_refused`
15. Results go to standard output; log messages and errors go to standard error as plain text, one line each, at the level `DOSKEEP_LOG_LEVEL` sets, or `info` with `--verbose`.
    Test: `tests/unit/test_log.py` `test_a_message_is_one_plain_line_naming_the_program_and_level`, `test_the_logs_go_to_stderr_by_default`, `test_verbose_means_info_whatever_is_set`, `test_an_exception_stays_on_the_same_line`; `tests/unit/test_launcher.py` `test_verbose_or_the_level_setting_shows_info_on_stderr`, `test_the_level_error_hides_warnings`
16. IF a setting is bad, THEN the command fails with status 1 before anything happens; a usage error exits 2, and Ctrl+C exits 130.
    Test: `tests/unit/test_launcher.py` `test_a_bad_setting_fails_before_anything_happens`, `test_a_usage_error_exits_2`, `test_ctrl_c_is_status_130`, `test_system_exit_is_not_caught`
17. IF an unexpected error occurs, THEN it is one line with status 1, and `--verbose` adds the traceback; output nobody reads ends the command quietly with status 1, and output that cannot be written is reported once.
    Test: `tests/unit/test_launcher.py` `test_an_unexpected_error_is_one_line_and_status_1`, `test_verbose_adds_the_traceback_of_an_unexpected_error`, `test_an_error_with_no_message_has_no_trailing_colon`; `tests/unit/test_command.py` `test_output_nobody_reads_is_dropped_quietly`, `test_output_that_cannot_be_written_is_an_error`, `test_an_error_already_reported_is_not_reported_again`, `test_a_closed_standard_output_has_nothing_to_flush`
18. The help is plain text, and the man page documents exactly the flags `doskeep-run` has.
    Test: `tests/unit/test_launcher.py` `test_help_is_plain_text`, `test_the_man_page_documents_exactly_the_flags_doskeep_run_has`

## Out of scope

- The `doskeep` command, which builds the packages.
- Named DOSBox profiles, which come with the first recipe that needs one.
