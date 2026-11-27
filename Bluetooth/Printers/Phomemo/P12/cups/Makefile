# Installable CUPS driver for Phomemo P12 / Print Master (RFCOMM ESC/POS).
# Package install is root once. Queue add is lpadmin. Jobs are lp/lpr.
#
#   make check
#   make deb
#   sudo make install          # only when the operator names it
#   sudo dpkg -i printer-driver-phomemo_*_all.deb

PREFIX ?= /usr
DESTDIR ?=
NAME := printer-driver-phomemo
VERSION := $(shell sed -n 's/^Version: //p' debian/control)
BACKENDDIR := $(PREFIX)/lib/cups/backend
FILTERDIR := $(PREFIX)/lib/cups/filter
DRVDIR := $(PREFIX)/share/cups/drv
PPDDIR := $(PREFIX)/share/ppd/phomemo
UPDATERDIR := $(PREFIX)/share/cups/ppd-updaters
SHAREDIR := $(PREFIX)/share/printer-driver-phomemo
BINDIR := $(PREFIX)/bin
DOCDIR := $(PREFIX)/share/doc/$(NAME)
DEB_ROOT := $(CURDIR)/.deb-root
DEB := $(CURDIR)/$(NAME)_$(VERSION)_all.deb

.PHONY: all check ppd install uninstall deb clean

all: check

ppd: phomemo.drv
	@if command -v ppdc >/dev/null 2>&1; then \
	  tmp=$$(mktemp -d); \
	  ppdc -d "$$tmp" phomemo.drv; \
	  cp "$$tmp/phomemop12.ppd" Phomemo_P12.ppd; \
	  rm -rf "$$tmp"; \
	else \
	  echo "ppdc missing; keeping committed Phomemo_P12.ppd"; \
	fi

check:
	./phomemo_bt.py self-test
	./backend-phomemo self-test
	./rastertophomemo.py self-test
	../encode_phomemo.py self-test
	@rm -rf "$(CURDIR)/.check-root"
	$(MAKE) install DESTDIR="$(CURDIR)/.check-root" PREFIX=/usr
	test -x "$(CURDIR)/.check-root/usr/lib/cups/backend/phomemo"
	test $$(stat -c '%a' $(CURDIR)/.check-root/usr/lib/cups/backend/phomemo) = 700
	test -x "$(CURDIR)/.check-root/usr/lib/cups/filter/rastertophomemo"
	test -f "$(CURDIR)/.check-root/usr/share/cups/drv/phomemo.drv"
	test -f "$(CURDIR)/.check-root/usr/share/ppd/phomemo/Phomemo_P12.ppd"
	test -f "$(CURDIR)/.check-root/usr/share/printer-driver-phomemo/encode_phomemo.py"
	rm -rf "$(CURDIR)/.check-root"
	@echo "check ok"

install:
	install -d "$(DESTDIR)$(BACKENDDIR)"
	install -d "$(DESTDIR)$(FILTERDIR)"
	install -d "$(DESTDIR)$(DRVDIR)"
	install -d "$(DESTDIR)$(PPDDIR)"
	install -d "$(DESTDIR)$(UPDATERDIR)"
	install -d "$(DESTDIR)$(SHAREDIR)"
	install -d "$(DESTDIR)$(BINDIR)"
	install -d "$(DESTDIR)$(DOCDIR)"
	install -m 0700 backend-phomemo "$(DESTDIR)$(BACKENDDIR)/phomemo"
	install -m 0755 rastertophomemo.py "$(DESTDIR)$(FILTERDIR)/rastertophomemo"
	install -m 0755 phomemo-setup-printer "$(DESTDIR)$(BINDIR)/phomemo-setup-printer"
	install -m 0644 phomemo_bt.py "$(DESTDIR)$(SHAREDIR)/phomemo_bt.py"
	install -m 0644 ../encode_phomemo.py "$(DESTDIR)$(SHAREDIR)/encode_phomemo.py"
	install -m 0644 phomemo.drv "$(DESTDIR)$(DRVDIR)/phomemo.drv"
	install -m 0644 Phomemo_P12.ppd "$(DESTDIR)$(PPDDIR)/Phomemo_P12.ppd"
	install -m 0644 printer-driver-phomemo.ppd-updater \
	  "$(DESTDIR)$(UPDATERDIR)/printer-driver-phomemo.ppd-updater"
	install -m 0644 README.md "$(DESTDIR)$(DOCDIR)/README.md"
	install -m 0644 debian/copyright "$(DESTDIR)$(DOCDIR)/copyright"
	install -m 0644 debian/changelog "$(DESTDIR)$(DOCDIR)/changelog"

uninstall:
	rm -f "$(DESTDIR)$(BACKENDDIR)/phomemo"
	rm -f "$(DESTDIR)$(FILTERDIR)/rastertophomemo"
	rm -f "$(DESTDIR)$(BINDIR)/phomemo-setup-printer"
	rm -f "$(DESTDIR)$(DRVDIR)/phomemo.drv"
	rm -f "$(DESTDIR)$(PPDDIR)/Phomemo_P12.ppd"
	rm -f "$(DESTDIR)$(UPDATERDIR)/printer-driver-phomemo.ppd-updater"
	rm -rf "$(DESTDIR)$(SHAREDIR)"
	rm -rf "$(DESTDIR)$(DOCDIR)"

deb: check
	rm -rf "$(DEB_ROOT)"
	$(MAKE) install DESTDIR="$(DEB_ROOT)" PREFIX=/usr
	install -d "$(DEB_ROOT)/DEBIAN"
	install -m 0644 debian/control "$(DEB_ROOT)/DEBIAN/control"
	install -m 0755 debian/postinst "$(DEB_ROOT)/DEBIAN/postinst"
	install -m 0755 debian/prerm "$(DEB_ROOT)/DEBIAN/prerm"
	find "$(DEB_ROOT)" -type d -exec chmod 0755 {} +
	chmod 0700 "$(DEB_ROOT)$(BACKENDDIR)/phomemo"
	dpkg-deb --root-owner-group --build "$(DEB_ROOT)" "$(DEB)"
	rm -rf "$(DEB_ROOT)"
	@echo "built $(DEB)"

clean:
	rm -rf "$(DEB_ROOT)" "$(CURDIR)/.check-root" "$(CURDIR)/.rpm-root"
	rm -f "$(CURDIR)/$(NAME)_"*.deb
