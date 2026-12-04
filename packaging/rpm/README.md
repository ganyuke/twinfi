# Fedora RPM

Install the local RPM with DNF and open **Hotspot (twinfi)** from the desktop
menu. The RPM includes the GTK app, CLI, restricted polkit helper, and unit
files. It has no RPM scriptlets or triggers, and installation does not enable
the hotspot at boot. Use DNF to replace the package with a newer RPM. Before
removing the package, stop the hotspot and disable any Twinfi boot service
you enabled.

To build from the checkout on Fedora, install `rpm-build` with DNF and run
the following from the repository root:

```bash
topdir=$(mktemp -d)
mkdir -p "$topdir/SOURCES"
tar --exclude=__pycache__ --transform='s,^,twinfi-0.13.4/,' \
    -czf "$topdir/SOURCES/twinfi-0.13.4.tar.gz" LICENSE twinfi_cli twinfi_gui
rpmbuild -bb --define "_topdir $topdir" packaging/rpm/twinfi.spec
```

The package is written to `$topdir/RPMS/noarch/`.
