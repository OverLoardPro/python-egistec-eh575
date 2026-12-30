Name:           open-fprintd-eh575
Version:        0.2.8
Release:        1%{?dist}
Summary:        Egis EH575 Fingerprint Driver and Open Fprintd Manager

License:        MIT
URL:            https://github.com/abbhinavjayaraman/python-egistec-eh575
Source0:        %{url}/releases/download/v%{version}/%{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  systemd-rpm-macros

# Runtime Dependencies (Fedora naming convention)
Requires:       python3
Requires:       python3-dbus
Requires:       python3-gobject
Requires:       python3-numpy
Requires:       python3-opencv
Requires:       python3-pyusb
Requires:       polkit
Requires:       dbus-common

%description
An open-source implementation of the Fprintd manager and driver for 
Egis EH575 fingerprint sensors. Installs to /opt/egis-driver to ensure stability.

%prep
%autosetup

%build
# No build step needed for pure python scripts in this manual installation mode
true

%install
# --- 1. Install to /opt/egis-driver (Matches PKGBUILD) ---
install -d %{buildroot}/opt/egis-driver
cp -r bin/open-fprintd bin/egis-bridge bin/egis-migrate-templates %{buildroot}/opt/egis-driver/
cp -r openfprintd egis_driver %{buildroot}/opt/egis-driver/

# Set executable permissions
chmod 755 %{buildroot}/opt/egis-driver/open-fprintd
chmod 755 %{buildroot}/opt/egis-driver/egis-bridge
chmod 755 %{buildroot}/opt/egis-driver/egis-migrate-templates

# --- 2. Install Systemd Services ---
install -d %{buildroot}%{_unitdir}
install -m 0644 open-fprintd.service %{buildroot}%{_unitdir}/
install -m 0644 egis-bridge.service %{buildroot}%{_unitdir}/

# --- 3. Install Polkit Policy ---
install -d %{buildroot}%{_datadir}/polkit-1/actions
install -m 0644 net.reactivated.fprint.policy %{buildroot}%{_datadir}/polkit-1/actions/

# --- 4. Install DBus Configuration ---
install -d %{buildroot}%{_datadir}/dbus-1/system.d
install -m 0644 io.github.uunicorn.Fprint.Device.Egis.conf %{buildroot}%{_datadir}/dbus-1/system.d/

# --- 5. Install Udev Rule ---
install -d %{buildroot}%{_udevrulesdir}
install -m 0644 70-egis-eh575.rules %{buildroot}%{_udevrulesdir}/

# --- 6. Create State Directory ---
install -d -m 0700 %{buildroot}%{_sharedstatedir}/open-fprintd/egis

%post
%systemd_post open-fprintd.service egis-bridge.service
# Migrate legacy pickled .npy templates to UID-scoped .npz format
/opt/egis-driver/egis-migrate-templates || :
# Reload udev rules
udevadm control --reload-rules && udevadm trigger || :
echo "NOTICE: open-fprintd-eh575 is superseded by libfprint-eh575 + stock fprintd."
echo "Switch to libfprint-eh575 (https://github.com/OverLoardPro/libfprint-eh575) and re-enroll with fprintd-enroll."

%preun
%systemd_preun open-fprintd.service egis-bridge.service

%postun
%systemd_postun_with_restart open-fprintd.service egis-bridge.service

%files
%license LICENSE
# Main Application Files
/opt/egis-driver/

# Systemd Units
%{_unitdir}/open-fprintd.service
%{_unitdir}/egis-bridge.service

# Configs
%{_datadir}/polkit-1/actions/net.reactivated.fprint.policy
%{_datadir}/dbus-1/system.d/io.github.uunicorn.Fprint.Device.Egis.conf
%{_udevrulesdir}/70-egis-eh575.rules

# State Directory (Owned by package)
%dir %{_sharedstatedir}/open-fprintd
%dir %attr(0700,root,root) %{_sharedstatedir}/open-fprintd/egis

%changelog
* Wed Dec 30 2026 OverLoardPro <reynardruslan@gmail.com> - 0.2.8-1
- Security release: restrict egis-bridge D-Bus policy and methods to root, store templates per-UID in pickle-free .npz format, add one-time migration helper, tighten udev sensor permissions to 0600

* Mon Nov 30 2026 Jayabbhi <abbhinavjayaraman@gmail.com> - 0.2.7-3
- Repository hygiene cleanup, add MIT LICENSE file, and enforce 0700 state dir permissions

* Sat Jan 24 2026 Jayabbhi <abbhinavjayaraman@gmail.com> - 0.2.5-1
- Updated for isolated /opt installation