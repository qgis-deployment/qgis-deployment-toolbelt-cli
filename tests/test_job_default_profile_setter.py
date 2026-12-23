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
import os
import tempfile
import unittest
from pathlib import Path
from sys import platform as opersys
from unittest.mock import patch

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
from tests.helpers import (
    TEST_CLASSES_ROOT,
    TEST_REGISTRY_ROOT,
    delete_hkcu_key_tree,
    hkcu_key_exists,
    read_hkcu_default_value,
)


# module where the job looks for the operating system and the registry helpers
JOB_MODULE: str = "qgis_deployment_toolbelt.jobs.job_default_profile_setter"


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
        if opersys == "win32":
            delete_hkcu_key_tree()

    # -- Helpers ------------------------------------------------------------------
    def _get_job_with_file_associations(
        self, set_file_associations: bool = True
    ) -> JobDefaultProfileSetter:
        """Job writing file associations in a disposable registry key.

        Args:
            set_file_associations (bool, optional): option value. Defaults to True.

        Returns:
            JobDefaultProfileSetter: job ready to run on the test profiles folder
        """
        job = JobDefaultProfileSetter(
            options={
                "profile": "qdt_test_profile_minimal",
                "set_file_associations": set_file_associations,
            }
        )
        job.qgis_profiles_path = self.default_profile_setter_job.qgis_profiles_path
        job.REGISTRY_CLASSES_ROOT = TEST_CLASSES_ROOT
        return job

    @staticmethod
    def _fake_qgis_exe(parent: Path, relative_path: str) -> Path:
        """Create an empty fake QGIS executable.

        Args:
            parent (Path): folder where to create it
            relative_path (str): exe path relative to parent

        Returns:
            Path: path to the fake executable
        """
        qgis_exe = parent / relative_path
        qgis_exe.parent.mkdir(parents=True, exist_ok=True)
        qgis_exe.touch()
        return qgis_exe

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
        self.assertFalse(job.options.set_file_associations)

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

    # -- File associations ----------------------------------------------------------
    def test_get_qgis_icon_osgeo4w_layout(self):
        """Icon is picked from the OSGeo4W apps folder next to the exe."""
        tmp_dir = Path(tempfile.mkdtemp())
        qgis_exe = self._fake_qgis_exe(tmp_dir, "bin/qgis-ltr-bin.exe")
        icon = tmp_dir / "apps/qgis-ltr/icons/qgis-qgs.ico"
        icon.parent.mkdir(parents=True)
        icon.touch()

        self.assertEqual(
            self.default_profile_setter_job._get_qgis_icon(
                qgis_exe=qgis_exe, icon_name="qgis-qgs.ico"
            ),
            str(icon),
        )

    def test_get_qgis_icon_fallback(self):
        """Without OSGeo4W icons, the exe itself is used as icon."""
        qgis_exe = self._fake_qgis_exe(Path(tempfile.mkdtemp()), "Mon QGIS/qgis.exe")

        self.assertEqual(
            self.default_profile_setter_job._get_qgis_icon(
                qgis_exe=qgis_exe, icon_name="qgis-qgs.ico"
            ),
            f'"{qgis_exe}",0',
        )

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_writes_registry(self):
        """Project files open with QDT's QGIS in the deployed profile."""
        qgis_exe = self._fake_qgis_exe(
            Path(tempfile.mkdtemp()), "QGIS 3.40/bin/qgis-ltr-bin.exe"
        )
        job = self._get_job_with_file_associations()

        with (
            patch.dict(os.environ, {"QDT_QGIS_EXE_PATH": str(qgis_exe)}),
            patch(f"{JOB_MODULE}.notify_file_associations_changed") as mock_notify,
        ):
            job.run()

        expected_command = (
            f'"{qgis_exe.resolve()}" --profile "test_good_profile_minimal" "%1"'
        )
        for extension in (".qgs", ".qgz"):
            self.assertEqual(
                read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\{extension}"),
                "QDT.QGIS.Project",
            )
        self.assertEqual(
            read_hkcu_default_value(
                rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\shell\open\command"
            ),
            expected_command,
        )
        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\.qlr"),
            "QDT.QGIS.LayerDefinition",
        )
        self.assertFalse(
            hkcu_key_exists(rf"{TEST_CLASSES_ROOT}\QDT.QGIS.LayerDefinition\shell")
        )
        mock_notify.assert_called_once()
        # profiles.ini is still written
        self.assertTrue(self.profiles_ini.exists())

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_short_exe_path(self):
        """An 8.3 short exe path (e.g. TEMP on CI runners) ends up resolved."""
        import win32api

        qgis_exe = self._fake_qgis_exe(
            Path(tempfile.mkdtemp()), "QGIS long folder name/bin/qgis-ltr-bin.exe"
        )
        short_exe = win32api.GetShortPathName(str(qgis_exe))
        job = self._get_job_with_file_associations()

        with (
            patch.dict(os.environ, {"QDT_QGIS_EXE_PATH": short_exe}),
            patch(f"{JOB_MODULE}.notify_file_associations_changed"),
        ):
            job.run()

        self.assertEqual(
            read_hkcu_default_value(
                rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\shell\open\command"
            ),
            f'"{qgis_exe.resolve()}" --profile "test_good_profile_minimal" "%1"',
        )

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_keeps_junction_in_exe_path(self):
        """A junction in the configured exe path (stable alias to a versioned
        install folder) is not replaced by its target."""
        import _winapi

        tmp_dir = Path(tempfile.mkdtemp()).resolve()
        self._fake_qgis_exe(tmp_dir, "QGIS 3.40.5/bin/qgis-ltr-bin.exe")
        _winapi.CreateJunction(str(tmp_dir / "QGIS 3.40.5"), str(tmp_dir / "current"))
        aliased_exe = tmp_dir / "current/bin/qgis-ltr-bin.exe"
        job = self._get_job_with_file_associations()

        with (
            patch.dict(os.environ, {"QDT_QGIS_EXE_PATH": str(aliased_exe)}),
            patch(f"{JOB_MODULE}.notify_file_associations_changed"),
        ):
            job.run()

        self.assertEqual(
            read_hkcu_default_value(
                rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\shell\open\command"
            ),
            f'"{aliased_exe}" --profile "test_good_profile_minimal" "%1"',
        )

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_custom_profiles_path(self):
        """With QGIS_CUSTOM_CONFIG_PATH, the open command tells QGIS where the
        profiles are, since Explorer may not have this variable."""
        qgis_exe = self._fake_qgis_exe(
            Path(tempfile.mkdtemp()), "QGIS 3.40/bin/qgis-ltr-bin.exe"
        )
        custom_config_path = Path(tempfile.mkdtemp()).resolve()
        job = self._get_job_with_file_associations()

        with (
            patch.dict(
                os.environ,
                {
                    "QDT_QGIS_EXE_PATH": str(qgis_exe),
                    # trailing separator must not end up escaping the closing quote
                    "QGIS_CUSTOM_CONFIG_PATH": f"{custom_config_path}\\",
                },
            ),
            patch(f"{JOB_MODULE}.notify_file_associations_changed"),
        ):
            job.run()

        self.assertEqual(
            read_hkcu_default_value(
                rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\shell\open\command"
            ),
            f'"{qgis_exe.resolve()}" --profiles-path "{custom_config_path}" '
            '--profile "test_good_profile_minimal" "%1"',
        )

    def _run_then_run_with_missing_exe(self, remove_first_exe: bool) -> None:
        """Associate files to a QGIS, then run again with a QGIS exe path which
        does not exist.

        Args:
            remove_first_exe (bool): delete the first QGIS before the second run
        """
        tmp_dir = Path(tempfile.mkdtemp())
        qgis_exe = self._fake_qgis_exe(tmp_dir, "QGIS 3.40/bin/qgis-ltr-bin.exe")
        job = self._get_job_with_file_associations()

        with patch(f"{JOB_MODULE}.notify_file_associations_changed"):
            with patch.dict(os.environ, {"QDT_QGIS_EXE_PATH": str(qgis_exe)}):
                job.run()
            if remove_first_exe:
                qgis_exe.unlink()
            with (
                patch.dict(
                    os.environ, {"QDT_QGIS_EXE_PATH": str(tmp_dir / "nope/qgis.exe")}
                ),
                self.assertLogs(JOB_MODULE, level="ERROR"),
            ):
                job.run()

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_missing_exe_removes_stale_ones(self):
        """Associations to a QGIS which does not exist anymore are removed, so
        that Windows falls back to the machine-wide ones."""
        self._run_then_run_with_missing_exe(remove_first_exe=True)

        for key in (".qgs", ".qgz", ".qlr", "QDT.QGIS.Project", "QDT.QGIS.LayerStyle"):
            self.assertFalse(hkcu_key_exists(rf"{TEST_CLASSES_ROOT}\{key}"), key)

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_missing_exe_keeps_working_ones(self):
        """Associations to a QGIS which still exists are kept."""
        self._run_then_run_with_missing_exe(remove_first_exe=False)

        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\.qgz"), "QDT.QGIS.Project"
        )
        self.assertTrue(
            hkcu_key_exists(rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\shell\open\command")
        )

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_missing_exe(self):
        """A missing QGIS executable is logged and nothing is written."""
        missing_exe = Path(tempfile.mkdtemp()) / "nope/qgis-bin.exe"
        job = self._get_job_with_file_associations()

        with (
            patch.dict(os.environ, {"QDT_QGIS_EXE_PATH": str(missing_exe)}),
            self.assertLogs(JOB_MODULE, level="ERROR"),
        ):
            job.run()

        self.assertFalse(hkcu_key_exists(TEST_REGISTRY_ROOT))

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_set_file_associations_disabled_by_default(self):
        """Without the option, the registry is not touched."""
        job = JobDefaultProfileSetter(options={"profile": "qdt_test_profile_minimal"})
        job.qgis_profiles_path = self.default_profile_setter_job.qgis_profiles_path
        job.REGISTRY_CLASSES_ROOT = TEST_CLASSES_ROOT

        job.run()

        self.assertTrue(self.profiles_ini.exists())
        self.assertFalse(hkcu_key_exists(TEST_REGISTRY_ROOT))

    def test_set_file_associations_not_windows(self):
        """On other operating systems, the option only logs a warning."""
        job = self._get_job_with_file_associations()

        with (
            patch(f"{JOB_MODULE}.opersys", "linux"),
            self.assertLogs(JOB_MODULE, level="WARNING"),
        ):
            job.run()

        self.assertTrue(self.profiles_ini.exists())
