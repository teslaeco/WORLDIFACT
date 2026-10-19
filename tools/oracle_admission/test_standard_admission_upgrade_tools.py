import contextlib
import io
import unittest
from unittest import mock

import cloud_shell_standard_admission as launcher
import install_standard_admission as installer


class StandardAdmissionUpgradeToolTests(unittest.TestCase):
    def test_installer_default_is_inert(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
                mock.patch.object(installer, 'install', side_effect=AssertionError('must not install')):
            installer.main([])
        self.assertIn('"phase": "PLAN_ONLY"', output.getvalue())
        self.assertIn('"paid_generation_requested": false', output.getvalue())

    def test_launcher_default_is_inert(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
                mock.patch.object(launcher, 'connection', side_effect=AssertionError('must not connect')):
            launcher.main([])
        self.assertIn('PLAN ONLY', output.getvalue())

    def test_launcher_rejects_non_exact_source_commit_before_connection(self):
        with self.assertRaises(launcher.LaunchError):
            launcher.exact_head(mock.Mock(), 'main')


if __name__ == '__main__':
    unittest.main()
