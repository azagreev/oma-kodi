"""Build a local Masterhost package. No login, password or upload."""
import argparse
import hashlib
import io
import json
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

if __package__:
    from .output_paths import ROOT, checked_file, prepare_outputs
else:
    from output_paths import ROOT, checked_file, prepare_outputs

HTML = "design/exports/Oma-Kodi-v3-preview.html"
ORDER = ("www/index.html", "www/preview/.htaccess", "www/preview/index.php",
         "red-private/.htaccess", "red-private/preview.html")


def load(name):
    return checked_file(ROOT / name).read_bytes()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def assemble(account):
    if not re.fullmatch(r"u[0-9]{4,10}", account):
        raise ValueError("Expected Masterhost hosting account u followed by digits")
    registry = json.loads(load("prototypes/registry.json"))
    entries = [v for v in registry["versions"] if v["status"] == "current"]
    if len(entries) != 1 or entries[0]["id"] != registry["current"] or entries[0]["entry"] != HTML:
        raise ValueError("Recheck Red export and dependencies before changing the release")
    payload = load(HTML)
    digest = sha(payload)
    if digest != entries[0]["sha256"] or digest != entries[0]["verification"]["testedSha256"]:
        raise ValueError("Preview does not match the reviewed file")
    auth_file = f"/home/{account}/red.omakodi.ru/red-private/.htpasswd"
    gate = load("deploy/red/preview.htaccess").replace(b"__AUTH_FILE__", auth_file.encode())
    handler = load("deploy/red/preview.php").replace(b"__PREVIEW_SHA256__", digest.encode())
    public = load("deploy/red/index.html")
    return dict(zip(ORDER, (public, gate, handler, b"Require all denied\n", payload), strict=True))


def archive(files):
    if tuple(files) != ORDER:
        raise ValueError("Unexpected release layout")
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive_file:
        for path, data in files.items():
            entry = ZipInfo(path, date_time=(2026, 12, 17, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o100600 if path.startswith("red-private/") else 0o100644) << 16
            archive_file.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(buf) as check:
        if tuple(check.namelist()) != ORDER or any(check.read(k) != v for k, v in files.items()):
            raise ValueError("ZIP round trip failed")
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True, help="hosting account, not the control panel login")
    files = assemble(parser.parse_args().account)
    data = archive(files)
    name = f"red-masterhost-{sha(data)[:12]}.zip"
    target = prepare_outputs(ROOT / "build/red-release", [name])[name]
    if not target.exists():
        with checked_file(target).open("xb") as stream:
            stream.write(data)
    if checked_file(target).read_bytes() != data:
        raise ValueError("Stored release differs from build")
    print(target.relative_to(ROOT).as_posix(), sha(data))


if __name__ == "__main__":
    main()
