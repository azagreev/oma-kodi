"""Verify the design review profile and, on request, its source and review record."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import urllib.request

REV = "4f2dbb67e64969a9a30ab00742f2d55d66ddec2b"
DIGEST = "d63dc39439cf615cdccfdf7acd2301e0c3ce5e1e56a89b60617fa190f7511512"
REPO = "nextlevelbuilder/ui-ux-pro-max-skill"
PATH = f"{REV}/src/ui-ux-pro-max/data/ux-guidelines.csv"
URL = f"https://raw.githubusercontent.com/{REPO}/{PATH}"
LINK = f"https://github.com/{REPO}/blob/{PATH}"
RULES = {
    "32": "Loading Buttons", "36": "Color Contrast", "41": "Keyboard Navigation",
    "54": "Input Labels", "69": "Horizontal Scroll", "80": "Error Recovery",
    "104": "Target Size (Minimum)", "109": "Focusable Error Summary",
}
CHECKS = {"phone": "69, 104", "access": "36, 41, 54", "guest": "54, 32",
          "host": "32, 54", "recovery": "80, 109"}


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def verify_catalog(data):
    require(hashlib.sha256(data).hexdigest() == DIGEST, "Unexpected UX catalog hash")
    rules = {r["No"]: r["Issue"] for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig")))}
    for key, name in RULES.items():
        require(rules.get(key) == name, f"Rule mismatch {key}")


def verify_record(record, sha):
    require(re.fullmatch("[0-9a-f]{40}", sha) and record.get("sha") == sha, "Wrong revision")
    require(record.get("independent") is True and record.get("clean_context") is True,
            "Missing independent review declaration")
    require(record.get("reviewer", "").strip() and record.get("author", "").strip()
            and record["reviewer"].strip().casefold() != record["author"].strip().casefold(),
            "Expected distinct reviewer and author")
    for key in CHECKS:
        row = record.get("checks", {}).get(key, {})
        require(row.get("status") == "pass" and all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("steps", "observed", "evidence")), f"Missing or incomplete review: {key}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="store_true")
    parser.add_argument("--sha")
    args = parser.parse_args()
    text = Path(__file__).with_name("README.md").read_text(encoding="utf-8")
    require(f"]({LINK})" in text and DIGEST in text, "Check UX source link and hash")
    for key, ids in CHECKS.items():
        require(f"| {key} | {ids} |" in text, f"Check UX criteria: {key}")
    print("UX profile verified")
    if args.source:
        with urllib.request.urlopen(URL, timeout=15) as response:
            require(response.geturl() == URL, "Unexpected UX catalog location")
            verify_catalog(response.read(100_000))
        print("UX catalog SHA-256 and rule IDs verified")
    if args.sha is not None:
        verify_record(json.load(sys.stdin), args.sha)
        print("Review record structure and revision verified")
    print("No interface exercised by this check.")


if __name__ == "__main__":
    main()
