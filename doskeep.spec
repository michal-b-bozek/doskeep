%global debug_package %{nil}

Name:           doskeep
# The version lives in four files (pyproject.toml, this spec, Makefile and
# debian/changelog); cog's bump-version hook rewrites all four, and a unit
# test fails when they disagree.
Version:        0.1.0
Release:        1%{?dist}
Summary:        Build installable Linux packages of DOS games from media you own

License:        MIT
URL:            https://github.com/michal-b-bozek/doskeep
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  python3-hatchling

Requires:       %{name}-runtime = %{version}-%{release}
Requires:       rpm-build
Requires:       desktop-file-utils
Requires:       libappstream-glib
# Converts the media's own icon; without it a game gets the recipe's SVG
# icon, or a stock one.
Recommends:     python3-pillow
# Only .7z, .rar and similar archives need it; zip and tar are handled by
# the standard library. A file dependency survives package renames.
Recommends:     /usr/bin/7z

%description
doskeep turns DOS-era game media you own into ordinary packages. A short
YAML recipe says where a game's files are and how to run it; doskeep
builds a noarch package that installs the data, a launcher, a desktop
entry and AppStream metadata.

doskeep never uses the network: it packages only media you supply, which
is why recipes are shareable and the packages built from them are not.

%package runtime
Summary:        Runtime needed to play games packaged by doskeep
# The shipped recipes set cpu_cycles, which DOSBox Staging added in 0.82.
Requires:       dosbox-staging >= 0.82

%description runtime
The launcher that games packaged by doskeep depend on, and the base DOSBox
configuration their own settings are layered over. A machine that only
plays games needs this package, not the build kit.

%prep
%autosetup -n %{name}-%{version}

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files doskeep

install -Dpm 0644 data/base.conf %{buildroot}%{_datadir}/doskeep/base.conf
install -d %{buildroot}%{_datadir}/doskeep/recipes
# Each recipe is a folder, recipes/<id>/, holding recipe.yaml and its icon.
for r in recipes/*/recipe.yaml recipes/*/icon.svg; do
    [ -e "$r" ] || continue
    install -Dpm 0644 "$r" %{buildroot}%{_datadir}/doskeep/"$r"
done
# Profiles are composed into a game package at build time, so they belong
# to the build kit, not the runtime.
install -d %{buildroot}%{_datadir}/doskeep/profiles
for c in data/profiles/*.conf; do
    [ -e "$c" ] || continue
    install -pm 0644 "$c" %{buildroot}%{_datadir}/doskeep/profiles/
done
install -d %{buildroot}%{_datadir}/doskeep/games

%check
# Every game package's wrapper runs doskeep-run by path, so both console
# scripts must exist.
test -x %{buildroot}%{_bindir}/doskeep
test -x %{buildroot}%{_bindir}/doskeep-run

# The build kit: the doskeep command, the recipes and the profiles. The
# Python package itself is in -runtime, which the launcher needs.
%files
%license LICENSE
# The fonts behind the lettering of the recipe icons, and their notices.
%license NOTICE
%doc README.md
%{_bindir}/doskeep
%{_datadir}/doskeep/recipes/
%{_datadir}/doskeep/profiles/

%files runtime -f %{pyproject_files}
%license LICENSE
%{_bindir}/doskeep-run
%dir %{_datadir}/doskeep
%dir %{_datadir}/doskeep/games
%{_datadir}/doskeep/base.conf

# The changes are in the repository's history; this entry points there.
# The version is expanded from the Version: field, so it is not a fifth
# place to keep in step.
%changelog
* Fri Dec 04 2026 Michał Bogusław Bożek <michal.b.bozek@gmail.com> - %{version}-%{release}
- The changes are recorded in the commit history, and from the first
  release on in CHANGELOG.md, generated from it:
  https://github.com/michal-b-bozek/doskeep
