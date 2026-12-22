# Publishing to the AUR

Only the owner should publish, from their own AUR account. Choose a licence
first and update `license=` in the PKGBUILD. Then, on Arch:

```sh
git clone ssh://aur@aur.archlinux.org/offline-persona-git.git
cp PKGBUILD offline-persona-git/
cd offline-persona-git
makepkg --printsrcinfo > .SRCINFO
git add PKGBUILD .SRCINFO && git commit -m "Initial upload" && git push
```
