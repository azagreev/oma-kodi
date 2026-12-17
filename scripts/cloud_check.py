"""Cloud-only profile. The local release registry remains a separate verification."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from check_project import documents, LOCAL_LINK, verify_link, ROOT


def manifest():
    rows = []
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git","build","__pycache__",".venv")]
        for entry in dirs + names:
            p = Path(folder) / entry
            if p.resolve() != p or p.is_symlink():
                raise SystemExit("Redirected path")
        for entry in names:
            p = Path(folder) / entry
            f = p.relative_to(ROOT).as_posix()
            if f == "manifest.sha256":
                continue
            if "\n" in f or p.stat().st_nlink != 1:
                raise SystemExit("Invalid file")
            rows.append((f, hashlib.sha256(p.read_bytes()).hexdigest()))
    return "".join(h+"  "+f+"\n" for f,h in sorted(rows)).encode()


def run(*args):
    subprocess.run(args,cwd=ROOT,check=True)


def main():
    target = ROOT / "manifest.sha256"
    if sys.argv[1:] == ["--refresh"]:
        if target.is_symlink() or target.resolve() != target or (target.exists() and target.stat().st_nlink != 1):
            raise SystemExit("Unsafe manifest")
        target.write_bytes(manifest())
        return
    if len(sys.argv)>1 or manifest() != target.read_bytes():
        raise SystemExit("Cloud inventory mismatch")
    py = [sys.executable, "-B"]
    run(*py, "scripts/verify.py")
    errors = 0
    for page in documents():
        for ref in LOCAL_LINK.findall(page.read_text(encoding="utf-8-sig")):
            try:
                verify_link(page,ref)
            except (ValueError,OSError):
                print("Missing target in", page.relative_to(ROOT),ref[:100])
                errors += 1
    if errors:
        raise SystemExit("Broken local references")
    run(*py, "pipeline/check.py")
    for folder in ("tests","knowledge","pipeline"):
        run(*py,"-m","unittest","discover","-s",folder)
    run("node","--test","prototypes/red/landing/v2/test-rates.cjs")
    if (ROOT / "pilot").exists():
        for folder in sorted((ROOT / "pilot").iterdir()):
            if folder.name not in ("red-01","red-02"):
                raise SystemExit("Unexpected pilot")
            if (folder / "test_model.py").exists():
                run(*py, "-m", "unittest","discover","-s",str(folder))


if __name__ == "__main__":
    main()
