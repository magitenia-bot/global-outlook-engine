"""Verify an edition with Chromium, plus exact HTTP response bytes for a live URL."""
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def verify_http(url, expected, attempts):
    for attempt in range(attempts):
        try:
            request = Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "GlobalOutlook-QA/4"})
            with urlopen(request, timeout=20) as response:
                if response.status != 200 or response.url != url or response.headers.get_content_type() != "text/html":
                    raise ValueError(f"Unexpected HTTP response: {response.status}, {response.headers.get_content_type()}")
                if hashlib.sha256(response.read()).hexdigest() != expected:
                    raise ValueError("The live edition differs from the verified HTML bytes")
                return
        except (URLError, ValueError, TimeoutError):
            if attempt + 1 == attempts:
                raise
            time.sleep(8)


def verify_browser(browser, uri, qa, viewport="1365,900"):
    with tempfile.TemporaryDirectory() as profile:
        result = subprocess.run(
            [browser, "--headless", "--no-sandbox", "--disable-dev-shm-usage", "--disable-background-networking",
             f"--user-data-dir={profile}", f"--window-size={viewport}", "--dump-dom", uri],
            capture_output=True, text=True, timeout=60, check=True,
        ).stdout
    match = re.search(r'data-browser-qa="([^"]+)"', result)
    if not match or match[1] != "passed":
        failure = match[1] if match else "report DOM not rendered"
        raise ValueError(f"Chromium QA failed: {failure}")
    if f'name="global-outlook-date" content="{qa["analytical_day"]}"' not in result:
        raise ValueError("Unexpected analytical date")
    if f'name="global-outlook-generated-at" content="{qa["generated_at"]}"' not in result:
        raise ValueError("Unexpected generation timestamp")
    if re.findall(r'<tr data-id="(\d+)">', result) != qa["view_ids"]:
        raise ValueError("The archive ID sequence differs from the frozen snapshot")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--url")
    parser.add_argument("--browser", default="chromium")
    parser.add_argument("--attempts", type=int, default=1)
    args = parser.parse_args()
    qa = json.loads((args.directory / "qa.json").read_text(encoding="utf-8"))
    report = (args.directory / "report.html").resolve()
    if hashlib.sha256(report.read_bytes()).hexdigest() != qa["html_sha256"]:
        raise ValueError("Local HTML digest mismatch")
    if args.url:
        verify_http(args.url, qa["html_sha256"], args.attempts)
    uri = (args.url or report.as_uri()) + "#collaudo"
    for viewport in ("1365,900", "430,932"):
        verify_browser(args.browser, uri, qa, viewport)
    print(json.dumps({
        "http_status": 200 if args.url else None, "browser_verified": True,
        "matrix": [len(qa["managers"]), len(qa["asset_classes"])], "archive_ids": len(qa["view_ids"]),
        "html_sha256": qa["html_sha256"], "analytical_day": qa["analytical_day"], "generated_at": qa["generated_at"],
    }))


if __name__ == "__main__":
    main()
