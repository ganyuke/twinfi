Name:           twinfi
Version:        0.13.4
Release:        27%{?dist}
Summary:        Linux Wi-Fi hotspot manager
License:        MIT
URL:            https://github.com/krotrn/twinfi
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 >= 3.10
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       /usr/bin/pkexec
Requires:       /usr/bin/chcon
Requires:       NetworkManager
Requires:       iw
Requires:       iproute
Recommends:     hostapd
Recommends:     dnsmasq
Recommends:     nftables
Recommends:     python3-jeepney
Recommends:     python3-qrcode
Recommends:     pciutils
Recommends:     usbutils

%description
Manage a Wi-Fi hotspot from the desktop or command line, including concurrent
Wi-Fi client and access point operation on supported hardware.

%prep
%setup -q

%build
version=$(/usr/bin/python3 -B -c 'from twinfi_cli import __version__; print(__version__)')
test "$version" = "%{version}"

%install
payload="%{buildroot}%{_datadir}/twinfi"
mkdir -p "$payload" "%{buildroot}%{_bindir}"
cp -R twinfi_cli twinfi_gui "$payload/"
find "$payload" -type d -name __pycache__ -prune -exec rm -rf {} +
for entry in twinfi:twinfi_cli.cli:run twinfi-manage:twinfi_cli.manage:run twinfi-gtk:twinfi_gui.app:main; do
    name="${entry%%%%:*}"
    target="${entry#*:}"
    module="${target%%%%:*}"
    function="${target#*:}"
    cat > "%{buildroot}%{_bindir}/$name" <<PYTHON
#!/usr/bin/python3 -I
import sys
sys.path.insert(0, "%{_datadir}/twinfi")
from $module import $function
$function()
PYTHON
    chmod 0755 "%{buildroot}%{_bindir}/$name"
done

install -Dm0644 twinfi_cli/data/twinfi.service -t "%{buildroot}%{_prefix}/lib/systemd/system"
install -Dm0755 twinfi_cli/data/twinfi-sleep -t "%{buildroot}%{_prefix}/lib/systemd/system-sleep"
install -Dm0644 twinfi_cli/data/com.github.twinfi.policy -t "%{buildroot}%{_datadir}/polkit-1/actions"
install -Dm0644 twinfi_gui/data/*.desktop -t "%{buildroot}%{_datadir}/applications"
install -Dm0644 twinfi_gui/data/*.metainfo.xml -t "%{buildroot}%{_datadir}/metainfo"
for size in scalable symbolic; do
    install -Dm0644 twinfi_gui/data/icons/hicolor/"$size"/apps/*.svg \
        -t "%{buildroot}%{_datadir}/icons/hicolor/$size/apps"
done

%files
%license LICENSE
%{_bindir}/twinfi
%{_bindir}/twinfi-manage
%{_bindir}/twinfi-gtk
%{_datadir}/twinfi/
%{_prefix}/lib/systemd/system/twinfi.service
%{_prefix}/lib/systemd/system-sleep/twinfi-sleep
%{_datadir}/polkit-1/actions/com.github.twinfi.policy
%{_datadir}/applications/com.github.twinfi.Gtk.desktop
%{_datadir}/metainfo/com.github.twinfi.Gtk.metainfo.xml
%{_datadir}/icons/hicolor/*/apps/com.github.twinfi.Gtk*.svg
