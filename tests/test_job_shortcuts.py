#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_shortcuts
    # for specific
    python -m unittest tests.test_job_shortcuts.TestJobShortcuts.test_shortcut_not_created_for_not_installed_profile
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import tempfile
import unittest
from os import environ
from pathlib import Path
from unittest.mock import patch

# package
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
    JobOptionMissingError,
)
from qgis_deployment_toolbelt.jobs.job_shortcuts import JobShortcutsManager
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile
from qgis_deployment_toolbelt.shortcuts.manifest import (
    _read_qdt_managed_shortcuts_manifest,
)


# #############################################################################
# ########## Classes ###############
# ##################################


class TestJobShortcuts(unittest.TestCase):
    """Test shortcuts manager job."""

    # -- Options -----------------------------------------------------------------
    SHORTCUT = {"label": "QGIS - Unit test", "profile": "unit_test"}

    def test_options_defaults(self):
        """Without options (empty or no 'with' key), the defaults apply."""
        for raw_options in ({}, None):
            with self.subTest(options=raw_options):
                job = JobShortcutsManager(options=raw_options)
                self.assertEqual(job.options.include, [])

        shortcut = JobShortcutsManager(options={"include": [self.SHORTCUT]}).options
        shortcut = shortcut.include[0]
        self.assertIsNone(shortcut.additional_arguments)
        self.assertFalse(shortcut.desktop)
        self.assertIsNone(shortcut.icon)
        self.assertTrue(shortcut.start_menu)

    def test_options_set(self):
        """Valid options are kept as set, one item per shortcut."""
        job = JobShortcutsManager(
            options={
                "include": [
                    {
                        **self.SHORTCUT,
                        "additional_arguments": ["--noversioncheck"],
                        "desktop": True,
                        "icon": "qgis.ico",
                        "start_menu": False,
                    },
                    # a str is accepted, split on spaces when the shortcut is made
                    {**self.SHORTCUT, "additional_arguments": "--nologo --noplugins"},
                    # deprecated, accepted to keep existing scenarios valid
                    {**self.SHORTCUT, "qgis_path": "/usr/bin/qgis"},
                ],
            }
        )
        self.assertEqual(len(job.options.include), 3)
        first = job.options.include[0]
        self.assertEqual(first.additional_arguments, ["--noversioncheck"])
        self.assertTrue(first.desktop)
        self.assertEqual(first.icon, "qgis.ico")
        self.assertFalse(first.start_menu)
        self.assertEqual(
            job.options.include[1].additional_arguments, "--nologo --noplugins"
        )

    def test_options_deprecated_action(self):
        """The deprecated action option is accepted with a warning; 'remove' still
        does nothing, the other values create the shortcuts."""
        for action in ("create", "create_or_restore", "remove"):
            with (
                self.subTest(action=action),
                self.assertLogs("qgis_deployment_toolbelt.jobs.options", "WARNING"),
            ):
                job = JobShortcutsManager(
                    options={"action": action, "include": [self.SHORTCUT]}
                )
            with patch.object(
                job, "list_downloaded_profiles", return_value=None
            ) as mock_list:
                job.run()
            self.assertEqual(mock_list.called, action != "remove")

    def test_options_deprecated_qgis_path(self):
        """The deprecated qgis_path option of a shortcut is accepted with a warning
        naming the shortcut item."""
        with self.assertLogs(
            "qgis_deployment_toolbelt.jobs.options", "WARNING"
        ) as logs:
            JobShortcutsManager(
                options={"include": [{**self.SHORTCUT, "qgis_path": "/usr/bin/qgis"}]}
            )

        self.assertIn("'include.0.qgis_path'", logs.output[0])

    def test_options_invalid(self):
        """Invalid options, of the job or of a shortcut, raise the QDT errors."""
        cases = (
            ([], TypeError),
            ({"unknown": 1}, JobOptionBadNameError),
            ({"action": "bad"}, JobOptionBadValueError),
            ({"include": self.SHORTCUT}, JobOptionBadValueTypeError),
            ({"include": "unit_test"}, JobOptionBadValueTypeError),
            ({"include": [1]}, JobOptionBadValueTypeError),
            # label and profile are required in each shortcut
            ({"include": [{"profile": "unit_test"}]}, JobOptionMissingError),
            ({"include": [{"label": "QGIS"}]}, JobOptionMissingError),
            ({"include": [{**self.SHORTCUT, "unknown": 1}]}, JobOptionBadNameError),
            (
                {"include": [{**self.SHORTCUT, "desktop": "yes"}]},
                JobOptionBadValueTypeError,
            ),
            (
                {"include": [{**self.SHORTCUT, "additional_arguments": ["--x", 1]}]},
                JobOptionBadValueTypeError,
            ),
            # one invalid shortcut invalidates the whole job
            ({"include": [self.SHORTCUT, {"label": "QGIS"}]}, JobOptionMissingError),
        )
        for raw_options, expected_error in cases:
            with self.subTest(options=raw_options), self.assertRaises(expected_error):
                JobShortcutsManager(options=raw_options)

    def test_run_uses_shortcut_options(self):
        """The options of each shortcut are passed to the shortcut handler."""
        job = JobShortcutsManager(
            options={
                "include": [
                    {
                        **self.SHORTCUT,
                        "additional_arguments": ["--noversioncheck"],
                        "desktop": True,
                        "start_menu": False,
                    }
                ]
            }
        )
        with tempfile.TemporaryDirectory(prefix="QDT_test_shortcuts_") as tmp_dir:
            Path(tmp_dir, "unit_test").mkdir()
            Path(tmp_dir, "unit_test", "profile.json").write_text(
                '{"name": "unit_test"}', encoding="UTF-8"
            )
            with (
                patch.dict(
                    environ,
                    {
                        "QGIS_CUSTOM_CONFIG_PATH": tmp_dir,
                        "QDT_SHORTCUTS_MANIFEST_PATH": str(
                            Path(tmp_dir, "manifest.json")
                        ),
                    },
                ),
                patch(
                    "qgis_deployment_toolbelt.jobs.job_shortcuts.ApplicationShortcut"
                ) as mock_shortcut,
            ):
                qdt_profile = QdtProfile(
                    name="unit_test", folder=Path(tmp_dir, "downloaded", "unit_test")
                )
                mock_shortcut.return_value.create.return_value = (None, None)
                with patch.object(
                    job, "list_downloaded_profiles", return_value=(qdt_profile,)
                ):
                    job.run()

        mock_shortcut.assert_called_once()
        self.assertEqual(mock_shortcut.call_args.kwargs["name"], "QGIS - Unit test")
        self.assertEqual(
            mock_shortcut.call_args.kwargs["exec_arguments"],
            ["--profile", '"unit_test"', "--noversioncheck"],
        )
        mock_shortcut.return_value.create.assert_called_once_with(
            desktop=True, start_menu=False
        )

    def test_run_uses_shortcut_icon(self):
        """The icon set in the scenario is used, unless profile.json sets one."""
        cases = (
            # (icon in scenario, icon in profile.json, expected icon filename)
            ("images/scenario.png", None, "scenario.png"),
            ("images/scenario.png", "images/profile.png", "profile.png"),
            (None, None, None),
            # icon files which don't exist: default icon
            ("images/unknown.png", "images/missing.png", None),
            ("images/scenario.png", "images/missing.png", "scenario.png"),
        )
        with tempfile.TemporaryDirectory(prefix="QDT_test_shortcuts_") as tmp_dir:
            installed_folder = Path(tmp_dir, "unit_test")
            installed_folder.joinpath("images").mkdir(parents=True)
            installed_folder.joinpath("profile.json").write_text(
                '{"name": "unit_test"}', encoding="UTF-8"
            )
            for filename in ("scenario.png", "profile.png"):
                installed_folder.joinpath("images", filename).touch()

            for scenario_icon, profile_icon, expected in cases:
                job = JobShortcutsManager(
                    options={"include": [{**self.SHORTCUT, "icon": scenario_icon}]}
                )
                with (
                    self.subTest(
                        scenario_icon=scenario_icon, profile_icon=profile_icon
                    ),
                    patch.dict(
                        environ,
                        {
                            "QGIS_CUSTOM_CONFIG_PATH": tmp_dir,
                            "QDT_SHORTCUTS_MANIFEST_PATH": str(
                                Path(tmp_dir, "manifest.json")
                            ),
                        },
                    ),
                    patch(
                        "qgis_deployment_toolbelt.jobs.job_shortcuts.ApplicationShortcut"
                    ) as mock_shortcut,
                ):
                    qdt_profile = QdtProfile(
                        name="unit_test",
                        folder=Path(tmp_dir, "downloaded", "unit_test"),
                        icon=profile_icon,
                    )
                    mock_shortcut.return_value.create.return_value = (None, None)
                    with patch.object(
                        job, "list_downloaded_profiles", return_value=(qdt_profile,)
                    ):
                        job.run()

                    icon_path = mock_shortcut.call_args.kwargs["icon_path"]
                    if expected is None:
                        self.assertIsNone(icon_path)
                    else:
                        self.assertEqual(
                            icon_path,
                            installed_folder.joinpath("images", expected).resolve(),
                        )

    def test_shortcut_not_created_for_not_installed_profile(self):
        """A shortcut must only target a profile installed by QDT (with its
        profile.json), otherwise QGIS launches an empty or partial profile."""
        job = JobShortcutsManager(
            options={
                "include": [{"label": "QGIS - Unit test", "profile": "unit_test"}],
            }
        )

        with tempfile.TemporaryDirectory(prefix="QDT_test_shortcuts_") as tmp_dir:
            installed_folder = Path(tmp_dir, "unit_test")
            cases = (
                # (state of the profile folder in QGIS, expected shortcuts created)
                ("absent", 0),
                # e.g. created by qplugins-synchronizer with profile_ref: downloaded
                ("plugins_only", 0),
                ("installed", 1),
            )
            for state, expected_shortcuts in cases:
                if state == "plugins_only":
                    installed_folder.joinpath("python/plugins").mkdir(parents=True)
                elif state == "installed":
                    installed_folder.joinpath("profile.json").write_text(
                        '{"name": "unit_test"}', encoding="UTF-8"
                    )

                with (
                    self.subTest(state=state),
                    patch.dict(
                        environ,
                        {
                            "QGIS_CUSTOM_CONFIG_PATH": tmp_dir,
                            "QDT_SHORTCUTS_MANIFEST_PATH": str(
                                Path(tmp_dir, "manifest.json")
                            ),
                        },
                    ),
                    patch(
                        "qgis_deployment_toolbelt.jobs.job_shortcuts.ApplicationShortcut"
                    ) as mock_shortcut,
                ):
                    qdt_profile = QdtProfile(
                        name="unit_test",
                        folder=Path(tmp_dir, "downloaded", "unit_test"),
                    )
                    self.assertEqual(qdt_profile.path_in_qgis, installed_folder)

                    with patch.object(
                        job, "list_downloaded_profiles", return_value=(qdt_profile,)
                    ):
                        job.run()

                    self.assertEqual(mock_shortcut.call_count, expected_shortcuts)

    def test_shortcut_not_created_for_profile_name_with_forbidden_chars(self):
        """A profile name with chars breaking the shortcut command line is refused."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_shortcuts_") as tmp_dir:
            for profile_name, expected_shortcuts in (("QDT $HOME", 0), ("QDT Demo", 1)):
                Path(tmp_dir, profile_name, "profile.json").parent.mkdir()
                Path(tmp_dir, profile_name, "profile.json").write_text("{}")
                job = JobShortcutsManager(
                    options={
                        "include": [{"label": "QGIS", "profile": profile_name}],
                    }
                )
                with (
                    self.subTest(profile_name=profile_name),
                    patch.dict(
                        environ,
                        {
                            "QGIS_CUSTOM_CONFIG_PATH": tmp_dir,
                            "QDT_SHORTCUTS_MANIFEST_PATH": str(
                                Path(tmp_dir, "manifest.json")
                            ),
                        },
                    ),
                    patch(
                        "qgis_deployment_toolbelt.jobs.job_shortcuts.ApplicationShortcut"
                    ) as mock_shortcut,
                ):
                    qdt_profile = QdtProfile(
                        name=profile_name,
                        folder=Path(tmp_dir, "downloaded", profile_name),
                    )
                    with patch.object(
                        job, "list_downloaded_profiles", return_value=(qdt_profile,)
                    ):
                        job.run()

                    self.assertEqual(mock_shortcut.call_count, expected_shortcuts)

    def test_created_shortcuts_are_recorded_in_manifest(self):
        """Created shortcuts are recorded in the manifest with their location and
        targeted profile folder."""
        job = JobShortcutsManager(
            options={
                "include": [
                    {
                        "label": "QGIS - Unit test",
                        "profile": "unit_test",
                        "desktop": True,
                    }
                ],
            }
        )

        with tempfile.TemporaryDirectory(prefix="QDT_test_shortcuts_") as tmp_dir:
            # in a folder which doesn't exist yet
            manifest_path = Path(tmp_dir, "qdt", "manifest.json")
            installed_folder = Path(tmp_dir, "unit_test")
            installed_folder.mkdir()
            installed_folder.joinpath("profile.json").write_text(
                '{"name": "unit_test"}', encoding="UTF-8"
            )
            desktop_shortcut = Path(tmp_dir, "Desktop", "QGIS - Unit test.lnk")
            startmenu_shortcut = Path(tmp_dir, "Programs", "QGIS - Unit test.lnk")

            with (
                patch.dict(
                    environ,
                    {
                        "QGIS_CUSTOM_CONFIG_PATH": tmp_dir,
                        "QDT_SHORTCUTS_MANIFEST_PATH": str(manifest_path),
                    },
                ),
                patch(
                    "qgis_deployment_toolbelt.jobs.job_shortcuts.ApplicationShortcut"
                ) as mock_shortcut,
            ):
                mock_shortcut.return_value.create.return_value = (
                    desktop_shortcut,
                    startmenu_shortcut,
                )
                qdt_profile = QdtProfile(
                    name="unit_test", folder=Path(tmp_dir, "downloaded", "unit_test")
                )
                with patch.object(
                    job, "list_downloaded_profiles", return_value=(qdt_profile,)
                ):
                    job.run()

            manifest = _read_qdt_managed_shortcuts_manifest(manifest_path)
            self.assertEqual(
                {
                    path: (entry["location"], entry["profile_folder"])
                    for path, entry in manifest.items()
                },
                {
                    str(desktop_shortcut): ("desktop", str(installed_folder)),
                    str(startmenu_shortcut): ("start_menu", str(installed_folder)),
                },
            )

    def test_read_corrupted_manifest(self):
        """A corrupted manifest is read as empty, with a warning."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_shortcuts_") as tmp_dir:
            manifest_path = Path(tmp_dir, "manifest.json")
            manifest_path.write_text("not a JSON content", encoding="UTF-8")
            with self.assertLogs(
                "qgis_deployment_toolbelt.shortcuts.manifest", level="WARNING"
            ):
                self.assertEqual(
                    _read_qdt_managed_shortcuts_manifest(manifest_path), {}
                )


# ############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
