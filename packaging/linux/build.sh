#!/bin/sh
# Build the AppImage, .deb and .rpm into dist/. Run from the repository root in a
# Python environment that has Tk and: pip install -e '.[scan]' pyinstaller
set -eu
ID=io.github.theStyleWithin.OfflinePersona
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
rm -rf build dist
mkdir -p build dist

pyinstaller --noconfirm --clean --name offline-persona --paths . \
    --hidden-import PIL._tkinter_finder --distpath build/pyi --workpath build/work \
    --specpath build packaging/launcher.py

# A common layout used by all three package types.
root=build/root
mkdir -p $root/opt $root/usr/bin $root/usr/share/applications $root/usr/share/metainfo \
    $root/usr/share/icons/hicolor/256x256/apps
cp -a build/pyi/offline-persona $root/opt/
ln -s ../../opt/offline-persona/offline-persona $root/usr/bin/offline-persona
cp packaging/$ID.desktop $root/usr/share/applications/
cp packaging/$ID.metainfo.xml $root/usr/share/metainfo/
cp packaging/icon.png $root/usr/share/icons/hicolor/256x256/apps/$ID.png

# Debian, Ubuntu, Mint and relatives
cp -a $root build/deb
mkdir build/deb/DEBIAN
cat > build/deb/DEBIAN/control <<CONTROL
Package: offline-persona
Version: $VERSION
Architecture: amd64
Maintainer: theStyleWithin <theStyleWithin@users.noreply.github.com>
Depends: libc6 (>= 2.35), libx11-6, libfontconfig1
Recommends: tesseract-ocr, openssl
Suggests: pcscd
Section: utils
Priority: optional
Description: Your profile and bookmarks, encrypted and offline
CONTROL
dpkg-deb --root-owner-group --build build/deb dist/offline-persona_${VERSION}_amd64.deb

# Fedora, openSUSE and relatives
if command -v rpmbuild >/dev/null; then
    cat > build/offline-persona.spec <<SPEC
Name: offline-persona
Version: $VERSION
Release: 1
Summary: Your profile and bookmarks, encrypted and offline
License: LicenseRef-proprietary
AutoReqProv: no
Recommends: tesseract, openssl
%global __os_install_post %{nil}
%global debug_package %{nil}
%global _build_id_links none
%description
Your profile and bookmarks, encrypted and offline.
%install
cp -a $PWD/$root/. %{buildroot}/
%files
/opt/offline-persona
/usr/bin/offline-persona
/usr/share/applications/$ID.desktop
/usr/share/metainfo/$ID.metainfo.xml
/usr/share/icons/hicolor/256x256/apps/$ID.png
SPEC
    rpmbuild -bb --define "_topdir $PWD/build/rpm" --define "_rpmdir $PWD/dist" \
        --define "_rpmfilename offline-persona-$VERSION-1.x86_64.rpm" build/offline-persona.spec
fi

# AppImage: one file for any distribution with glibc 2.35 or newer
cp -a $root build/AppDir
ln -s usr/bin/offline-persona build/AppDir/AppRun
cp packaging/$ID.desktop packaging/icon.png build/AppDir/
mv build/AppDir/icon.png build/AppDir/$ID.png
if [ ! -x build.appimagetool ]; then
    curl -fsSL -o build.appimagetool \
        https://github.com/AppImage/appimagetool/releases/download/1.9.0/appimagetool-x86_64.AppImage
    chmod +x build.appimagetool
fi
ARCH=x86_64 ./build.appimagetool --appimage-extract-and-run --no-appstream \
    build/AppDir dist/Offline-Persona-$VERSION-x86_64.AppImage
ls -l dist
