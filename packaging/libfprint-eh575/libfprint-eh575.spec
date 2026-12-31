%global upstream_ver 1.94.100
%global fork_rel     1
%global fork_tag     v%{upstream_ver}-eh575.%{fork_rel}
%global repo_name    libfprint-eh0575

Name:           libfprint-eh575
Version:        %{upstream_ver}
Release:        %{fork_rel}%{?dist}
Summary:        Toolkit for fingerprint scanners with EgisTec EH575 (1c7a:0575) and SIGFM support

License:        LGPL-2.1-or-later
URL:            https://github.com/OverLoardPro/libfprint-eh0575
Source0:        %{url}/archive/refs/tags/%{fork_tag}.tar.gz#/%{name}-%{upstream_ver}-eh575.%{fork_rel}.tar.gz

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  meson >= 0.62.0
BuildRequires:  ninja-build
BuildRequires:  python3
BuildRequires:  gobject-introspection-devel
BuildRequires:  systemd-rpm-macros
BuildRequires:  pkgconfig(glib-2.0) >= 2.68
BuildRequires:  pkgconfig(gio-unix-2.0) >= 2.68
BuildRequires:  pkgconfig(gobject-2.0) >= 2.68
BuildRequires:  pkgconfig(gmodule-2.0) >= 2.68
BuildRequires:  pkgconfig(gusb) >= 0.2.0
BuildRequires:  pkgconfig(gudev-1.0)
BuildRequires:  pkgconfig(pixman-1)
BuildRequires:  pkgconfig(openssl) >= 3.0
BuildRequires:  pkgconfig(opencv4)
BuildRequires:  pkgconfig(udev)
BuildRequires:  pkgconfig(cairo)

Provides:       libfprint = %{version}-%{release}
Provides:       libfprint%{?_isa} = %{version}-%{release}
Conflicts:      libfprint

%description
libfprint is a library for fingerprint readers. This fork adds a native
clean-room driver for the EgisTec EH575 (1c7a:0575) USB fingerprint sensor
together with a SIGFM (OpenCV SIFT + geometric verification) matcher backend
for small-area capacitive sensors, compatible with stock fprintd.

%package devel
Summary:        Development files for %{name}
Requires:       %{name}%{?_isa} = %{version}-%{release}
Provides:       libfprint-devel = %{version}-%{release}
Conflicts:      libfprint-devel

%description devel
Development headers, pkg-config files, and GObject introspection metadata
for %{name}.

%prep
%autosetup -n %{repo_name}-%{upstream_ver}-eh575.%{fork_rel}

%build
%meson \
    -Ddrivers=default \
    -Ddoc=false \
    -Dgtk-examples=false \
    -Dinstalled-tests=false
%meson_build

%check
%meson_test --suite unit-tests

%install
%meson_install

%post
/sbin/ldconfig
udevadm control --reload-rules >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=usb --attr-match=idVendor=1c7a --attr-match=idProduct=0575 >/dev/null 2>&1 || :
systemctl try-restart fprintd.service >/dev/null 2>&1 || :

%postun
/sbin/ldconfig
udevadm control --reload-rules >/dev/null 2>&1 || :

%files
%license COPYING
%doc NEWS README.md
%{_libdir}/libfprint-2.so.2*
%{_libdir}/girepository-1.0/FPrint-2.0.typelib
%{_udevrulesdir}/70-libfprint-2.rules
%{_udevhwdbdir}/60-autosuspend-libfprint-2.hwdb
%{_datadir}/metainfo/org.freedesktop.libfprint.metainfo.xml

%files devel
%{_includedir}/libfprint-2/
%{_libdir}/libfprint-2.so
%{_libdir}/pkgconfig/libfprint-2.pc
%{_datadir}/gir-1.0/FPrint-2.0.gir

%changelog
* Thu Dec 31 2026 OverLoardPro <reynardruslan@gmail.com> - 1.94.100-1
- Feature-complete v1.94.100-eh575.1 release based on upstream v1.94.100 with clean-room egis0575 driver, SIGFM matcher, and umockdev regression test
