# shellcheck shell=bash
# Shared steps and helpers for the end-to-end bodies, in-fedora and
# in-debian; sourced, never run.
#
# The body sets SUITE_OS (the os-release ID), SUITE_RUNNER (the driver that
# starts it), SUITE_MARKER (a file that proves the checkout is mounted at
# /src) and PLAYER_PATH (the PATH a player's game commands run with) before
# sourcing this file.
#
# The driver sets DOSKEEP_E2E_OUT, the mounted output directory, only when
# it was given one; step_handout copies doskeep's own packages there.
#
# Deliberately, this library calls exit: its fail, on_error and on_exit end
# the suite with 65 or 69, which is its whole job (see tests/AGENTS.md).

if [[ -n ${DOSKEEP_E2E_LIB:-} ]]; then
  return 0
fi
readonly DOSKEEP_E2E_LIB=loaded

readonly EX_DATAERR=65
readonly EX_UNAVAILABLE=69

readonly WORK=/work/doskeep
readonly SHARE=/usr/share/doskeep

# Set by step_preflight: SCRATCH is a fresh directory the EXIT trap removes,
# and the media, recipes, packages and test HOME live under it.
SCRATCH=""
MEDIA=""
RECIPES=""
OUT=""
TEST_HOME=""
# The game commands run as a player's would: under a HOME of their own, with
# the XDG directories at their defaults.
PLAYER=()
LOG=""

say() {
  printf '\n== %s ==\n' "$1"
}

note() {
  printf '  %s\n' "$1"
}

fail() {
  printf 'FAIL: %s\n' "$1" >&2
  exit "${2:-${EX_DATAERR}}"
}

unavailable() {
  fail "$1" "${EX_UNAVAILABLE}"
}

indent() {
  sed 's/^/  /'
}

# Show the end of the log, then fail.
fail_with_log() {
  tail -n 30 "${LOG}" | indent >&2
  fail "$@"
}

# Fail when `text` does not hold the fixed string `want`.
expect() {
  local text="$1" want="$2" why="$3"
  grep -qF -- "${want}" <<< "${text}" || fail "${why}: no '${want}' in the output"
}

cleanup() {
  if [[ -n ${LOG} ]]; then
    rm -f -- "${LOG}"
  fi
  if [[ -n ${SCRATCH} ]]; then
    rm -rf -- "${SCRATCH}"
  fi
}

# A command that fails outside a check is a wrong result too, so it exits
# 65; 65 and 69 from a check in a subshell pass through as they are. Only
# podman's own failure, seen by the driver, is 125 to 127.
on_error() {
  local status="$1" line="$2" command="$3"
  if ((status == EX_DATAERR || status == EX_UNAVAILABLE)); then
    exit "${status}"
  fi
  printf 'FAIL: line %s: %s exited %d\n' "${line}" "${command}" "${status}" >&2
  exit "${EX_DATAERR}"
}

# On exit, clean up. A status other than 0, 65 or 69 comes from a failure
# the ERR trap does not see, such as an unset variable under set -u or a
# ${VAR:?} expansion, and is a wrong result too, so it becomes 65.
on_exit() {
  local status="$1"
  cleanup
  if ((status != 0 && status != EX_DATAERR && status != EX_UNAVAILABLE)); then
    printf 'FAIL: the suite exited %d outside a check\n' "${status}" >&2
    exit "${EX_DATAERR}"
  fi
}

# On SIGINT or SIGTERM, clean up and end by the same signal, so whoever
# sent it sees the suite stopped by it.
on_signal() {
  local signal="$1"
  trap - EXIT INT TERM
  cleanup
  kill -s "${signal}" "$$"
}

install_traps() {
  set -o errtrace
  trap 'on_error "$?" "${LINENO}" "${BASH_COMMAND}"' ERR
  trap 'on_exit "$?"' EXIT
  trap 'on_signal INT' INT
  trap 'on_signal TERM' TERM
}

step_preflight() {
  say "0. inside a ${SUITE_OS:?} container"
  [[ -f /run/.containerenv ]] ||
    unavailable "this suite runs only inside the container 'tests/container/${SUITE_RUNNER:?}' starts"
  grep -qx "ID=${SUITE_OS}" /etc/os-release ||
    unavailable "this image is not ${SUITE_OS}"
  [[ -f /src/${SUITE_MARKER:?} ]] || unavailable "the checkout is not mounted at /src"
  LOG=$(mktemp -t doskeep-e2e-log.XXXXXX)
  SCRATCH=$(mktemp -d -t doskeep-e2e.XXXXXX)
  MEDIA="${SCRATCH}/media"
  RECIPES="${SCRATCH}/recipes"
  OUT="${SCRATCH}/out"
  TEST_HOME="${SCRATCH}/home"
  readonly SCRATCH MEDIA RECIPES OUT TEST_HOME
  PLAYER=(env -u XDG_DATA_HOME -u XDG_CONFIG_HOME HOME="${TEST_HOME}"
    PATH="${PLAYER_PATH:?the body sets PLAYER_PATH}")
  readonly PLAYER
  mkdir -p "${MEDIA}" "${RECIPES}" "${OUT}" "${TEST_HOME}"
  grep -E '^(NAME|VERSION)=' /etc/os-release | indent
}

step_copy_tree() {
  say "2. copying the checkout"
  # tar rather than cp -a: the checkout can carry ACLs and SELinux labels
  # that do not copy onto the container's overlay filesystem. Only what the
  # packages are built from is copied.
  mkdir -p "${WORK}"
  tar -C /src --exclude=__pycache__ -cf - \
    src data recipes debian doskeep.spec Makefile pyproject.toml README.md LICENSE NOTICE |
    tar -C "${WORK}" -xf - || unavailable "could not copy the checkout"
}

step_list() {
  say "5. doskeep list sees the installed recipes"
  local listed
  listed=$(cd /tmp && doskeep list) || fail "doskeep list failed"
  printf '%s\n' "${listed}" | indent
  expect "${listed}" "${SHARE}/recipes:" "doskeep list did not name the packaged directory"
  local id
  for id in dune dune2 polanie; do
    expect "${listed}" "  ${id} " "doskeep list left out ${id}"
  done
  if (cd /tmp && DOSKEEP_RECIPE_DIR=/nonexistent doskeep list) > /dev/null 2>&1; then
    fail "a DOSKEEP_RECIPE_DIR that is not a directory was accepted"
  fi
  expect_quiet_broken_pipe "doskeep list" doskeep list
}

# Run a command whose standard output is a pipe nobody reads, as `| head`
# leaves it once it has its line, and fail unless the command ends quietly
# with status 1. The pipe is a FIFO whose only reader is closed before the
# command starts, so its first write always meets a closed pipe.
expect_quiet_broken_pipe() {
  local what="$1"
  shift
  local fifo="${SCRATCH}/closed-pipe"
  local reader writer status=0
  mkfifo -- "${fifo}"
  # Opening the FIFO read-write does not block, and that reader lets the
  # write-only open succeed; closing it leaves the writer with no reader.
  exec {reader}<> "${fifo}"
  exec {writer}> "${fifo}"
  exec {reader}<&-
  rm -- "${fifo}"
  (cd /tmp && "$@") 1>&"${writer}" 2> "${LOG}" || status=$?
  exec {writer}>&-
  ((status == 1)) ||
    fail_with_log "${what} into a closed pipe exited ${status}, not 1"
  [[ ! -s ${LOG} ]] || fail_with_log "${what} into a closed pipe wrote to standard error"
  note "${what} into a closed pipe ends quietly with status 1"
}

# DOS batch files, with the CR LF line ends DOS expects.
dos_file() {
  local path="$1"
  shift
  mkdir -p -- "${path%/*}"
  printf '%s\r\n' "$@" > "${path}"
}

step_media() {
  say "6. making synthetic media"
  # The tree game: a directory inside a zip, as an installed game is often
  # handed around. GAME.BAT is what it runs; it leaves a file on C:.
  local tree="${SCRATCH}/tree/TREEGAME"
  dos_file "${tree}/GAME.BAT" '@echo off' 'echo the tree game ran> C:\PROOF.TXT'
  dos_file "${tree}/SETUP.BAT" '@echo off' 'echo setup ran> C:\SETUP.TXT'
  printf 'synthetic data, not a game\n' > "${tree}/GAME.DAT"
  (cd "${SCRATCH}/tree" && zip -qr "${MEDIA}/treegame.zip" TREEGAME) ||
    unavailable "could not make the tree game's zip"

  # The disc game: an ISO 9660 image whose installer copies the program to
  # C:, as a CD-ROM game's installer does.
  local disc="${SCRATCH}/disc"
  dos_file "${disc}/INSTALL.BAT" '@echo off' 'md C:\DISCGAME' \
    'copy D:\PLAY.BAT C:\DISCGAME\PLAY.BAT'
  dos_file "${disc}/PLAY.BAT" '@echo off' 'echo the disc game ran> C:\PLAYED.TXT'
  if ! xorriso -as mkisofs -quiet -V DOSKEEP_DISC -o "${MEDIA}/discgame.iso" \
    "${disc}" > "${LOG}" 2>&1; then
    fail_with_log "could not make the disc game's image" "${EX_UNAVAILABLE}"
  fi

  mkdir -p "${RECIPES}/treegame" "${RECIPES}/discgame"
  cat > "${RECIPES}/treegame/recipe.yaml" << 'RECIPE'
id: treegame
maturity: builds
name: Tree Game
summary: A synthetic tree game for doskeep's end-to-end suite
year: 1993
genre: Strategy
description: |
  Two DOS batch files and a data file, made by the test suite.
media:
  type: tree
setup:
  exec: SETUP.BAT
run:
  exec: GAME.BAT
dosbox_conf: |
  [cpu]
  cpu_cycles = 10000
  cpu_cycles_protected = auto
RECIPE

  cat > "${RECIPES}/discgame/recipe.yaml" << 'RECIPE'
id: discgame
maturity: builds
name: Disc Game
longname: Disc Game (CD-ROM)
summary: A synthetic CD-ROM game for doskeep's end-to-end suite
genre: Adventure
media:
  type: disc
  image: "*.iso"
install:
  drive: D
  exec: INSTALL.BAT
  marker: 'DISCGAME\PLAY.BAT'
run:
  workdir: DISCGAME
  exec: PLAY.BAT
dosbox_profiles: [dualopl2]
RECIPE
  find "${MEDIA}" -type f -printf '  %f (%s bytes)\n' | sort
}

# Text that RPM would expand as macros, were doskeep not to escape it: a
# braced macro, a bare one and a shell expansion.
readonly MACRO_TEXT='%{x} %version %(echo pwned)'
# The macro recipe holds these two, and the bodies compare their package's
# fields with them. RPM's URL tag takes one token, so the homepage's shell
# expansion has no space.
readonly MACRO_HOMEPAGE='https://example.com/%{x}/%version/%(uname)'
# shellcheck disable=SC2034 # in-fedora and in-debian compare their package's packager with it
readonly MACRO_PACKAGER="Packer ${MACRO_TEXT} <packager@example.com>"

# Build the macro game, whose text fields and packager hold MACRO_TEXT, into
# a directory of its own, and print its package's path.
build_macro_game() {
  local recipes="${SCRATCH}/macro-recipes" out="${SCRATCH}/macro-out"
  mkdir -p "${recipes}/macrogame" "${out}"
  # The heredoc expands the two values the bodies check against; neither
  # holds a $, a backtick or a backslash, so nothing else in it expands.
  cat > "${recipes}/macrogame/recipe.yaml" << RECIPE
id: macrogame
maturity: builds
name: Macro Game
summary: 'Macros ${MACRO_TEXT}'
license: '${MACRO_TEXT}'
homepage: '${MACRO_HOMEPAGE}'
description: |
  Kept as written: ${MACRO_TEXT}
media:
  type: tree
run:
  exec: GAME.BAT
RECIPE
  (cd /tmp && DOSKEEP_RECIPE_DIR="${recipes}" DEBFULLNAME="Packer ${MACRO_TEXT}" \
    DEBEMAIL=packager@example.com doskeep build macrogame \
    --source "${MEDIA}/treegame.zip" --outdir "${out}" > /dev/null 2> "${LOG}") ||
    fail_with_log "doskeep build macrogame failed"
  find "${out}" -maxdepth 1 -name 'doskeep-game-macrogame*' -print -quit
}

# Build the icon game, a recipe folder in the installed recipes folder with
# an SVG icon in it, into a directory of its own, and print its package's path.
# Only a shipped recipe's icon is doskeep's MIT artwork, so its package
# carries the icon's licence. The recipe folder is removed again.
build_icon_game() {
  local out="${SCRATCH}/icon-out" icongame="${SHARE}/recipes/icongame" status=0
  mkdir -p "${out}" "${icongame}"
  printf '%s\n' 'id: icongame' 'maturity: builds' 'name: Icon Game' \
    'summary: A synthetic game with a shipped icon' 'media:' '  type: tree' \
    'run:' '  exec: GAME.BAT' > "${icongame}/recipe.yaml"
  cp -- "${SHARE}/recipes/dune2/icon.svg" "${icongame}/icon.svg"
  (cd /tmp && doskeep build icongame --source "${MEDIA}/treegame.zip" \
    --outdir "${out}" > /dev/null 2> "${LOG}") || status=$?
  rm -rf -- "${icongame}"
  ((status == 0)) || fail_with_log "doskeep build icongame failed"
  find "${out}" -maxdepth 1 -name 'doskeep-game-icongame*' -print -quit
}

step_inspect() {
  say "7. doskeep inspect reads the media"
  local report
  report=$(doskeep inspect "${MEDIA}/treegame.zip") || fail "inspect failed on the zip"
  printf '%s\n' "${report}" | indent
  expect "${report}" "GAME.BAT" "inspect did not list the tree game's program"
  report=$(doskeep inspect "${MEDIA}/discgame.iso") || fail "inspect failed on the image"
  printf '%s\n' "${report}" | indent
  expect "${report}" "Disc images:" "inspect did not see a disc image"
  expect "${report}" "discgame.iso" "inspect did not name the disc image"
}

dry_run() {
  local id="$1" IFS=' '
  shift
  "${PLAYER[@]}" "doskeep-${id}" --dry-run "$@" 2> "${LOG}" ||
    fail_with_log "doskeep-${id} --dry-run $* failed"
}

step_dry_runs() {
  say "12. doskeep-run --dry-run command lines"
  local c_tree="${TEST_HOME}/.local/share/doskeep/treegame/c"
  local c_disc="${TEST_HOME}/.local/share/doskeep/discgame/c"
  local out
  out=$(dry_run treegame)
  printf '%s\n' "${out}" | indent
  expect "${out}" "phase: play" "a tree game starts by playing"
  expect "${out}" "drive C: ${c_tree}" "the C: drive is not under the test HOME"
  expect "${out}" "env: SDL_APP_ID=doskeep-treegame" "the window class is not set"
  expect "${out}" "--noprimaryconf" "DOSBox's own config is not kept out"
  expect "${out}" "--nolocalconf" "DOSBox's local config is not kept out"
  expect "${out}" "${SHARE}/base.conf" "base.conf is not layered"
  expect "${out}" "${SHARE}/games/treegame/dosbox.conf" "the game's config is not layered"
  expect "${out}" "MOUNT C \"${c_tree}\"" "C: is not mounted from the writable drive"
  expect_quiet_broken_pipe "doskeep-treegame --dry-run" \
    "${PLAYER[@]}" doskeep-treegame --dry-run
  expect "${out}" "CALL GAME.BAT" "the game's batch file is not called"
  local last
  last=$(tail -n 1 <<< "${out}")
  [[ ${last} == "--exit" ]] || fail "the command line does not end in --exit"
  if [[ -e ${c_tree} ]]; then
    fail "--dry-run created the C: drive"
  fi
  local where
  where=$("${PLAYER[@]}" doskeep-treegame --where 2> "${LOG}") ||
    fail_with_log "doskeep-treegame --where failed"
  [[ ${where} == "${c_tree}" ]] || fail "--where printed ${where}, not ${c_tree}"
  if [[ -e ${c_tree} ]]; then
    fail "--where created the C: drive"
  fi

  out=$(dry_run treegame --setup)
  expect "${out}" "phase: setup" "--setup does not choose the setup phase"
  expect "${out}" "CALL SETUP.BAT" "--setup does not run the setup program"

  out=$(dry_run discgame)
  printf '%s\n' "${out}" | indent
  expect "${out}" "phase: install" "a disc game installs on its first launch"
  expect "${out}" "IMGMOUNT D \"${SHARE}/games/discgame/media/discgame.iso\" -t iso" \
    "the disc image is not mounted as D:"
  expect "${out}" "CALL INSTALL.BAT" "the installer is not run"
  expect "${out}" "drive C: ${c_disc}" "the disc game's C: is not under the test HOME"
  if "${PLAYER[@]}" doskeep-treegame --install --dry-run > /dev/null 2> "${LOG}"; then
    fail "--install succeeded for a game without an installer"
  fi
  expect "$(< "${LOG}")" "has no installer" "--install on a tree game does not say why it fails"
}

# A fault readable from the text alone fails with or without DOSBox: a
# cycles, which DOSBox has deprecated, beside the cpu_cycles it switches off.
expect_static_fault() {
  local shadowed="${SCRATCH}/shadowed/recipe.yaml" out
  mkdir -p "${shadowed%/*}"
  printf '%s\n' 'id: shadowed' 'name: Shadowed' 'summary: Two speeds' \
    'run:' '  exec: GAME.BAT' 'dosbox_conf: |' '  [cpu]' '  cycles = fixed 10000' \
    '  cpu_cycles = 20000' > "${shadowed}"
  if out=$(cd /tmp && doskeep validate "${shadowed}" 2>&1); then
    fail "validate passed a cpu_cycles that cycles switches off"
  fi
  expect "${out}" "FAIL shadowed:" "the shadowed recipe is not reported"
  expect "${out}" "makes it ignore 'cpu_cycles = 20000'; remove the 'cycles' line" \
    "the failure does not say that cycles hides cpu_cycles"
  # The failure says what to write; DOSBox's own notice, in either of its
  # forms, is not repeated. The unit tests own the skip itself.
  if grep -qE "'cycles( =[^']*)?' is deprecated; " <<< "${out}"; then
    fail "the cycles failure was repeated as a deprecation warning"
  fi
  note "a cycles beside the cpu_cycles it switches off fails"
}

step_seeding() {
  say "13. first-run seeding into ~/.local/share/doskeep/<id>/c/"
  local c_tree="${TEST_HOME}/.local/share/doskeep/treegame/c"
  # /bin/true stands in for DOSBox, so the launch needs no display, and
  # on Debian, where there is no DOSBox Staging, no DOSBox at all.
  "${PLAYER[@]}" DOSKEEP_DOSBOX=/bin/true doskeep-treegame 2> "${LOG}" ||
    fail_with_log "the first launch of doskeep-treegame failed"
  [[ -f ${c_tree}/GAME.BAT && -f ${c_tree}/GAME.DAT ]] ||
    fail "the game was not copied to ${c_tree}"
  local mode
  mode=$(stat -c '%A' "${c_tree}/GAME.DAT")
  # The suite runs as root, for whom every file is writable, so the mode
  # bits are read rather than tested with -w.
  [[ ${mode:2:1} == w ]] || fail "the seeded copy is not writable by its owner (${mode})"
  find "${c_tree}" -type f -printf '  %P\n' | sort

  printf 'progress\n' > "${c_tree}/SAVE.DAT"
  "${PLAYER[@]}" DOSKEEP_DOSBOX=/bin/true doskeep-treegame 2> "${LOG}" ||
    fail_with_log "the second launch failed"
  [[ -f ${c_tree}/SAVE.DAT ]] || fail "a second launch seeded again over the saves"
  "${PLAYER[@]}" DOSKEEP_DOSBOX=/bin/true doskeep-treegame --reinstall 2> "${LOG}" ||
    fail_with_log "--reinstall failed"
  if [[ -e ${c_tree}/SAVE.DAT ]]; then
    fail "--reinstall kept the old saves"
  fi
  [[ -f ${c_tree}/GAME.BAT ]] || fail "--reinstall did not copy the game again"
  note "seeded once, kept on the next launch, erased and seeded by --reinstall"
}

# Hand out doskeep's own packages, the two files given, which the body built
# and installed, by copying them to the output directory the driver mounted.
# It is the last step, so they leave only once every check has passed.
# Without an output directory, nothing leaves the container.
step_handout() {
  say "19. handing out doskeep's own packages"
  local dest="${DOSKEEP_E2E_OUT:-}"
  if [[ -z ${dest} ]]; then
    note "no output directory: nothing leaves the container"
    return 0
  fi
  (($# == 2)) || fail "expected doskeep's two packages, found $#: $*"
  [[ -d ${dest} ]] || unavailable "the output directory is not mounted at ${dest}"
  cp -- "$@" "${dest}/" || unavailable "could not copy the packages to ${dest}"
  local file
  for file in "$@"; do
    note "${file##*/}"
  done
}
