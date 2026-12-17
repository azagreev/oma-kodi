"""Exercise V2 publication with a miniature render inside build/."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve(strict=True).parents[1]
sys.path.insert(0, str(ROOT / 'prototypes/red/landing/v2'))
import pack
sys.path.pop(0)


def snapshot(directory):
    return {p.relative_to(directory): p.read_bytes()
            for p in directory.rglob('*') if p.is_file()}


class PackTests(unittest.TestCase):
    def setUp(self):
        build = ROOT / 'build'
        pack.checked_file(build / 'pack-test-check')
        build.mkdir(exist_ok=True)
        self.base = Path(self.enterContext(TemporaryDirectory(dir=build, prefix='pack-test-')))
        pack.checked_file(self.base / 'check')
        self.out = self.base / 'exports'
        self.work = self.base / 'work'
        self.site = self.out / pack.SITE
        self.enterContext(patch.multiple(pack, OUT=self.out, WORK=self.work, render=self.render))
        self.picture = b'original WebP'
        pack.main()
        self.before = snapshot(self.out)
        self.picture = b'replacement WebP'

    def render(self, write):
        filename = 'files/' + sha256(self.picture).hexdigest()[:10] + '-picture.webp'
        write(pack.HTML, b'inline ' + self.picture)
        write(pack.SITE / filename, self.picture)
        for name in ('index.html', 'house.json', 'ideas.json', 'site.js', 'site.css', 'map.js', 'tour.js'):
            write(pack.SITE / name, filename if name == 'site.js' else name)

    def test_changed_webp_replaces_set_and_retains_previous_copy(self):
        pack.main()
        assets = list((self.site / 'files').iterdir())
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].read_bytes(), self.picture)
        self.assertEqual((self.site / 'site.js').read_text(), 'files/' + assets[0].name)
        self.assertEqual((self.out / pack.HTML).read_bytes(), b'inline ' + self.picture)
        with zipfile.ZipFile(self.out / pack.ZIP) as z:
            files = snapshot(self.site)
            self.assertCountEqual(z.namelist(), [p.as_posix() for p in files])
            for path, data in files.items():
                self.assertEqual(z.read(path.as_posix()), data)
        backups = [p.parent for p in self.work.glob('pack-*/previous/*.zip')]
        self.assertEqual(len(backups), 1)
        self.assertEqual(snapshot(backups[0]), self.before)

    def test_unknown_file_even_with_valid_hash_is_never_displaced(self):
        data = b'notes'
        for path in (self.site / 'notes', self.site / 'files/extra.webp',
                     self.site / 'files' / (sha256(data).hexdigest()[:10] + '-extra.webp')):
            with self.subTest(path=path):
                pack.checked_file(path).write_bytes(data)
                original = snapshot(self.out)
                with self.assertRaises(ValueError):
                    pack.main()
                self.assertEqual(snapshot(self.out), original)
                pack.checked_file(path).unlink()

    def test_invalid_archive_leaves_published_set_untouched(self):
        def wrong_bytes(archive, path, name):
            archive.writestr(name, b'bad')
        with patch.object(zipfile.ZipFile, 'write', wrong_bytes):
            with self.assertRaisesRegex(ValueError, 'ZIP content mismatch'):
                pack.main()
        self.assertEqual(snapshot(self.out), self.before)

    def test_broken_references_and_slots_leave_published_set_untouched(self):
        index = pack.SITE / 'index.html'
        for target, extra in (
            (pack.HTML, '<img src="files/missing.webp">'),
            (pack.HTML, '<script src="site.js"></script>'),
            (index, '<img src="files/missing.webp">'),
            (index, '<video poster="missing.webp"></video>'),
            (index, '<source srcset="data:image/webp;base64,AA== 1x, missing.webp 2x">'),
            (index, '<img srcset="site.js, missing.webp">'),
            (index, '<link href="missing.css" rel="stylesheet">'),
            (index, '<div style="background:url(missing.webp)"></div>'),
            (pack.HTML, '<style>div{background:url("missing.webp")}</style>'),
            (pack.SITE / 'site.css', "div { background: url('files/missing.webp') }"),
            (index, '<span>{{missing-value}}</span>'),
            (pack.HTML, '<!--UNRESOLVED-->'),
            (index, '@@SUMMER@@'),
        ):
            def broken_render(write):
                def inject(name, data):
                    if name == target:
                        data = (data.decode() if isinstance(data, bytes) else data) + extra
                    write(name, data)
                self.render(inject)

            with self.subTest(target=target, extra=extra), patch.object(pack, 'render', broken_render):
                with self.assertRaisesRegex(ValueError, 'Missing local resource|Unresolved template slot'):
                    pack.main()
                self.assertEqual(snapshot(self.out), self.before)

    def test_inline_data_and_staged_resources_resolve(self):
        inline = pack.Dependencies(pack.HTML, ())
        inline.feed('<a href="#home"></a><a href="https://example.org"></a>'
                    '<img srcset="data:image/webp;base64,AA== 1x, data:image/webp;base64,AQ== 2x">')
        inline.close()
        staged = pack.Dependencies('index.html', {'site.css', 'files/photo.webp'})
        staged.feed('<link href="./site.css?v=1"><img src="files/photo.webp#full">'
                    '<style>.hero {background:url("files/photo.webp")}</style>')
        staged.close()

    def test_rollback_at_each_move_and_retry(self):
        rename = Path.rename
        for fail_at in range(1, 7):
            count = 0

            def interrupted(path, target):
                nonlocal count
                count += 1
                if count == fail_at:
                    raise PermissionError('locked')
                return rename(path, target)

            with self.subTest(step=fail_at), patch.object(Path, 'rename', interrupted):
                with self.assertRaisesRegex(PermissionError, 'locked'):
                    pack.main()
                self.assertEqual(snapshot(self.out), self.before)
        pack.main()
        self.assertNotEqual(snapshot(self.out), self.before)

    def test_busy_lock_preserved(self):
        lock = self.work / '.pack-lock'
        pack.checked_file(lock / 'check')
        lock.mkdir()
        with self.assertRaises(FileExistsError):
            pack.main()
        self.assertTrue(lock.is_dir())
        self.assertEqual(snapshot(self.out), self.before)

    def test_hardlink_or_traversal_aborts_before_publication(self):
        with patch.object(pack, 'WORK', self.work / '..' / 'other'):
            with self.assertRaises(ValueError):
                pack.main()
        self.assertFalse((self.base / 'other').exists())
        pack.checked_file(self.base / 'link').hardlink_to(self.out / pack.HTML)
        with self.assertRaisesRegex(ValueError, 'unshared regular file'):
            pack.main()
        self.assertEqual(snapshot(self.out), self.before)

    def test_redirected_work_rejected_before_writing(self):
        link = self.base / 'redirect'
        pack.checked_file(link)
        if os.name == 'nt':
            if not shutil.which('node'):
                self.skipTest('Node.js required to create a junction')
            subprocess.run(['node', '-e',
                            "require('fs').symlinkSync(process.argv[1], process.argv[2], 'junction')",
                            self.out, link], check=True)
            self.addCleanup(link.rmdir)
        else:
            link.symlink_to(self.out, target_is_directory=True)
            self.addCleanup(link.unlink)
        with patch.object(pack, 'WORK', link):
            with self.assertRaisesRegex(ValueError, 'Redirected path'):
                pack.main()
        self.assertEqual(snapshot(self.out), self.before)


if __name__ == '__main__':
    unittest.main()
