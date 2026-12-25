"""Run the tests of the parents' view (tests/frontend/card.html) in a headless Chrome.

Usage: python scripts/check_card.py [path to Chrome or Chromium]

Chrome's virtual clock skips the waiting, so a minute of silence takes no minute.
"""

from __future__ import annotations

from functools import partial
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parent.parent
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "/opt/pw-browsers/chromium")


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - the name is given
        """Requests are not worth a line."""


def main() -> int:
    """Return 0 if every check passed."""
    browser = sys.argv[1] if len(sys.argv) > 1 else next(filter(None, map(shutil.which, BROWSERS)), None)
    if browser is None:
        print("No Chrome found; give its path as the argument.")
        return 2
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    page = f"http://127.0.0.1:{server.server_port}/tests/frontend/card.html"
    command = [
        browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=600000", "--dump-dom", page,
    ]
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    server.shutdown()
    match = re.search(r"<pre>(.*?)</pre>", done.stdout, re.DOTALL)
    if match is None:
        print("The page did not finish.", done.stderr[-2000:], sep="\n")
        return 1
    lines = unescape(match[1]).splitlines()
    print(*lines, sep="\n")
    failed = sum(line.startswith("FAIL") for line in lines)
    print(f"{len(lines) - failed} of {len(lines)} checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
