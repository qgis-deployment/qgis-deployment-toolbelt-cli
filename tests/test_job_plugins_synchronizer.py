#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_plugins_synchronizer
    # for specific
    python -m unittest tests.test_job_plugins_synchronizer.TestJobPluginsSynchronizer.test_install_plugin_upgrade_mode_delete
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

# package
from qgis_deployment_toolbelt.constants import MANAGED_PLUGINS_MANIFEST_FILENAME
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
    JobOptionMissingError,
)
from qgis_deployment_toolbelt.jobs import job_plugins_synchronizer
from qgis_deployment_toolbelt.jobs.job_plugins_synchronizer import (
    JobPluginsSynchronizer,
)
from qgis_deployment_toolbelt.plugins.manifest import (
    _add_plugin_to_manifest,
    _read_qdt_managed_plugins_manifest,
    _write_qdt_managed_plugins_manifest,
)
from qgis_deployment_toolbelt.plugins.plugin import QgisPlugin
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile


# #############################################################################
# ########## Classes ###############
# ##################################


class TestJobPluginsSynchronizer(unittest.TestCase):
    """Test plugins synchronizer job."""

    # -- Standard methods --------------------------------------------------------
    @classmethod
    def setUpClass(cls):
        """Executed when module is loaded before any test."""
        pass

    @classmethod
    def tearDownClass(cls):
        """Executed when module is unloaded after all tests."""
        pass

    # -- Helpers -----------------------------------------------------------------
    @staticmethod
    def _create_fake_plugin_zip(zip_path: Path, folder_name: str) -> None:
        """Create a minimal plugin zip archive with a metadata.txt."""
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr(
                f"{folder_name}/metadata.txt",
                "[general]\nname=Test Plugin\nversion=2.0.0\n",
            )
            zf.writestr(f"{folder_name}/__init__.py", "")

    @staticmethod
    def _make_profile_in_tmpdir(tmp_dir: Path, name: str) -> QdtProfile:
        """Create a QdtProfile whose path_in_qgis points into the temp dir."""
        profile = QdtProfile(name=name)
        profile.os_config.qgis_profiles_path = tmp_dir / "qgis_profiles"
        return profile

    # -- Tests -------------------------------------------------------------------
    def test_install_plugin_upgrade_mode_delete(self):
        """Test that upgrade_mode=delete removes the plugin folder before unzip."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_upgrade_delete_"
        ) as tmp_dir:
            options = {"profile_ref": "downloaded"}
            job = JobPluginsSynchronizer(options=options)

            profile = self._make_profile_in_tmpdir(Path(tmp_dir), "test_delete")
            plugins_folder = profile.path_in_qgis / "python/plugins"
            plugin_folder = plugins_folder / "test_plugin"
            plugin_folder.mkdir(parents=True, exist_ok=True)

            # simulate an old installed plugin with a leftover file
            leftover_file = plugin_folder / "old_leftover.py"
            leftover_file.write_text("# this file should be removed")

            # create a fake plugin zip
            zip_path = Path(tmp_dir) / "test_plugin_delete.zip"
            self._create_fake_plugin_zip(zip_path, "test_plugin")

            # plugin object with upgrade_mode=delete
            plugin = QgisPlugin.from_dict(
                {
                    "name": "Test Plugin",
                    "folder_name": "test_plugin",
                    "version": "2.0.0",
                    "upgrade_mode": "delete",
                }
            )

            # run install
            job.install_plugin_into_profile([(profile, plugin, zip_path)])

            # the leftover file should be gone
            self.assertFalse(leftover_file.exists())
            # the plugin folder should exist with new files
            self.assertTrue(plugin_folder.is_dir())
            self.assertTrue((plugin_folder / "metadata.txt").exists())
            self.assertTrue((plugin_folder / "__init__.py").exists())

    def test_action_option_removed(self):
        """The 'action' option was removed in QDT 0.50: using it must fail."""
        with self.assertRaises(JobOptionBadNameError):
            JobPluginsSynchronizer(
                options={"action": "create_or_restore", "profile_ref": "installed"}
            )

    def test_options_defaults(self):
        """Only the required profile_ref is set: the defaults apply."""
        job = JobPluginsSynchronizer(options={"profile_ref": "installed"})
        # None: resolved from QDT_DELETION_POLICY when removing
        self.assertIsNone(job.options.deletion_policy)
        self.assertIsNone(job.options.source)

    def test_options_set(self):
        """Valid options are kept as set and profile_ref selects the profiles."""
        for profile_ref in ("downloaded", "installed"):
            with self.subTest(profile_ref=profile_ref):
                job = JobPluginsSynchronizer(
                    options={
                        "deletion_policy": "trash_only",
                        "profile_ref": profile_ref,
                        "source": "~/.cache/qgis-deployment-toolbelt/plugins",
                    }
                )
                self.assertEqual(job.options.deletion_policy, "trash_only")
                self.assertEqual(job.options.profile_ref, profile_ref)
                self.assertEqual(
                    job.profiles_path,
                    job.qgis_profiles_path
                    if profile_ref == "installed"
                    else job.qdt_downloaded_repositories,
                )

    def test_options_invalid(self):
        """Invalid options raise the matching QDT errors."""
        cases = (
            ([], TypeError),
            # profile_ref is required
            (None, JobOptionMissingError),
            ({}, JobOptionMissingError),
            ({"deletion_policy": "trash_only"}, JobOptionMissingError),
            ({"profile_ref": "typo"}, JobOptionBadValueError),
            ({"profile_ref": ""}, JobOptionBadValueError),
            (
                {"profile_ref": "installed", "deletion_policy": "bad"},
                JobOptionBadValueError,
            ),
            ({"profile_ref": "installed", "source": 1}, JobOptionBadValueTypeError),
            ({"profile_ref": "installed", "unknown": 1}, JobOptionBadNameError),
        )
        for raw_options, expected_error in cases:
            with self.subTest(options=raw_options), self.assertRaises(expected_error):
                JobPluginsSynchronizer(options=raw_options)

    def test_install_plugin_upgrade_mode_keep(self):
        """Test that upgrade_mode=keep preserves existing files in the plugin folder."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_upgrade_keep_"
        ) as tmp_dir:
            options = {"profile_ref": "downloaded"}
            job = JobPluginsSynchronizer(options=options)

            profile = self._make_profile_in_tmpdir(Path(tmp_dir), "test_keep")
            plugins_folder = profile.path_in_qgis / "python/plugins"
            plugin_folder = plugins_folder / "test_plugin"
            plugin_folder.mkdir(parents=True, exist_ok=True)

            # simulate an old installed plugin with a leftover file
            leftover_file = plugin_folder / "old_leftover.py"
            leftover_file.write_text("# this file should remain")

            # create a fake plugin zip
            zip_path = Path(tmp_dir) / "test_plugin_keep.zip"
            self._create_fake_plugin_zip(zip_path, "test_plugin")

            # plugin object with upgrade_mode=keep (default)
            plugin = QgisPlugin.from_dict(
                {
                    "name": "Test Plugin",
                    "folder_name": "test_plugin",
                    "version": "2.0.0",
                    "upgrade_mode": "keep",
                }
            )

            # run install
            job.install_plugin_into_profile([(profile, plugin, zip_path)])

            # the leftover file should still be there
            self.assertTrue(leftover_file.exists())
            # and the new files should also be present
            self.assertTrue((plugin_folder / "metadata.txt").exists())
            self.assertTrue((plugin_folder / "__init__.py").exists())

    # -- QDT-managed plugins manifest --------------------------------------------
    def test_read_qdt_managed_plugins_manifest_missing_file_returns_empty(self):
        """Test that reading a non-existing manifest returns an empty dict."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_manifest_read_missing_"
        ) as tmp_dir:
            manifest_path = Path(tmp_dir) / MANAGED_PLUGINS_MANIFEST_FILENAME
            self.assertFalse(manifest_path.exists())

            manifest = _read_qdt_managed_plugins_manifest(manifest_path=manifest_path)
            self.assertEqual(manifest, {})

    def test_read_qdt_managed_plugins_manifest_corrupted_file_returns_empty(self):
        """Test that reading a corrupted manifest logs a warning and returns an
        empty dict instead of raising."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_manifest_read_corrupted_"
        ) as tmp_dir:
            manifest_path = Path(tmp_dir) / MANAGED_PLUGINS_MANIFEST_FILENAME
            manifest_path.write_text("this is not valid json", encoding="UTF-8")

            manifest = _read_qdt_managed_plugins_manifest(manifest_path=manifest_path)
            self.assertEqual(manifest, {})

    def test_read_qdt_managed_plugins_manifest_existing_file(self):
        """Test that reading an existing valid manifest returns its content."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_manifest_read_existing_"
        ) as tmp_dir:
            manifest_path = Path(tmp_dir) / MANAGED_PLUGINS_MANIFEST_FILENAME
            manifest_path.write_text(
                json.dumps({"test_plugin": {"plg_version": "1.0.0"}}),
                encoding="UTF-8",
            )

            manifest = _read_qdt_managed_plugins_manifest(manifest_path=manifest_path)
            self.assertEqual(manifest["test_plugin"]["plg_version"], "1.0.0")

    def test_add_plugin_to_manifest_creates_entry(self):
        """Test that a plugin entry is added to an empty manifest dict, in memory."""

        plugin = QgisPlugin.from_dict(
            {
                "name": "Test Plugin",
                "folder_name": "test_plugin",
                "version": "2.0.0",
                "plugin_id": 42,
            }
        )

        manifest: dict = {}
        _add_plugin_to_manifest(manifest=manifest, plugin=plugin)

        self.assertIn("test_plugin", manifest)
        self.assertEqual(manifest["test_plugin"]["plg_version"], "2.0.0")
        self.assertEqual(manifest["test_plugin"]["plg_id"], "42")
        self.assertIn("installed_at", manifest["test_plugin"])
        self.assertIn("qdt_version", manifest["test_plugin"])

    def test_add_plugin_to_manifest_updates_existing_entry_preserving_others(self):
        """Test that adding a plugin updates its own entry in place while
        preserving other existing entries in the same manifest dict."""

        other_plugin = QgisPlugin.from_dict(
            {"name": "Other Plugin", "folder_name": "other_plugin", "version": "1.0.0"}
        )
        plugin_v1 = QgisPlugin.from_dict(
            {"name": "Test Plugin", "folder_name": "test_plugin", "version": "1.0.0"}
        )
        plugin_v2 = QgisPlugin.from_dict(
            {"name": "Test Plugin", "folder_name": "test_plugin", "version": "2.0.0"}
        )

        manifest: dict = {}
        _add_plugin_to_manifest(manifest=manifest, plugin=other_plugin)
        _add_plugin_to_manifest(manifest=manifest, plugin=plugin_v1)
        _add_plugin_to_manifest(manifest=manifest, plugin=plugin_v2)

        self.assertEqual(len(manifest), 2)
        self.assertEqual(manifest["other_plugin"]["plg_version"], "1.0.0")
        self.assertEqual(manifest["test_plugin"]["plg_version"], "2.0.0")

    def test_write_qdt_managed_plugins_manifest(self):
        """Test that the manifest dict is correctly serialized to disk as JSON."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_manifest_write_"
        ) as tmp_dir:
            manifest_path = Path(tmp_dir) / MANAGED_PLUGINS_MANIFEST_FILENAME
            _write_qdt_managed_plugins_manifest(
                manifest_path=manifest_path,
                manifest={"test_plugin": {"plg_version": "2.0.0"}},
            )

            self.assertTrue(manifest_path.is_file())
            written = json.loads(manifest_path.read_text(encoding="UTF-8"))
            self.assertEqual(written["test_plugin"]["plg_version"], "2.0.0")

    def test_install_plugin_into_profile_writes_manifest(self):
        """Test that installing a plugin also records it into the QDT managed
        plugins manifest, with the expected fields."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_install_manifest_"
        ) as tmp_dir:
            options = {"profile_ref": "downloaded"}
            job = JobPluginsSynchronizer(options=options)

            profile = self._make_profile_in_tmpdir(Path(tmp_dir), "test_manifest")
            plugins_folder = profile.path_in_qgis / "python/plugins"

            zip_path = Path(tmp_dir) / "test_plugin_manifest.zip"
            self._create_fake_plugin_zip(zip_path, "test_plugin")

            plugin = QgisPlugin.from_dict(
                {
                    "name": "Test Plugin",
                    "folder_name": "test_plugin",
                    "version": "2.0.0",
                    "plugin_id": 42,
                }
            )

            job.install_plugin_into_profile([(profile, plugin, zip_path)])

            manifest_path = plugins_folder / MANAGED_PLUGINS_MANIFEST_FILENAME
            self.assertTrue(manifest_path.is_file())

            manifest = json.loads(manifest_path.read_text(encoding="UTF-8"))
            self.assertIn("test_plugin", manifest)
            self.assertEqual(manifest["test_plugin"]["plg_version"], "2.0.0")
            self.assertEqual(manifest["test_plugin"]["plg_id"], "42")

    def test_install_plugin_into_profile_writes_manifest_once_for_several_plugins(
        self,
    ):
        """Test that the manifest is read and written only once per profile, no
        matter how many plugins are installed into it in a single call."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_install_manifest_batch_"
        ) as tmp_dir:
            options = {"profile_ref": "downloaded"}
            job = JobPluginsSynchronizer(options=options)

            profile = self._make_profile_in_tmpdir(Path(tmp_dir), "test_batch")
            plugins_folder = profile.path_in_qgis / "python/plugins"

            zip_path_one = Path(tmp_dir) / "plugin_one.zip"
            self._create_fake_plugin_zip(zip_path_one, "plugin_one")
            zip_path_two = Path(tmp_dir) / "plugin_two.zip"
            self._create_fake_plugin_zip(zip_path_two, "plugin_two")

            plugin_one = QgisPlugin.from_dict(
                {"name": "Plugin One", "folder_name": "plugin_one", "version": "1.0.0"}
            )
            plugin_two = QgisPlugin.from_dict(
                {"name": "Plugin Two", "folder_name": "plugin_two", "version": "1.0.0"}
            )

            with patch.object(
                job_plugins_synchronizer,
                "_write_qdt_managed_plugins_manifest",
                wraps=_write_qdt_managed_plugins_manifest,
            ) as mock_write:
                job.install_plugin_into_profile(
                    [
                        (profile, plugin_one, zip_path_one),
                        (profile, plugin_two, zip_path_two),
                    ]
                )
                # a single write for the two plugins installed into the same profile
                self.assertEqual(mock_write.call_count, 1)

            # both plugins must still be present in the resulting manifest
            manifest_path = plugins_folder / MANAGED_PLUGINS_MANIFEST_FILENAME
            manifest = json.loads(manifest_path.read_text(encoding="UTF-8"))
            self.assertIn("plugin_one", manifest)
            self.assertIn("plugin_two", manifest)

    def test_downloaded_profiles_scoped_to_running_scenario(self):
        """Profiles downloaded by another scenario must be ignored, otherwise their
        plugins are installed (and their folder created) in the QGIS profiles folder."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_scenario_scope_"
        ) as tmp_dir:
            tmp_path = Path(tmp_dir)
            qdt_working_folder = tmp_path / "qdt"
            qgis_profiles_folder = tmp_path / "qgis_profiles"

            # profile downloaded by a previous run of another scenario
            other_profile_folder = qdt_working_folder / "repositories/other/profile_a"
            other_profile_folder.mkdir(parents=True)
            (other_profile_folder / "profile.json").write_text(
                json.dumps(
                    {
                        "name": "profile_a",
                        "folder_name": "profile_a",
                        "version": "1.0.0",
                        "plugins": [
                            {
                                "name": "Test Plugin",
                                "folder_name": "test_plugin",
                                "version": "2.0.0",
                            }
                        ],
                    }
                ),
                encoding="UTF-8",
            )
            # its plugin archive is still in the shared plugins cache
            (qdt_working_folder / "plugins").mkdir(parents=True)
            self._create_fake_plugin_zip(
                qdt_working_folder / "plugins/test-plugin_2-0-0.zip", "test_plugin"
            )

            with patch.dict(
                "os.environ",
                {
                    "QDT_LOCAL_WORK_DIR": str(qdt_working_folder),
                    "QDT_TMP_RUNNING_SCENARIO_ID": "running",
                    "QGIS_CUSTOM_CONFIG_PATH": str(qgis_profiles_folder),
                },
            ):
                job = JobPluginsSynchronizer(options={"profile_ref": "downloaded"})
                self.addCleanup(job.clear_profiles_cache)

                self.assertEqual(job.profiles_path, job.qdt_downloaded_repositories)
                job.run()

            self.assertFalse((qgis_profiles_folder / "profile_a").exists())

    def test_downloaded_profile_not_installed_is_skipped(self):
        """With profile_ref: downloaded, plugins must not be installed into a profile
        not installed in QGIS, otherwise a partial profile (plugins only) is created."""
        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_sync_not_installed_"
        ) as tmp_dir:
            tmp_path = Path(tmp_dir)
            qdt_working_folder = tmp_path / "qdt"
            qgis_profiles_folder = tmp_path / "qgis_profiles"
            profile_json = json.dumps(
                {
                    "name": "profile_a",
                    "folder_name": "profile_a",
                    "version": "1.0.0",
                    "plugins": [
                        {
                            "name": "Test Plugin",
                            "folder_name": "test_plugin",
                            "version": "2.0.0",
                        }
                    ],
                }
            )

            # profile downloaded by the running scenario, with its plugin archive
            downloaded_folder = qdt_working_folder / "repositories/running/profile_a"
            downloaded_folder.mkdir(parents=True)
            (downloaded_folder / "profile.json").write_text(
                profile_json, encoding="UTF-8"
            )
            (qdt_working_folder / "plugins").mkdir(parents=True)
            self._create_fake_plugin_zip(
                qdt_working_folder / "plugins/test-plugin_2-0-0.zip", "test_plugin"
            )

            installed_folder = qgis_profiles_folder / "profile_a"
            for installed in (False, True):
                if installed:
                    installed_folder.mkdir(parents=True, exist_ok=True)
                    (installed_folder / "profile.json").write_text(
                        profile_json, encoding="UTF-8"
                    )

                with (
                    self.subTest(installed=installed),
                    patch.dict(
                        "os.environ",
                        {
                            "QDT_LOCAL_WORK_DIR": str(qdt_working_folder),
                            "QDT_TMP_RUNNING_SCENARIO_ID": "running",
                            "QGIS_CUSTOM_CONFIG_PATH": str(qgis_profiles_folder),
                        },
                    ),
                ):
                    job = JobPluginsSynchronizer(options={"profile_ref": "downloaded"})
                    self.addCleanup(job.clear_profiles_cache)
                    job.run()
                    job.clear_profiles_cache()

                    self.assertEqual(installed_folder.exists(), installed)
                    self.assertEqual(
                        (installed_folder / "python/plugins/test_plugin").is_dir(),
                        installed,
                    )

    def test_source_folder_resolved(self):
        """source sets the plugins archives folder, with '~' and environment
        variables expanded; without it, the QDT plugins folder is used."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_plugins_source_") as tmp_dir:
            with patch.dict("os.environ", {"QDT_TEST_PLUGINS_SOURCE": tmp_dir}):
                cases = (
                    (None, None),
                    ("$QDT_TEST_PLUGINS_SOURCE/archives", Path(tmp_dir, "archives")),
                    ("~/qdt_archives", Path.home() / "qdt_archives"),
                )
                for source, expected in cases:
                    with self.subTest(source=source):
                        job = JobPluginsSynchronizer(
                            options={"profile_ref": "installed", "source": source}
                        )
                        self.assertEqual(
                            job.plugins_archives_folder,
                            expected or job.qdt_plugins_folder,
                        )

            # a missing folder is reported
            with self.assertLogs(job_plugins_synchronizer.logger, "WARNING"):
                JobPluginsSynchronizer(
                    options={
                        "profile_ref": "installed",
                        "source": str(Path(tmp_dir, "missing")),
                    }
                )

    def test_run_reads_archives_from_source(self):
        """Plugins archives are read from the source folder when set, from the QDT
        plugins folder by default."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_plugins_source_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            qdt_working_folder = tmp_path / "qdt"
            qgis_profiles_folder = tmp_path / "qgis_profiles"
            source_folder = tmp_path / "shared_plugins"

            installed_folder = qgis_profiles_folder / "profile_a"
            installed_folder.mkdir(parents=True)
            (installed_folder / "profile.json").write_text(
                json.dumps(
                    {
                        "name": "profile_a",
                        "folder_name": "profile_a",
                        "version": "1.0.0",
                        "plugins": [
                            {
                                "name": "Test Plugin",
                                "folder_name": "test_plugin",
                                "version": "2.0.0",
                            }
                        ],
                    }
                ),
                encoding="UTF-8",
            )
            # the archive is only in the source folder
            source_folder.mkdir()
            self._create_fake_plugin_zip(
                source_folder / "test-plugin_2-0-0.zip", "test_plugin"
            )

            for source in (None, str(source_folder)):
                with (
                    self.subTest(source=source),
                    patch.dict(
                        "os.environ",
                        {
                            "QDT_LOCAL_WORK_DIR": str(qdt_working_folder),
                            "QGIS_CUSTOM_CONFIG_PATH": str(qgis_profiles_folder),
                        },
                    ),
                ):
                    job = JobPluginsSynchronizer(
                        options={"profile_ref": "installed", "source": source}
                    )
                    self.addCleanup(job.clear_profiles_cache)
                    job.run()
                    job.clear_profiles_cache()

                    self.assertEqual(
                        (installed_folder / "python/plugins/test_plugin").is_dir(),
                        source is not None,
                    )


# #############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
