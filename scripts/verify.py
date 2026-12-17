"""Проверка содержимого исходной поставки на стандартном Python."""
from hashlib import file_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    failed = []
    lines = (ROOT / "manifest.sha256").read_text(encoding="utf-8").splitlines()
    if not lines:
        raise SystemExit("Empty manifest")
    for entry in lines:
        digest, name = entry.split("  ", 1)
        source = (ROOT / name).resolve()
        if not source.is_relative_to(ROOT) or not source.is_file():
            failed.append(name)
            continue
        with source.open("rb") as data:
            if file_digest(data, "sha256").hexdigest() != digest:
                failed.append(name)
    if failed:
        raise SystemExit("Missing or changed files:\n" + "\n".join(failed))
    print(f"SHA-256 OK: {len(lines)} files")


if __name__ == "__main__":
    main()
