#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_plugins_downloader
    # for specific
    python -m unittest tests.test_job_plugins_downloader.TestJobPluginsDownloader.test_filter_plugins_location_from_profile_json
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# package
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
)
from qgis_deployment_toolbelt.jobs.job_plugins_downloader import JobPluginsDownloader
from qgis_deployment_toolbelt.plugins.plugin import QgisPlugin
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile


# #############################################################################
# ########## Classes ###############
# ##################################


class TestJobPluginsDownloader(unittest.TestCase):
    """Test plugins downloader job."""

    # -- Options -----------------------------------------------------------------
    def test_options_defaults(self):
        """Without options (empty or no 'with' key), the defaults apply."""
        for raw_options in ({}, None):
            with self.subTest(options=raw_options):
                job = JobPluginsDownloader(options=raw_options)
                self.assertFalse(job.options.force)
                self.assertEqual(job.options.threads, 5)

    def test_options_set(self):
        """Valid options are kept as set."""
        for threads in range(1, 6):
            with self.subTest(threads=threads):
                job = JobPluginsDownloader(options={"force": True, "threads": threads})
                self.assertTrue(job.options.force)
                self.assertEqual(job.options.threads, threads)

    def test_options_invalid(self):
        """Invalid options raise the matching QDT errors."""
        cases = (
            ([], TypeError),
            ({"unknown": 1}, JobOptionBadNameError),
            ({"force": "true"}, JobOptionBadValueTypeError),
            ({"force": 1}, JobOptionBadValueTypeError),
            ({"force": None}, JobOptionBadValueTypeError),
            ({"threads": 0}, JobOptionBadValueError),
            ({"threads": 6}, JobOptionBadValueError),
            ({"threads": True}, JobOptionBadValueTypeError),
            ({"threads": 2.0}, JobOptionBadValueTypeError),
            ({"threads": "3"}, JobOptionBadValueTypeError),
            ({"threads": None}, JobOptionBadValueTypeError),
        )
        for raw_options, expected_error in cases:
            with self.subTest(options=raw_options), self.assertRaises(expected_error):
                JobPluginsDownloader(options=raw_options)

    def test_run_uses_options(self):
        """force skips the filtering step and threads is passed to the download."""
        job_class = (
            "qgis_deployment_toolbelt.jobs.job_plugins_downloader.JobPluginsDownloader"
        )
        plugin = QgisPlugin(name="a_plugin", url="https://example.org/a.zip")
        for force, threads in ((False, 5), (True, 2)):
            job = JobPluginsDownloader(options={"force": force, "threads": threads})
            with (
                self.subTest(force=force, threads=threads),
                patch(f"{job_class}.list_referenced_plugins", return_value=[plugin]),
                patch(
                    f"{job_class}.filter_list_downloadable_plugins",
                    return_value=[plugin],
                ) as mock_filter,
                patch(f"{job_class}.filter_list_copiable_plugins", return_value=[]),
                patch(
                    f"{job_class}.download_remote_plugins", return_value=([plugin], [])
                ) as mock_download,
            ):
                job.run()
                self.assertEqual(mock_filter.called, not force)
                self.assertEqual(mock_download.call_args.kwargs["threads"], threads)

    # -- Tests -------------------------------------------------------------------
    def test_filter_plugins_location_from_profile_json(self):
        """Plugins loaded from a profile.json must be downloaded or copied according
        to their location, whatever the way it's set (or not set) in the file."""
        # label: (plugin as written in profile.json, expected job action)
        cases: dict[str, tuple[dict, str]] = {
            "explicit url, no location": (
                {
                    "name": "Custom repo plugin",
                    "version": "1.1.1",
                    "url": "https://plugins.example.org/download.php?plugin=custom",
                },
                "download",
            ),
            "official, no url, no location": (
                {
                    "name": "Official plugin",
                    "folder_name": "official_plugin",
                    "version": "1.0.0",
                    "official_repository": True,
                },
                "download",
            ),
            "location remote": (
                {
                    "name": "Remote plugin",
                    "version": "1.0.0",
                    "url": "https://plugins.example.org/remote.zip",
                    "location": "remote",
                },
                "download",
            ),
            "location local": (
                {
                    "name": "Local plugin",
                    "version": "1.0.0",
                    "url": "C:/plugins/local.zip",
                    "location": "local",
                },
                "copy",
            ),
            "legacy 'type' key": (
                {
                    "name": "Legacy plugin",
                    "version": "1.0.0",
                    "url": "https://plugins.example.org/legacy.zip",
                    "type": "remote",
                },
                "download",
            ),
            "location with another case": (
                {
                    "name": "Local plugin case",
                    "version": "1.0.0",
                    "url": "C:/plugins/local_case.zip",
                    "location": "Local",
                },
                "copy",
            ),
            "invalid location": (
                {
                    "name": "Invalid location plugin",
                    "version": "1.0.0",
                    "url": "https://plugins.example.org/invalid.zip",
                    "location": "distant",
                },
                "download",
            ),
        }

        with tempfile.TemporaryDirectory(
            prefix="QDT_test_plugins_downloader_location_"
        ) as tmp_dir:
            profile_json = Path(tmp_dir, "profile.json")
            profile_json.write_text(
                json.dumps(
                    {
                        "name": "test_plugins_location",
                        "folder_name": "test_plugins_location",
                        "version": "1.0.0",
                        "plugins": [plugin for plugin, _ in cases.values()],
                    }
                ),
                encoding="UTF-8",
            )
            profile = QdtProfile.from_json(
                profile_json_path=profile_json, profile_folder=Path(tmp_dir)
            )

            job = JobPluginsDownloader(options={})
            job.qdt_plugins_folder = Path(tmp_dir)

            to_download = {
                p.name for p in job.filter_list_downloadable_plugins(profile.plugins)
            }
            to_copy = {
                p.name for p in job.filter_list_copiable_plugins(profile.plugins)
            }

            for label, (plugin, expected_action) in cases.items():
                with self.subTest(label):
                    self.assertEqual(
                        plugin["name"] in to_download, expected_action == "download"
                    )
                    self.assertEqual(
                        plugin["name"] in to_copy, expected_action == "copy"
                    )

    def test_download_remote_plugins_failures_are_counted(self):
        """Test a failed download is reported as failed, whatever the number of
        threads (in multithreaded mode, failures used to be counted as success)."""
        plugins = [
            QgisPlugin(name="good_plugin", url="https://example.org/good.zip"),
            QgisPlugin(name="broken_plugin", url="https://example.org/broken.zip"),
            QgisPlugin(name="other_good", url="https://example.org/other.zip"),
        ]

        def fake_download(
            remote_url_to_download: str, local_file_path: Path, **_: object
        ) -> Path:
            if "broken" in remote_url_to_download:
                raise ConnectionError(f"404 Not Found for {remote_url_to_download}")
            local_file_path.write_bytes(b"fake zip")
            return local_file_path

        job = JobPluginsDownloader(options={})
        for threads in (1, 5):
            with (
                self.subTest(threads=threads),
                tempfile.TemporaryDirectory(
                    prefix="QDT_test_plugins_downloader_failures_"
                ) as tmp_dir,
                patch(
                    "qgis_deployment_toolbelt.jobs.job_plugins_downloader."
                    "download_remote_file_to_local",
                    side_effect=fake_download,
                ),
                self.assertLogs(
                    "qgis_deployment_toolbelt.jobs.job_plugins_downloader",
                    level="ERROR",
                ) as logs,
            ):
                downloaded, failed = job.download_remote_plugins(
                    plugins_to_download=plugins,
                    destination_parent_folder=Path(tmp_dir),
                    threads=threads,
                )

            self.assertEqual(
                [p.name for p in downloaded], ["good_plugin", "other_good"]
            )
            self.assertEqual([p.name for p in failed], ["broken_plugin"])
            self.assertTrue(any("broken_plugin" in line for line in logs.output))


# ############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
