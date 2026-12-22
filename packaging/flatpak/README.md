# Submitting to Flathub

Only the owner should submit. Before you do:

1. Choose a licence, add a `LICENSE` file and set `project_license` in the
   metainfo file. Flathub will not accept the app without one.
2. In the manifest, replace the `dir` source of the last module with a `git`
   source (`url`, `tag`, `commit`) pointing at a tagged release.
3. Add a `<screenshots>` entry to the metainfo file with a public image address.
4. Expect questions about `--filesystem=home`: the file windows need it to reach
   your pictures and bookmark files.

Then follow https://docs.flathub.org/docs/for-app-authors/submission.

Built and launch-tested by the `flatpak` job. x86_64 only.
