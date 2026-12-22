"""Entry point for the frozen (PyInstaller) builds."""
import os
import sys

# The bundle points the library search at itself. Programs we start from the
# system (tesseract, openssl) must use the system's libraries instead.
if sys.platform.startswith("linux"):
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = original

from persona.__main__ import main

sys.exit(main())
