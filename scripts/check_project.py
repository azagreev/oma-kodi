"""Read-only checks for the complete local workspace (including private source folders)."""
from functools import lru_cache
from hashlib import file_digest
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ("docs/sources/history/", "research/market/2026-12-16-omakodi-scope/material/")
LOCAL_LINK = re.compile(r"\]\(([^()\n]+)\)")


def checked(path):
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT) or not resolved.exists():
        raise ValueError(f"Missing or outside project: {path}")
    return resolved


def documents():
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [name for name in dirs if name not in
                   (".git", ".venv", "venv", "node_modules", "build", "__pycache__")]
        for name in files:
            path = Path(folder, name)
            if name.endswith(".md") and not path.relative_to(ROOT).as_posix().startswith(HISTORY):
                yield checked(path)


class Targets(HTMLParser):
    """Collect real fragment targets, ignoring scripts and comments."""

    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if value and (key == "id" or (tag == "a" and key == "name")):
                self.ids.add(value)


@lru_cache(maxsize=64)
def anchors(path):
    text = path.read_text(encoding="utf-8-sig")
    parser = Targets()
    parser.feed(text)
    parser.close()
    ids = parser.ids
    if path.suffix == ".md":
        for header in re.findall(r"^#{1,6}\s+([^\n]+)", text, re.M):
            label = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", header)
            label = re.sub(r"[^\w -]", "", label.lower()).strip()
            ids.update((label.replace(" ", "-"), re.sub(r" +", "-", label)))
    if path.name == "house.html" and "=> '#' + key === location.hash" in text:
        ids.update(re.findall(r"^\s*\['([a-z]+)',", text, re.M))
    return ids


def verify_link(source, ref):
    url = urlsplit(ref.strip("<>"))
    if url.scheme in {"http", "https", "mailto", "tel", "codex", "data"} or url.netloc:
        return False
    if url.scheme or Path(unquote(url.path)).is_absolute():
        raise ValueError("Absolute local links are not portable")
    target = checked(source.parent / unquote(url.path)) if url.path else source
    tag = unquote(url.fragment)
    if not tag:
        return True
    line = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", tag)
    if line:
        if target.suffix in {".html", ".htm"}:
            raise ValueError("Use an HTML id for a browser link")
        first, last = int(line[1]), int(line[2] or line[1])
        with target.open(encoding="utf-8-sig") as stream:
            if not 1 <= first <= last <= sum(1 for _ in stream):
                raise ValueError("Invalid source line")
    elif target.suffix in {".md", ".html"} and tag not in anchors(target):
        raise ValueError("Missing anchor")
    return True


def check_registry():
    data = json.loads((ROOT / "prototypes/registry.json").read_text(encoding="utf-8"))
    versions = data["versions"]
    ids = {item["id"] for item in versions}
    if len(ids) != len(versions) or [v["id"] for v in versions if v["status"] == "current"] != [data["current"]]:
        raise ValueError("Expected unique versions and a single current preview")
    for version in versions:
        info = version["verification"]
        if version["parent"] is not None and version["parent"] not in ids:
            raise ValueError(version["parent"])
        for ref in [version["source"], version["builder"], version["description"],
                    info["report"], *info["checks"]]:
            checked(ROOT / ref)
        for record in [version, version.get("staged"), version.get("archive")]:
            if not record:
                continue
            path = checked(ROOT / record.get("file", record["entry"]))
            with path.open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != record["sha256"]:
                    raise ValueError(f"Registry SHA mismatch: {path.name}")
            if "file" in record:
                with ZipFile(path) as bundle:
                    if record["entry"] not in bundle.namelist() or bundle.testzip() is not None:
                        raise ValueError(f"Invalid archive: {path.name}")
        if version["status"] != "archive" and version["sha256"] != info["testedSha256"]:
            raise ValueError(f"Preview changed since last verification: {version['id']}")
    return len(versions)


def main():
    errors = []
    pages = links = 0
    for path in documents():
        pages += 1
        for raw in LOCAL_LINK.findall(path.read_text(encoding="utf-8-sig")):
            try:
                links += verify_link(path, raw)
            except (OSError, ValueError) as exc:
                errors.append(f"{path.relative_to(ROOT)}: {raw} ({exc})")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"OK: {pages} documents, {links} local links, {check_registry()} prototype records")


if __name__ == "__main__":
    main()
