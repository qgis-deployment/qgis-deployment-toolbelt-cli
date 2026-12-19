#! python3  # noqa E265

"""
Usage from the repo root folder:

.. code-block:: bash
    # for whole tests
    python -m unittest tests.test_utils
    # for specific test
    python -m unittest tests.test_utils.TestUtilsWin32.test_win32_getenv
"""

# standard library
import logging
import tempfile
import unittest
from pathlib import Path
from sys import platform as opersys
from unittest.mock import MagicMock, patch

# project
from qgis_deployment_toolbelt.utils import os_windows
from qgis_deployment_toolbelt.utils.os_router import get_environment_variable
from tests.helpers import (
    TEST_CLASSES_ROOT,
    delete_hkcu_key_tree,
    hkcu_key_exists,
    read_hkcu_default_value,
)


if opersys == "win32":
    import winreg

    from qgis_deployment_toolbelt.utils.os_windows import (
        delete_file_association,
        get_file_association_command,
        get_long_path_name,
        has_user_choice,
        notify_file_associations_changed,
        set_file_association,
    )


# ############################################################################
# ########## Classes #############
# ################################


class TestUtilsWin32(unittest.TestCase):
    """Test package utilities."""

    @unittest.skipIf(opersys != "win32", "Test specific to Windows.")
    def test_win32_getenv(self):
        """Test specific Windows environment variable getter."""
        # OK
        self.assertIsInstance(get_environment_variable("TEMP"), str)

        # KO
        self.assertIsNone(get_environment_variable("YOUPI"))


class TestUtilsWin32MissingEnvVar(unittest.TestCase):
    """Test registry helpers with a mocked `winreg` (runs on any OS)."""

    def setUp(self) -> None:
        """Mock the registry module so that every variable is missing."""
        winreg = MagicMock()
        winreg.OpenKey.return_value.__enter__.return_value = "key"
        winreg.QueryValueEx.side_effect = FileNotFoundError
        winreg.DeleteValue.side_effect = FileNotFoundError
        self.winreg = winreg
        for name, value in (
            ("winreg", winreg),
            ("user_hkey", ("HKCU", "Environment")),
            ("system_hkey", ("HKLM", "Environment")),
        ):
            patcher = patch.object(os_windows, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_delete_missing_does_not_log_error(self) -> None:
        """Deleting a missing variable is silent above DEBUG (issue #938)."""
        with self.assertNoLogs(os_windows.logger, level=logging.INFO):
            self.assertFalse(os_windows.delete_environment_variable("MISSING"))
        self.winreg.DeleteValue.assert_not_called()

    def test_access_denied_still_logs_error(self) -> None:
        """Registry errors other than 'missing' are never downgraded."""
        self.winreg.QueryValueEx.side_effect = PermissionError
        with self.assertLogs(os_windows.logger, level=logging.ERROR):
            self.assertFalse(os_windows.delete_environment_variable("DENIED"))


@unittest.skipIf(opersys != "win32", "Test specific to Windows.")
class TestUtilsWin32FileAssociations(unittest.TestCase):
    """Test file associations helpers, in a disposable registry key."""

    def tearDown(self):
        """Executed after each test."""
        delete_hkcu_key_tree()

    def test_set_file_association_with_command(self):
        """Extension, ProgID, icon and open command are written."""
        command = '"C:\\Program Files\\q.exe" "%1"'
        self.assertTrue(
            set_file_association(
                extension=".qgz",
                prog_id="QDT.QGIS.Project",
                description="QGIS Project",
                icon=r"C:\x\qgis-qgs.ico",
                command=command,
                classes_root=TEST_CLASSES_ROOT,
            )
        )
        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\.qgz"), "QDT.QGIS.Project"
        )
        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project"),
            "QGIS Project",
        )
        self.assertEqual(
            read_hkcu_default_value(
                rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\shell\open\command"
            ),
            command,
        )
        self.assertEqual(
            read_hkcu_default_value(
                rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project\DefaultIcon"
            ),
            r"C:\x\qgis-qgs.ico",
        )

    def test_set_file_association_without_command(self):
        """Without command, no shell key is written."""
        self.assertTrue(
            set_file_association(
                extension=".qml",
                prog_id="QDT.QGIS.LayerStyle",
                description="QGIS Layer Settings",
                icon=r"C:\x\qgis-qml.ico",
                classes_root=TEST_CLASSES_ROOT,
            )
        )
        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\.qml"), "QDT.QGIS.LayerStyle"
        )
        self.assertFalse(
            hkcu_key_exists(rf"{TEST_CLASSES_ROOT}\QDT.QGIS.LayerStyle\shell")
        )

    def test_set_file_association_twice(self):
        """Writing the same association twice works and keeps the value."""
        for _ in range(2):
            self.assertTrue(
                set_file_association(
                    extension=".qgs",
                    prog_id="QDT.QGIS.Project",
                    description="QGIS Project",
                    icon=r"C:\x\qgis-qgs.ico",
                    command='"q.exe" "%1"',
                    classes_root=TEST_CLASSES_ROOT,
                )
            )
        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\.qgs"), "QDT.QGIS.Project"
        )

    def test_set_file_association_failed_command_keeps_extension(self):
        """If the open command cannot be written, the extension is not associated
        to a file type that cannot open it."""
        create_key = winreg.CreateKeyEx

        def create_key_failing_on_command(root, key_path, *args: int, **kwargs: int):
            if key_path.endswith(r"\command"):
                raise PermissionError("denied")
            return create_key(root, key_path, *args, **kwargs)

        with patch.object(winreg, "CreateKeyEx", create_key_failing_on_command):
            self.assertFalse(
                set_file_association(
                    extension=".qgz",
                    prog_id="QDT.QGIS.Project",
                    description="QGIS Project",
                    icon=r"C:\x\qgis-qgs.ico",
                    command='"q.exe" "%1"',
                    classes_root=TEST_CLASSES_ROOT,
                )
            )
        self.assertFalse(hkcu_key_exists(rf"{TEST_CLASSES_ROOT}\.qgz"))

    def test_delete_file_association(self):
        """Extension binding and ProgID are removed, other values are kept."""
        set_file_association(
            extension=".qgz",
            prog_id="QDT.QGIS.Project",
            description="QGIS Project",
            icon=r"C:\x\qgis-qgs.ico",
            command='"q.exe" "%1"',
            classes_root=TEST_CLASSES_ROOT,
        )
        self.assertEqual(
            get_file_association_command("QDT.QGIS.Project", TEST_CLASSES_ROOT),
            '"q.exe" "%1"',
        )
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, rf"{TEST_CLASSES_ROOT}\.qgz", 0, winreg.KEY_WRITE
        ) as key:
            winreg.SetValueEx(key, "Content Type", 0, winreg.REG_SZ, "application/qgz")

        self.assertTrue(
            delete_file_association(
                extension=".qgz",
                prog_id="QDT.QGIS.Project",
                classes_root=TEST_CLASSES_ROOT,
            )
        )
        self.assertFalse(hkcu_key_exists(rf"{TEST_CLASSES_ROOT}\QDT.QGIS.Project"))
        self.assertIsNone(
            get_file_association_command("QDT.QGIS.Project", TEST_CLASSES_ROOT)
        )
        # the extension key holds another value: kept, but not bound anymore
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, rf"{TEST_CLASSES_ROOT}\.qgz"
        ) as key:
            self.assertEqual(
                winreg.QueryValueEx(key, "Content Type")[0], "application/qgz"
            )
            with self.assertRaises(FileNotFoundError):
                winreg.QueryValueEx(key, "")

    def test_delete_file_association_other_prog_id(self):
        """An extension associated to another ProgID is left untouched."""
        set_file_association(
            extension=".qgz",
            prog_id="Other.App",
            description="Other",
            icon=r"C:\x\other.ico",
            classes_root=TEST_CLASSES_ROOT,
        )
        self.assertTrue(
            delete_file_association(
                extension=".qgz",
                prog_id="QDT.QGIS.Project",
                classes_root=TEST_CLASSES_ROOT,
            )
        )
        self.assertEqual(
            read_hkcu_default_value(rf"{TEST_CLASSES_ROOT}\.qgz"), "Other.App"
        )

    def test_delete_file_association_nothing_to_delete(self):
        """Removing an association which does not exist is not an error."""
        self.assertTrue(
            delete_file_association(
                extension=".qgz",
                prog_id="QDT.QGIS.Project",
                classes_root=TEST_CLASSES_ROOT,
            )
        )

    def test_get_long_path_name(self):
        """Short names are expanded, a path which does not exist is returned as is."""
        import win32api

        long_dir = Path(tempfile.mkdtemp()).resolve() / "QGIS long folder name"
        long_dir.mkdir()
        self.assertEqual(
            get_long_path_name(win32api.GetShortPathName(str(long_dir))),
            str(long_dir),
        )
        self.assertEqual(get_long_path_name(r"C:\QDT_NO~1\nope"), r"C:\QDT_NO~1\nope")

    def test_has_user_choice_unknown_extension(self):
        """No UserChoice for an extension nobody uses."""
        self.assertFalse(has_user_choice(".qdt_unknown_ext"))

    def test_notify_file_associations_changed(self):
        """Notifying the shell does not raise."""
        notify_file_associations_changed()


# ############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
