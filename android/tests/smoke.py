"""Drive the installed app on an emulator: set a passphrase, then import a bookmarks file."""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

APP = "io.github.thestylewithin.offlinepersona"
SECRET = "emulatortest"


def adb(*args):
    return subprocess.run(["adb", *args], check=True, capture_output=True, text=True).stdout


def screen():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    return list(ET.fromstring(adb("shell", "cat", "/sdcard/ui.xml")).iter("node"))


def find(text=None, kind=None, wait=60):
    """Nodes whose text contains `text` or whose class ends with `kind`."""
    deadline = time.time() + wait
    while True:
        try:
            nodes = screen()
        except (subprocess.CalledProcessError, ET.ParseError):
            nodes = []
        found = [n for n in nodes
                 if (text is None or text.lower() in n.get("text", "").lower())
                 and (kind is None or n.get("class", "").endswith(kind))]
        if found:
            return found
        if time.time() > deadline:
            seen = [n.get("text") for n in nodes if n.get("text")]
            sys.exit(f"not on screen: {text or kind}; saw {seen}")
        time.sleep(2)


def tap(node):
    left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))
    time.sleep(1)


with open("smoke-bookmarks.html", "w") as f:
    f.write('<DL><DT><A HREF="https://a.example">A</A><DT><A HREF="https://b.example">B</A></DL>')
adb("push", "smoke-bookmarks.html", "/sdcard/Download/smoke-bookmarks.html")
adb("shell", "am", "start", "-n", f"{APP}/org.beeware.android.MainActivity")

find("Passphrase", wait=180)
for index in (0, 1):
    tap(find(kind="EditText")[index])
    adb("shell", "input", "text", SECRET)
    adb("shell", "input", "keyevent", "KEYCODE_BACK")  # close the keyboard
    time.sleep(1)
tap(find("Create", kind="Button")[0])
find("Your name")

tap(find("Bookmarks", kind="Button")[0])
tap(find("Import", kind="Button")[0])
time.sleep(3)
if not [n for n in screen() if "smoke-bookmarks" in n.get("text", "")]:
    tap([n for n in screen() if n.get("content-desc") == "Show roots"][0])
    tap(find("Download")[0])
tap(find("smoke-bookmarks")[0])
find("2 bookmarks")
tap(find("OK", kind="Button")[0])
find("Imported from smoke-bookmarks.html")
print("emulator smoke test passed")
