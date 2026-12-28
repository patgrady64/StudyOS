import unittest
from studyos.updates import version_tuple, release_url

class Updates(unittest.TestCase):
    def test_version(self):
        self.assertGreater(version_tuple('v1.10.0'), version_tuple('1.9.0'))
        with self.assertRaises(ValueError): version_tuple('v1.0.0-rc1')
    def test_repository(self):
        self.assertEqual(release_url('owner/StudyOS'), 'https://api.github.com/repos/owner/StudyOS/releases/latest')
        for value in ('https://evil.com', 'owner/../x', '../repo', 'a/b?x=1'):
            with self.assertRaises(ValueError): release_url(value)
