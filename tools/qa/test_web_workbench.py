"""Exercise the actual HTTP workbench routes with an isolated build tree."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import main


class WebWorkbenchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.web = self.root/'frontend/dist'
        self.web.mkdir(parents=True)
        root = patch.object(main, 'ROOT', self.root)
        root.start()
        self.addCleanup(root.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def get(self, path=''):
        return self.client.get('/workbench/'+path)

    def test_shell_is_pinned_to_origin_and_never_cached(self):
        index = self.web/'index.html'
        index.write_text('<head><!-- gentactix:same-origin-workbench --></head>')
        for path in ('', 'index.html', '?backend=http://127.0.0.1:9'):
            response = self.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertIn('<meta name="gentactix-api" content="same-origin">', response.text)
            self.assertNotIn('127.0.0.1', response.text)
        self.assertIn('same-origin-workbench', index.read_text())

    def test_missing_and_old_build_give_actionable_message(self):
        for content in (None, '<head></head>', '<!-- gentactix:same-origin-workbench -->'*2):
            if content:
                (self.web/'index.html').write_text(content)
            response = self.get()
            self.assertEqual(response.status_code, 503)
            self.assertIn('npm --prefix frontend run build', response.text)
            self.assertEqual(response.headers['cache-control'], 'no-store')

    def test_assets_and_bootstrap_are_available(self):
        (self.web/'assets').mkdir()
        for name in ('assets/index-demo.js', 'assets/index-demo.css', 'startup-reload.js'):
            (self.web/name).write_text('/* test */')
            response = self.get(name)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.text, '/* test */')
            if name == 'startup-reload.js':
                self.assertEqual(response.headers['cache-control'], 'no-store')

    def test_other_files_and_external_origins_are_not_served(self):
        (self.web/'assets').mkdir()
        (self.web/'notes.txt').write_text('private')
        (self.web/'assets/link.js').symlink_to(self.web/'notes.txt')
        for path in ('notes.txt', 'assets/link.js', 'assets/missing.js', 'assets/unknown.txt'):
            self.assertEqual(self.get(path).status_code, 404)
        self.assertEqual(self.client.get('/workbench/', headers={'origin':'https://example.invalid'}).status_code, 403)
