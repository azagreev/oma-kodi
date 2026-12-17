"""Run the pinned static legitAgent CLI. Never log scanner text or snippets."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCOPES = ("fixtures/notice", "fixtures/empty", "fixtures/form")
EXTENSIONS = {".html", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro"}
LEVELS = ("high", "medium", "low")
RULES = frozenset("""
    PDN.FORM.NO_CONSENT PDN.FORM.PRECHECKED_CONSENT PDN.FORM.NO_POLICY_LINK
    PDN.TRACKER.NO_CONSENT PDN.COOKIE.BEFORE_CONSENT PDN.COOKIE.NO_REJECT
    PDN.TRANSFER.FOREIGN_TRACKER CONSUMER.OFFER.MISSING CONSUMER.REQUISITES.MISSING
    CONSUMER.RETURN.MISSING PDN.POLICY.NO_LINK PDN.POLICY.INCOMPLETE
    ADV.ERID.MISSING PDN.LOCALIZATION.UNCLEAR PDN.ORG.RKN_NOTICE
""".split())
CLI_SHA256 = "1b3da7ef10b96d6d3caf1de03aac2545be8b7380698922b14407251a6af5fd05"


def require(condition):
    if not condition:
        raise ValueError("Invalid source, package or scan result")


def source_count(folder):
    require(folder.resolve(strict=True) == folder and folder.is_dir())
    require(not (folder / "legitagent.config.json").exists())
    count = 0
    for parent, directories, files in folder.walk(on_error=raise_io_error):
        for name in directories + files:
            path = parent / name
            require(not path.is_symlink() and not path.is_junction())
        for name in files:
            path = parent / name
            require(path.is_file() and path.stat().st_nlink == 1)
            if path.suffix.lower() in EXTENSIONS:
                count += 1
    require(count > 0)
    return count


def raise_io_error(error):
    raise error


def summarize(output, status, expected):
    result = json.loads(output)
    require(isinstance(result, dict) and status in (0, 1))
    require(type(result["scannedFileCount"]) is int and result["scannedFileCount"] == expected > 0)
    require(result["warnings"] == [] and result["suppressedFindings"] == [])
    require(isinstance(result["findings"], list))
    counts = Counter()
    rules = Counter()
    for item in result["findings"]:
        require(item["ruleId"] in RULES and item["severity"] in LEVELS and item["confidence"] in LEVELS)
        counts[item["severity"]] += 1
        rules[item["ruleId"]] += 1
    require(status == int(counts["high"] > 0))
    return {
        "files": expected,
        "severity": {level: counts[level] for level in LEVELS},
        "rules": dict(sorted(rules.items())),
    }


def scan(folder, modules):
    expected = source_count(folder)
    cli = modules / "@legit-agent/cli/dist/index.js"
    require(modules.resolve(strict=True) == modules and cli.resolve(strict=True) == cli)
    require(hashlib.sha256(cli.read_bytes()).hexdigest() == CLI_SHA256)
    node = shutil.which("node")
    require(node)
    # No inherited CI tokens, NODE_OPTIONS, provider variables or external config.
    env = {"SystemRoot": os.environ["SystemRoot"]} if os.name == "nt" else {}
    proc = subprocess.run(
        [node, "--permission", f"--allow-fs-read={modules}", f"--allow-fs-read={folder}",
         str(cli), "scan", str(folder), "--json"],
        cwd=modules, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
    )
    require(not proc.stderr)
    return summarize(proc.stdout, proc.returncode, expected)


def main():
    code = 0
    for scope in SCOPES:
        try:
            summary = scan(ROOT / scope, ROOT / "compliance/node_modules")
        except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, ValueError, TypeError):
            print(f"legitAgent {scope} ERROR incomplete scan or invalid input")
            code = 2
            continue
        print(f"legitAgent {scope} {json.dumps(summary, sort_keys=True)}")
        if summary["severity"]["high"]:
            code = max(code, 1)
    return 10 if code == 1 else code


if __name__ == "__main__":
    raise SystemExit(main())
