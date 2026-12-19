#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_splash_screen
    # for specific
    python -m unittest tests.test_job_splash_screen.TestJobSplashScreen.test_options_defaults
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# package
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
    SplashScreenBadDimensionsError,
)
from qgis_deployment_toolbelt.jobs import job_splash_screen
from qgis_deployment_toolbelt.jobs.job_splash_screen import JobSplashScreenManager
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile


# #############################################################################
# ########## Classes ###############
# ##################################


class TestJobSplashScreen(unittest.TestCase):
    """Test splash screen manager job."""

    def test_options_defaults(self):
        """Without options (empty or no 'with' key), the defaults apply."""
        for raw_options in ({}, None):
            with self.subTest(options=raw_options):
                job = JobSplashScreenManager(options=raw_options)
                self.assertEqual(job.options.action, "create_or_restore")
                self.assertFalse(job.options.strict)

    def test_options_set(self):
        """Valid options are kept as set."""
        for action in ("create", "create_or_restore", "remove"):
            with self.subTest(action=action):
                job = JobSplashScreenManager(options={"action": action, "strict": True})
                self.assertEqual(job.options.action, action)
                self.assertTrue(job.options.strict)

    def test_options_deprecated_create(self):
        """The 'create' action is still accepted, with a deprecation warning."""
        with self.assertLogs(
            "qgis_deployment_toolbelt.jobs.options", level="WARNING"
        ) as logs:
            job = JobSplashScreenManager(options={"action": "create"})

        self.assertEqual(job.options.action, "create")
        self.assertIn("'create'", logs.output[0])
        self.assertIn("splash-screen-manager", logs.output[0])

        with self.assertNoLogs("qgis_deployment_toolbelt.jobs.options"):
            JobSplashScreenManager(options={"action": "create_or_restore"})

    def test_options_invalid(self):
        """Invalid options raise the QDT errors."""
        cases = (
            ([], TypeError),
            ({"unknown": 1}, JobOptionBadNameError),
            ({"action": "delete"}, JobOptionBadValueError),
            ({"strict": "yes"}, JobOptionBadValueTypeError),
            ({"strict": 1}, JobOptionBadValueTypeError),
        )
        for raw_options, expected_error in cases:
            with self.subTest(options=raw_options), self.assertRaises(expected_error):
                JobSplashScreenManager(options=raw_options)

    def run_job(self, options: dict, image_compliant: bool = True) -> tuple:
        """Run the job on a fake profile holding an images/splash.png file.

        Args:
            options: job options
            image_compliant: result of the image dimensions check

        Returns:
            tuple: mocks of set_customization_splash_screen and of the profile
                settings helper
        """
        with tempfile.TemporaryDirectory(prefix="QDT_test_splash_") as tmp_dir:
            Path(tmp_dir, "images").mkdir()
            Path(tmp_dir, "images", "splash.png").touch()
            installed = MagicMock(spec=QdtProfile)
            installed.name = "unit_test"
            installed.splash = None
            downloaded = MagicMock(path_in_qgis=Path(tmp_dir))
            downloaded.installed_profile = installed

            job = JobSplashScreenManager(options=options)
            with (
                patch.object(
                    job, "list_downloaded_profiles", return_value=[downloaded]
                ),
                patch.object(
                    job, "set_customization_splash_screen", return_value=True
                ) as set_splash,
                patch.object(
                    job_splash_screen,
                    "check_image_dimensions",
                    return_value=image_compliant,
                ),
            ):
                job.run()

        return set_splash, installed.get_qgis_ini_helper.return_value

    def test_run_create(self):
        """Create actions set the splash screen and enable UI customization."""
        for action in ("create", "create_or_restore"):
            with self.subTest(action=action):
                set_splash, qini_helper = self.run_job({"action": action})
                self.assertTrue(set_splash.call_args.kwargs["switch"])
                qini_helper.set_ui_customization_enabled.assert_called_once_with(
                    switch=True
                )

    def test_run_remove(self):
        """The remove action removes the splash screen only."""
        set_splash, qini_helper = self.run_job({"action": "remove"})
        set_splash.assert_called_once_with(qini_helper=qini_helper, switch=False)
        qini_helper.set_ui_customization_enabled.assert_not_called()

    def test_run_strict(self):
        """A non-compliant image stops the job only in strict mode."""
        with self.assertRaises(SplashScreenBadDimensionsError):
            self.run_job({"strict": True}, image_compliant=False)

        with self.assertLogs(job_splash_screen.logger, level="INFO") as logs:
            set_splash, _ = self.run_job({"strict": False}, image_compliant=False)
        self.assertTrue(set_splash.call_args.kwargs["switch"])
        self.assertIn("600x300", logs.output[0])


# ############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
