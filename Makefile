# Package assembly for doskeep itself; the gates and tests are mise tasks.
NAME    := doskeep
VERSION := 0.1.0
# debhelper's staging trees, logs and stamp, which `make deb` and
# `make clean` both remove.
DEB_STAGING := debian/.debhelper debian/tmp debian/doskeep debian/doskeep-runtime \
  debian/python3-doskeep debian/files debian/*.substvars debian/*.debhelper.log \
  debian/debhelper-build-stamp
# The architecture dpkg-buildpackage names its .buildinfo and .changes
# after, asked for only when `make deb` runs.
DEB_HOST_ARCH = $(shell dpkg-architecture -qDEB_HOST_ARCH 2>/dev/null)

.PHONY: help rpm deb clean

help:
	@echo "gates and tests: mise tasks"
	@echo "make rpm      - build doskeep's own RPMs"
	@echo "make deb      - build doskeep's own .debs"
	@echo "make clean    - remove the build trees and debhelper's staging"

rpm:
	rm -rf build && mkdir -p build/SOURCES
	# The working tree, not `git archive HEAD`: building a stale commit
	# while iterating is worse than a tarball with local changes, and the
	# RPM is a local artefact either way.
	tar czf build/SOURCES/$(NAME)-$(VERSION).tar.gz \
	  --transform 's,^,$(NAME)-$(VERSION)/,' \
	  src data recipes README.md LICENSE NOTICE doskeep.spec pyproject.toml
	rpmbuild -bb --define "_topdir $(CURDIR)/build" doskeep.spec
	@find build/RPMS -name '*.rpm'

deb:
	# A stale debhelper staging tree would be packaged again as current.
	rm -rf $(DEB_STAGING)
	dpkg-buildpackage -us -uc -b
	# dpkg-buildpackage writes to the parent directory; collect exactly the
	# two packages this version built, and its .buildinfo and .changes,
	# where `make rpm` puts its own, so nothing is left outside the clone
	# and nothing else that happens to lie there is taken.
	mkdir -p build/DEBS
	mv ../$(NAME)_$(VERSION)_all.deb ../$(NAME)-runtime_$(VERSION)_all.deb \
	  ../$(NAME)_$(VERSION)_$(DEB_HOST_ARCH).buildinfo \
	  ../$(NAME)_$(VERSION)_$(DEB_HOST_ARCH).changes build/DEBS/
	@find build/DEBS -name '*.deb'

clean:
	rm -rf build out .pybuild $(DEB_STAGING)
