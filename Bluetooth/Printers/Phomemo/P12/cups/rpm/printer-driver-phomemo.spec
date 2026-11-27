Name:           printer-driver-phomemo
Version:        0.3.7
Release:        1%{?dist}
Summary:        CUPS driver for Phomemo P12 Print Master label printers
License:        CC0
BuildArch:      noarch
Requires:       cups, python3, python3-pillow
Recommends:     bluez, poppler-utils

%description
Userspace CUPS backend (phomemo://), filter (rastertophomemo), and
PPD/drv for Phomemo P12 ESC/POS GS v 0 over RFCOMM channel 1 (Print
Master HOME tape family).

Install as root once. An lpadmin user creates the queue. Users allowed
by the CUPS print policy then lp/lpr without root. Backend mode 0700
runs as root so job submitters do not need the bluetooth group.

Framing is recovered from Print Master 5.24.1 P12Printer. Live P12
eject is unproven in this pack revision.

%install
make -C %{_sourcedir} install DESTDIR=%{buildroot} PREFIX=%{_prefix}

%post
if [ -e %{_prefix}/lib/cups/backend/phomemo ]; then
  chmod 0700 %{_prefix}/lib/cups/backend/phomemo
fi
if command -v systemctl >/dev/null 2>&1; then
  systemctl try-reload-or-restart cups.service >/dev/null 2>&1 || :
fi

%files
%attr(0700,root,root) %{_prefix}/lib/cups/backend/phomemo
%attr(0755,root,root) %{_prefix}/lib/cups/filter/rastertophomemo
%attr(0755,root,root) %{_bindir}/phomemo-setup-printer
%{_prefix}/share/printer-driver-phomemo/phomemo_bt.py
%{_prefix}/share/printer-driver-phomemo/encode_phomemo.py
%{_prefix}/share/cups/drv/phomemo.drv
%{_prefix}/share/ppd/phomemo/Phomemo_P12.ppd
%{_prefix}/share/cups/ppd-updaters/printer-driver-phomemo.ppd-updater
%doc %{_prefix}/share/doc/printer-driver-phomemo/README.md
%license %{_prefix}/share/doc/printer-driver-phomemo/copyright

%changelog
* Thu Nov 27 2026 remote_codes pack <remote-codes@example.com> - 0.3.7-1
- Initial CUPS driver for Phomemo P12 Print Master GS v 0
- Handshake 1F 11 38/11/12/09/13, ESC @ / GS v 0, no ESC d
- Last-seen BlueZ cache so Get-Devices still lists the P12 when it is off
- setup helper sets Description and retry-job so the KDE queue persists
