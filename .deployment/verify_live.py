#!/usr/bin/env python3
"""Read-only HTTPS file verification. Does not execute the game or claim device QA."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlsplit
import urllib.request

from promotion import read_site_directory


MIME = {
    ".html": {"text/html"}, ".js": {"application/javascript", "text/javascript"},
    ".wasm": {"application/wasm"}, ".png": {"image/png"},
    ".json": {"application/json"}, ".txt": {"text/plain"},
    ".pck": {"application/octet-stream", "binary/octet-stream", "application/x-godot-pack"},
}


def validate_base(url: str) -> str:
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.netloc or parts.username or parts.password
            or parts.query or parts.fragment or parts.path not in ("", "/")):
        raise ValueError("Use the HTTPS origin of the approved Willow static site")
    return url.rstrip("/")


class SameOriginRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, target):
        before, after = urlsplit(request.full_url), urlsplit(target)
        if after.scheme != "https" or (before.hostname, before.port) != (after.hostname, after.port):
            raise ValueError("Live file redirected outside the requested HTTPS origin")
        return super().redirect_request(request, fp, code, message, headers, target)


def verify_file(base: str, name: str, expected: bytes) -> dict:
    request = urllib.request.Request(base + ("/" if name == "index.html" else "/" + name),
        headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache", "User-Agent": "Willow-Live-Integrity-Check"})
    opener = urllib.request.build_opener(SameOriginRedirects())
    with opener.open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("Unexpected HTTP status for " + name)
        actual = response.read(len(expected) + 1)
        mime = response.headers.get_content_type()
    if len(actual) != len(expected) or hashlib.sha256(actual).digest() != hashlib.sha256(expected).digest():
        raise ValueError("Live file does not match the staged release: " + name)
    accepted = MIME.get(Path(name).suffix)
    if accepted is not None and mime not in accepted:
        raise ValueError("Unexpected content type for " + name + ": " + mime)
    return {"file": name, "bytes": len(actual), "mime": mime, "sha256_verified": True}


def verify(directory: Path, url: str, attempts: int = 1, delay: int = 15) -> dict:
    base = validate_base(url)
    if not 1 <= attempts <= 4 or not 0 <= delay <= 60:
        raise ValueError("Use 1-4 attempts and 0-60 seconds between attempts")
    files = read_site_directory(directory)
    for attempt in range(1, attempts + 1):
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                results = list(pool.map(lambda item: verify_file(base, item[0], item[1]), sorted(files.items())))
            build = json.loads(files["mobile/build.json"])
            return {"result": "verified", "url": base, "version": build["version"],
                    "archive_sha256": build["release_archive_sha256"], "attempt": attempt,
                    "files": results, "browser_execution": "not_performed", "physical_device_test": "not_performed"}
        except (OSError, ValueError) as error:
            if attempt == attempts:
                raise ValueError("Live release verification failed: " + str(error)) from error
            print("Live files do not all match yet; retrying after " + str(delay) + " seconds.", flush=True)
            time.sleep(delay)
    raise AssertionError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-directory", type=Path, required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--delay", type=int, default=15)
    args = parser.parse_args()
    try:
        result = verify(args.site_directory, args.url, args.attempts, args.delay)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
