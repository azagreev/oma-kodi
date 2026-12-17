"""Проверки в изолированных каталогах build/. Не запускают сборку и загрузку."""

import json
import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve(strict=True).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import output_paths
sys.path.pop(0)


class OutputPathsTest(unittest.TestCase):
    def setUp(self):
        build = ROOT / "build"
        output_paths.checked_file(build / "path-tests")
        build.mkdir(exist_ok=True)
        temp = TemporaryDirectory(dir=build, prefix="path-tests-")
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.project = base / "project"
        self.other = base / "other"
        self.build = self.project / "build"
        self.project.mkdir()
        self.other.mkdir()
        self.enterContext(patch.object(output_paths, "ROOT", self.project))

    def copy_script(self, name):
        copy = output_paths.checked_file(self.project / name)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, copy)
        return copy

    def redirect_directory(self, link, destination):
        if os.name == "nt":
            if not shutil.which("node"):
                self.skipTest("Node.js required to create a Windows junction")
            subprocess.run([
                "node", "-e", "require('fs').symlinkSync(process.argv[1], process.argv[2], 'junction')",
                destination, link,
            ], check=True)
            self.addCleanup(link.rmdir)
        else:
            link.symlink_to(destination, target_is_directory=True)

    def test_new_and_existing_output(self):
        folder = self.build / "draft"
        target = folder / "a.pdf"
        self.assertEqual(output_paths.prepare_outputs(folder, ["a.pdf"]), {"a.pdf": target})
        self.assertTrue(folder.is_dir())
        self.assertFalse(target.exists())
        target.touch()
        self.assertEqual(output_paths.checked_file(target), target)

    def test_escape_or_invalid_name_does_not_create_directory(self):
        for folder, name in [
            (self.other, "x"), (self.build / ".." / "docs", "x"),
            (self.build, "../x"), (self.build, ".."), (self.build, str(self.other / "x")),
        ]:
            with self.subTest(folder=folder, name=name), self.assertRaises(ValueError):
                output_paths.prepare_outputs(folder, [name])
        self.assertFalse(self.build.exists())

    def test_redirected_ancestor_before_mkdir(self):
        self.redirect_directory(self.build, self.other)
        with self.assertRaises(ValueError):
            output_paths.prepare_outputs(self.build / "fonts", ["one.ttf"])
        self.assertEqual(list(self.other.iterdir()), [])

    def test_symlink_detected_by_lstat(self):
        # Работает и там, где ОС запрещает создание символических ссылок.
        target = self.project / "link"
        with patch.object(Path, "lstat") as lstat:
            lstat.return_value.st_mode = stat.S_IFLNK
            with self.assertRaisesRegex(ValueError, "Redirected path"):
                output_paths.checked_file(target)

    def test_dangling_file_link(self):
        self.build.mkdir()
        try:
            (self.build / "x").symlink_to(self.other / "missing")
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:
                raise
            self.skipTest("File symlinks require Windows developer mode or symlink privileges")
        with self.assertRaises(ValueError):
            output_paths.prepare_outputs(self.build, ["x"])

    def test_scripts_reject_last_shared_file_before_processing(self):
        # Заглушки не дают проверкам запустить сеть, рендеринг или запись шрифтов.
        dependencies = {name: MagicMock() for name in (
            "pymupdf", "pypdf", "sheets", "fontTools.ttLib", "fontTools.varLib.instancer",
            "reportlab.lib.utils", "reportlab.pdfgen", "requests", "PIL",
        )}
        manifest = self.project / "assets/photos/sutochno/pics.txt"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("https://static.sutochno.ru/doc/files/objects/0/989/983/820x553/a.jpg\n" * 2)
        reference = self.other / "reference"
        reference.write_bytes(b"unchanged")
        for script, args, last in [
            ("build", [], "Sonnaya-Bukhta-Mobile.png"),
            ("build", ["--draft"], "draft/Sonnaya-Bukhta-Mobile.png"),
            ("fontprep", [], "fonts/CormorantGaramond600.ttf"),
            ("proof", [], "proofs/references.png"),
            ("getpics", ["--download"], "downloads/1.jpg"),
        ]:
            with self.subTest(script=script, args=args):
                target = self.build / last
                target.parent.mkdir(parents=True, exist_ok=True)
                target.hardlink_to(reference)
                copy = self.copy_script(f"scripts/{script}.py")
                with patch.dict(sys.modules, dependencies), patch.object(sys, "argv", [str(copy), *args]):
                    with self.assertRaisesRegex(ValueError, "unshared regular file"):
                        runpy.run_path(str(copy), run_name="__main__")
                self.assertEqual(reference.read_bytes(), b"unchanged")
        dependencies["sheets"].draw.assert_not_called()
        dependencies["requests"].Session.assert_not_called()
        dependencies["fontTools.ttLib"].TTFont.assert_not_called()
        dependencies["reportlab.pdfgen"].canvas.Canvas.assert_not_called()

    def test_house_checks_cwd_and_both_outputs_even_with_optimization(self):
        house = self.copy_script("design/island/house/generate.py")
        self.copy_script("scripts/output_paths.py")
        case = [sys.executable, "-B", "-O", house]
        other = subprocess.run(case, cwd=self.other, capture_output=True, text=True)
        self.assertNotEqual(other.returncode, 0)
        self.assertIn("repository root", other.stderr)
        (house.parent / "winter.glb").mkdir()
        same = subprocess.run(case, cwd=self.project, capture_output=True, text=True)
        self.assertNotEqual(same.returncode, 0)
        self.assertIn("unshared regular file", same.stderr)
        self.assertFalse((house.parent / "house.glb").exists())
        self.assertEqual(list(self.other.iterdir()), [])

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_book_uses_script_root_and_checks_dirs_and_files_without_writes(self):
        book = self.copy_script("scripts/loyalty/book.mjs")
        command = ["node", book, "--check-paths"]
        result = subprocess.run(command, cwd=self.other, capture_output=True, text=True, check=True)
        paths = json.loads(result.stdout)
        self.assertEqual(Path(paths["output"]), self.project / "docs/finance/Oma-Kodi-loyalty.xlsx")
        self.assertEqual(Path(paths["stage"]), self.build / "loyalty-book/journal.xlsx")
        self.assertEqual(Path(paths["preview"]), self.build / "loyalty-book/journal.png")
        self.assertFalse(self.build.exists())
        self.redirect_directory(self.build, self.other)
        bad = subprocess.run(command, cwd=self.other, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("Redirected path", bad.stderr)
        self.assertEqual(list(self.other.iterdir()), [])
        output = self.project / "docs/finance/Oma-Kodi-loyalty.xlsx"
        output.parent.mkdir(parents=True)
        output.hardlink_to(book)
        bad = subprocess.run(command, cwd=self.other, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("Invalid path", bad.stderr)


if __name__ == "__main__":
    unittest.main()
