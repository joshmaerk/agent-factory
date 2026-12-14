import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('check_repo', ROOT/'engineering/check_repo.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class EngineeringTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(check.validate_profiles(ROOT), [])

    def test_root_readme_links(self):
        self.assertEqual(check.readme_links(ROOT), [])

    def test_secret_pattern(self):
        self.assertTrue(check.scan_text('ghp_'+'a'*36))
        self.assertTrue(check.scan_text('-----BEGIN '+'PRIVATE KEY-----'))
        self.assertFalse(check.scan_text('use a secret manager'))

    def test_sensitive_filenames(self):
        for name in ('.env','.env.local','cert.pfx','key.pem','.token_cache.bin'):
            self.assertTrue(check.risky_filename(pathlib.Path(name)))
        self.assertFalse(check.risky_filename(pathlib.Path('.env.example')))

    def test_no_read_local_env(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root/'.env').write_text('ghp_'+'a'*36)
            errors, skipped = check.scan_repository(root, False)
            self.assertEqual(errors, [])
            self.assertEqual(skipped, 1)

    def test_tracked_secret_file_detected(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            p = root/'.env'; p.write_text('test')
            with patch.object(check, 'candidate_paths', return_value=[p]):
                errors, _ = check.scan_repository(root, True)
            self.assertEqual(len(errors), 1)

    def test_frontmatter_duplicate_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)/'a.md'; p.write_text('---\nname: a\nname: b\n---\nbody\n')
            with self.assertRaises(ValueError):
                check.frontmatter(p)

    def test_secret_value_not_in_error(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            token = 'ghp_'+'z'*36
            (root/'x.py').write_text(token)
            errors, _ = check.scan_repository(root, False)
            self.assertTrue(errors)
            self.assertNotIn(token, str(errors))


if __name__ == '__main__':
    unittest.main()
