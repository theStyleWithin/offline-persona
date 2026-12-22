# Run from the repository root, after: pip install -e .[scan] pyinstaller
$ErrorActionPreference = "Stop"
$common = "--noconfirm", "--clean", "--windowed", "--paths", ".", "--hidden-import", "PIL._tkinter_finder",
    "--icon", "$PWD\packaging\icon.png", "--specpath", "build", "--workpath", "build\work"

pyinstaller @common --onefile --name Offline-Persona-portable --distpath dist packaging\launcher.py
if ($LASTEXITCODE) { throw "portable build failed" }
pyinstaller @common --name offline-persona --distpath build\pyi packaging\launcher.py
if ($LASTEXITCODE) { throw "folder build failed" }
iscc packaging\windows\installer.iss
if ($LASTEXITCODE) { throw "installer build failed" }
