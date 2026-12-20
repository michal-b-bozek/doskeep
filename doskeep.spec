%global debug_package %{nil}

Name:           doskeep
# The version lives in four files (pyproject.toml, this spec, Makefile and
# debian/changelog); cog's bump-version hook rewrites all four, and a unit
# test fails when they disagree.
Version:        0.1.1
# No dist tag: the package installs outside site-packages and has no
# Python-minor-version dependency, so one noarch RPM works across Fedora
# releases (ADR 18).
Release:        1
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
# Version-independent Python requirements (ADR 18): the package lives under
# /usr/share/doskeep/lib rather than site-packages, so RPM does not pin it
# to one Python minor version's python(abi). Keep these bounds in step with
# pyproject.toml (checked by tests/unit/test_release_metadata.py).
Requires:       python3 >= 3.13
Requires:       python3dist(click) >= 8.1.7
Requires:       python3dist(pyyaml) >= 6.0.2
Requires:       python3dist(typer) >= 0.15.2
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
# Unpack the wheel into a private, Python-version-independent directory so
# Fedora upgrades that bump Python's minor version do not erase doskeep and
# every installed game package (ADR 18).
install -d %{buildroot}%{_datadir}/doskeep/lib
%{_bindir}/python3 -m zipfile -e \
    %{_pyproject_wheeldir}/doskeep-%{version}-*.whl \
    %{buildroot}%{_datadir}/doskeep/lib
echo rpm > %{buildroot}%{_datadir}/doskeep/lib/doskeep-%{version}.dist-info/INSTALLER
rm -f %{buildroot}%{_datadir}/doskeep/lib/doskeep-%{version}.dist-info/RECORD

# Console entry points that prepend the private library path before
# importing doskeep. Using #!/usr/bin/python3 -sP isolates the commands from
# user-installed site-packages and the working directory, without pinning
# them to a specific Python minor version.
install -d %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/doskeep <<'EOF'
#!/usr/bin/python3 -sP
import sys

sys.path.insert(0, "%{_datadir}/doskeep/lib")

from doskeep.cli import main

if __name__ == "__main__":
    sys.exit(main())
EOF
chmod 0755 %{buildroot}%{_bindir}/doskeep

cat > %{buildroot}%{_bindir}/doskeep-run <<'EOF'
#!/usr/bin/python3 -sP
import sys

sys.path.insert(0, "%{_datadir}/doskeep/lib")

from doskeep.launcher import main

if __name__ == "__main__":
    sys.exit(main())
EOF
chmod 0755 %{buildroot}%{_bindir}/doskeep-run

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
# scripts must exist, along with the private package tree and its metadata.
test -x %{buildroot}%{_bindir}/doskeep
test -x %{buildroot}%{_bindir}/doskeep-run
test -f %{buildroot}%{_datadir}/doskeep/lib/doskeep/__init__.py
test -f %{buildroot}%{_datadir}/doskeep/lib/doskeep-%{version}.dist-info/METADATA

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

%files runtime
%license LICENSE
%{_bindir}/doskeep-run
%dir %{_datadir}/doskeep
%dir %{_datadir}/doskeep/games
%{_datadir}/doskeep/lib/
%{_datadir}/doskeep/base.conf

# The changes are in the repository's history; this entry points there.
# The version is expanded from the Version: field, so it is not a fifth
# place to keep in step.
%changelog
* Sun Dec 20 2026 Michał Bogusław Bożek <michal.b.bozek@gmail.com> - %{version}-%{release}
- The changes are recorded in the commit history, and from the first
  release on in CHANGELOG.md, generated from it:
  https://github.com/michal-b-bozek/doskeep
