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


def check_pilot(py, folder, state):
    if state in ("blocked", "waiting_evidence", "plan_review", "revise",
                 "approved_plan", "escalated"):
        print(folder.name, state, "model on hold, no acceptance. Keep the failing run as evidence.")
        return
    if state not in ("work", "review", "accepted"):
        raise SystemExit("Unexpected pilot state")
    if state in ("review", "accepted") or (folder / "test_model.py").exists():
        run(*py, "scripts/run_pilot.py",str(folder))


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
    output = subprocess.check_output([*py,"pipeline/check.py"],cwd=ROOT,text=True)
    print(output,end="")
    states = {row[0]:row[1] for row in map(str.split,output.splitlines())
              if len(row)>1 and row[0] in ("red-01","red-02")}
    run(*py, "ux/check.py")
    run(*py, ".agents/skills/humanizer-ru/scripts/lint.py", "--self-test")
    for folder in ("tests","pipeline","compliance","ux"):
        run(*py,"-m","unittest","discover","-s",folder)
    if (ROOT / "pilot").exists():
        for folder in sorted((ROOT / "pilot").iterdir()):
            if folder.name not in ("red-01","red-02"):
                raise SystemExit("Unexpected pilot")
            check_pilot(py,folder,states[folder.name])


if __name__ == "__main__":
    main()
