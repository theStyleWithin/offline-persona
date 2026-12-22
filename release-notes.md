First test release. **Pre-release: expect problems.** None of these files has been tried on a real desktop or phone.

| You use | File |
|---|---|
| Any Linux with glibc 2.35 or newer | `.AppImage` |
| Debian, Ubuntu, Mint | `.deb` |
| Fedora and relatives | `.rpm` |
| Anything with Flatpak | `.flatpak` |
| Windows | `Setup` installer or `portable` exe (unsigned, so Windows may warn) |
| Android 8 or newer | `.apk` |

**Android:** a debug build signed with a throwaway key. Debug builds are less protected: anyone who can connect debugging tools to your phone can inspect the app. A later version may require uninstalling this one, which deletes its data, so export your bookmarks first. No document scanning or chip reading.

**Age check:** experimental and self-declared. It does not verify that a document is genuine or yours, and services cannot rely on it.

**Licence:** none has been chosen yet.

Check a download with `sha256sum` against `SHA256SUMS.txt`.
