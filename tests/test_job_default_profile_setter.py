#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_default_profile_setter
    # for specific
    python -m unittest tests.test_job_default_profile_setter.TestJobDefaultProfileSetter.test_job_default_profile_setter_run
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import tempfile
import unittest
from pathlib import Path

# package
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
    JobOptionMissingError,
)
from qgis_deployment_toolbelt.jobs.job_default_profile_setter import (
    JobDefaultProfileSetter,
)


# #############################################################################
# ########## Classes ###############
# ##################################
class TestJobDefaultProfileSetter(unittest.TestCase):
    """Test default profile setter job."""

    # -- Standard methods --------------------------------------------------------
    @classmethod
    def setUpClass(cls):
        """Executed when module is loaded before any test."""
        cls.default_profile_setter_job = JobDefaultProfileSetter(
            options={"profile": "qdt_test_profile_minimal"}
        )
        cls.default_profile_setter_job.qgis_profiles_path = (
            Path(tempfile.mkdtemp()) / "profiles"
        )
        cls.default_profile_setter_job.qgis_profiles_path.mkdir(
            parents=True, exist_ok=True
        )
        cls.profiles_ini = (
            cls.default_profile_setter_job.qgis_profiles_path / "profiles.ini"
        )

        # simulate a QGIS profiles folder structure in the temp folder
        fixtures_profiles_folder = Path("tests/fixtures/profiles")
        for p in fixtures_profiles_folder.glob("good_profile_*.json"):
            dest_file = cls.default_profile_setter_job.qgis_profiles_path.joinpath(
                f"test_{p.stem}/profile.json"
            )
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            dest_file.write_text(p.read_text(encoding="UTF-8"), encoding="UTF-8")

    def tearDown(self):
        """Executed after each test."""
        self.profiles_ini.unlink(missing_ok=True)

    def _job_with_policy(self, policy: int) -> JobDefaultProfileSetter:
        """Job forcing the selection policy, on the same profiles folder."""
        job = JobDefaultProfileSetter(
            options={
                "profile": "qdt_test_profile_minimal",
                "force_profile_selection_policy": policy,
            }
        )
        job.qgis_profiles_path = self.default_profile_setter_job.qgis_profiles_path
        return job

    # -- OPTIONS -------------------------------------------------------
    def test_options_defaults(self):
        """Only the profile is required, the selection policy is left as is."""
        job = JobDefaultProfileSetter(options={"profile": "conf_qgis_fr"})
        self.assertEqual(job.options.profile, "conf_qgis_fr")
        self.assertIsNone(job.options.force_profile_selection_policy)

    def test_options_set(self):
        """Valid options are kept as set."""
        for policy in (0, 1, 2):
            with self.subTest(policy=policy):
                job = JobDefaultProfileSetter(
                    options={
                        "profile": "conf_qgis_fr",
                        "force_profile_selection_policy": policy,
                    }
                )
                self.assertEqual(job.options.force_profile_selection_policy, policy)

    def test_options_invalid(self):
        """Invalid options raise the matching QDT errors."""
        cases = (
            # profile is required
            (None, JobOptionMissingError),
            ({}, JobOptionMissingError),
            ({"force_profile_selection_policy": 1}, JobOptionMissingError),
            ({"profile": "conf_qgis_fr", "unknown": True}, JobOptionBadNameError),
            ({"profile": 1}, JobOptionBadValueTypeError),
            # QGIS only knows 0, 1 and 2
            (
                {"profile": "conf_qgis_fr", "force_profile_selection_policy": 3},
                JobOptionBadValueError,
            ),
            (
                {"profile": "conf_qgis_fr", "force_profile_selection_policy": -1},
                JobOptionBadValueError,
            ),
            # booleans (format before 0.40.0) and equal floats are not integers
            (
                {"profile": "conf_qgis_fr", "force_profile_selection_policy": True},
                JobOptionBadValueTypeError,
            ),
            (
                {"profile": "conf_qgis_fr", "force_profile_selection_policy": 1.0},
                JobOptionBadValueTypeError,
            ),
            (
                {"profile": "conf_qgis_fr", "force_profile_selection_policy": "1"},
                JobOptionBadValueTypeError,
            ),
        )
        for raw_options, expected_error in cases:
            with self.subTest(options=raw_options), self.assertRaises(expected_error):
                JobDefaultProfileSetter(options=raw_options)

    # -- TESTS --------------------------------------------------------------------
    def test_job_default_profile_setter_run(self):
        """Run the job."""
        self.assertFalse(self.profiles_ini.exists())
        self.default_profile_setter_job.run()
        self.assertTrue(self.profiles_ini.exists())

        content = self.profiles_ini.read_text()
        expected_content = "[core]\ndefaultProfile=qdt_test_profile_minimal"
        self.assertEqual(content, expected_content)

    def test_job_default_profile_setter_run_with_existing_profiles_ini(self):
        """Run the job with existing profiles.ini."""
        # first without selectionPolicy
        self.profiles_ini.write_text("[core]\ndefaultProfile=existing_profile")
        self.default_profile_setter_job.run()
        self.assertTrue(self.profiles_ini.exists())

        content = self.profiles_ini.read_text()
        expected_content = "[core]\ndefaultProfile=qdt_test_profile_minimal\n\n"
        self.assertEqual(content, expected_content)

        # then with selectionPolicy
        self.profiles_ini.write_text(
            "[core]\ndefaultProfile=existing_profile\nselectionPolicy=2"
        )
        self.default_profile_setter_job.run()
        self.assertTrue(self.profiles_ini.exists())

        content = self.profiles_ini.read_text()
        expected_content = (
            "[core]\ndefaultProfile=qdt_test_profile_minimal\nselectionPolicy=2\n\n"
        )
        self.assertEqual(content, expected_content)

    def test_job_default_profile_setter_run_with_force_profile_selection_policy(self):
        """Run the job with force profile selection policy."""
        job = self._job_with_policy(1)

        # first without profiles.ini
        job.run()
        self.assertTrue(self.profiles_ini.exists())
        content = self.profiles_ini.read_text()
        expected_content = (
            "[core]\ndefaultProfile=qdt_test_profile_minimal\nselectionPolicy=1"
        )
        self.assertEqual(content, expected_content)

        # then with existing profiles.ini
        self.profiles_ini.write_text("[core]\ndefaultProfile=existing_profile")
        job.run()
        self.assertTrue(self.profiles_ini.exists())

        content = self.profiles_ini.read_text()
        expected_content = (
            "[core]\ndefaultProfile=qdt_test_profile_minimal\nselectionPolicy=1\n\n"
        )
        self.assertEqual(content, expected_content)

        # then with existing profiles.ini and existing selectionPolicy
        self.profiles_ini.write_text(
            "[core]\ndefaultProfile=existing_profile\nselectionPolicy=2"
        )
        job.run()
        self.assertTrue(self.profiles_ini.exists())

        content = self.profiles_ini.read_text()
        expected_content = (
            "[core]\ndefaultProfile=qdt_test_profile_minimal\nselectionPolicy=1\n\n"
        )
        self.assertEqual(content, expected_content)

        self._job_with_policy(2).run()
        self.assertTrue(self.profiles_ini.exists())
        content = self.profiles_ini.read_text()
        expected_content = (
            "[core]\ndefaultProfile=qdt_test_profile_minimal\nselectionPolicy=2\n\n"
        )
        self.assertEqual(content, expected_content)

        self._job_with_policy(0).run()
        self.assertTrue(self.profiles_ini.exists())
        content = self.profiles_ini.read_text()
        expected_content = (
            "[core]\ndefaultProfile=qdt_test_profile_minimal\nselectionPolicy=0\n\n"
        )
        self.assertEqual(content, expected_content)
