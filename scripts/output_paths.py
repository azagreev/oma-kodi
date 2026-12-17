"""Проверка путей перед записью файлов проекта."""

import stat
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve(strict=True).parents[1]


def checked_file(path: Path) -> Path:
    """Допускаем отсутствующие файлы, но не перенаправления и жёсткие ссылки."""
    relative = path.relative_to(ROOT)
    if not relative.parts or ".." in relative.parts:
        raise ValueError(f"Invalid project path: {path}")
    current = ROOT
    for part in relative.parts:
        current /= part
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        # На Windows junction имеет тип каталога. Проверяем и reparse point.
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"Redirected path: {current}")
        if current == path:
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError(f"Expected an unshared regular file: {path}")
        elif not stat.S_ISDIR(info.st_mode):
            raise NotADirectoryError(current)
    if path.resolve() != path:
        raise ValueError(f"Redirected path: {path}")
    return path


def prepare_outputs(directory: Path, names: Iterable[str]) -> dict[str, Path]:
    """Проверяем весь набор до создания каталога или первого файла в build/."""
    if not directory.is_relative_to(ROOT / "build"):
        raise ValueError(f"Expected a build directory: {directory}")
    targets = {}
    for name in names:
        if not name or Path(name).name != name:
            raise ValueError(f"Invalid output name: {name}")
        targets[name] = checked_file(directory / name)
    if targets:
        directory.mkdir(parents=True, exist_ok=True)
    return targets
