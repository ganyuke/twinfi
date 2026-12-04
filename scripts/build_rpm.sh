#!/bin/sh

sudo dnf install rpm-build
 
topdir=$(mktemp -d)
mkdir -p "$topdir/SOURCES"
tar --exclude=__pycache__ --transform='s,^,twinfi-0.13.4/,' \
      -czf "$topdir/SOURCES/twinfi-0.13.4.tar.gz" LICENSE twinfi_cli twinfi_gui
 
mkdir -p ./dist

rpmbuild -bb \
    --define "_topdir $topdir" \
    --define "_rpmdir $(pwd)/dist" \
    --define "_rpmfilename %%{NAME}-%%{VERSION}-%%{RELEASE}.%%{ARCH}.rpm" \
    packaging/rpm/twinfi.spec
