#! python3  # noqa E265

"""
Usage from the repo root folder:

.. code-block:: bash
    # for whole tests
    python -m unittest tests.test_utils
    # for specific test
    python -m unittest tests.test_utils.TestUtilsLinux.test_win32_getenv
"""

# standard library
import shutil
import subprocess
import tempfile
import unittest
from os import environ
from pathlib import Path
from sys import platform as opersys
from unittest.mock import patch

# project
from qgis_deployment_toolbelt.utils import os_linux


# ############################################################################
# ########## Classes #############
# ################################


class TestUtilsLinux(unittest.TestCase):
    """Test package utilities."""

    @unittest.skipIf(opersys != "linux", "Test specific to Linux.")
    def test_file_to_use_for_storing_environment_variables(self):
        """Test file priority in bash context."""
        with tempfile.TemporaryDirectory(
            prefix="qdt_test_linux_utils_bash_profile"
        ) as tmp_dir_name:
            # reference fake bash files
            tmp_fake_dot_profile = Path(tmp_dir_name).joinpath(".profile")
            os_linux.bash_user_dot_profile = tmp_fake_dot_profile
            tmp_fake_dot_bash_login = Path(tmp_dir_name).joinpath(".bash_login")
            os_linux.bash_user_dot_bash_login = tmp_fake_dot_bash_login
            tmp_fake_dot_bash_profile = Path(tmp_dir_name).joinpath(".bash_profile")
            os_linux.bash_user_dot_bash_profile = tmp_fake_dot_bash_profile

            # create fake .profile
            tmp_fake_dot_profile.touch()
            self.assertEqual(
                os_linux.bash_user_which_file_to_store(),
                tmp_fake_dot_profile,
            )

            # create fake .bash_login
            tmp_fake_dot_bash_login.touch()
            self.assertEqual(
                os_linux.bash_user_which_file_to_store(),
                tmp_fake_dot_bash_login,
            )

            # create fake bash_profile
            tmp_fake_dot_bash_profile.touch()
            os_linux.bash_user_dot_bash_profile = Path(tmp_dir_name).joinpath(
                ".bash_profile"
            )
            self.assertEqual(
                os_linux.bash_user_which_file_to_store(),
                tmp_fake_dot_bash_profile,
            )

    def test_escape_freedesktop_exec_quoted(self):
        """Reserved characters are escaped following the Desktop Entry
        specification, as written in the file."""
        cases = (
            ("/profiles/unit test", "/profiles/unit test"),
            ('say "hi"', r'say \\"hi\\"'),
            ("cost $HOME", r"cost \\$HOME"),
            ("back`tick`", r"back\\`tick\\`"),
            ("100%", "100%%"),
            ("back\\slash", r"back\\\\slash"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(
                    os_linux.escape_freedesktop_exec_quoted(value), expected
                )

    def test_read_shortcut(self):
        """Description and working directory are read from the Path key or the
        'ProfileFolder' action of older shortcuts."""
        action = '[Desktop Action ProfileFolder]\nExec=xdg-open "/profiles/my profile"'
        cases = (
            # (shortcut content, expected working directory)
            (f"Path=/profiles/my profile\n{action}", "/profiles/my profile"),
            # created by QDT 0.40 to 0.49: unquoted path in the action only
            (
                "[Desktop Action ProfileFolder]\nExec=xdg-open /profiles/my profile",
                "/profiles/my profile",
            ),
            ("", None),
        )
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            shortcut_path = Path(tmp_dir, "qdt.my.profile.qgis.desktop")
            for content, expected in cases:
                with self.subTest(content=content):
                    shortcut_path.write_text(
                        f"[Desktop Entry]\nComment=My shortcut\n{content}\n",
                        encoding="UTF-8",
                    )
                    self.assertEqual(
                        os_linux.read_shortcut(shortcut_path),
                        ("My shortcut", Path(expected) if expected else None),
                    )

    def test_get_xdg_data_home(self):
        """Use XDG_DATA_HOME used only it's an absolute path."""
        default = Path.home() / ".local/share"
        with patch.dict(environ, clear=False) as patched_environ:
            patched_environ.pop("XDG_DATA_HOME", None)
            self.assertEqual(os_linux.get_xdg_data_home(), default)

        absolute = Path.home() / "xdg_data"
        for value, expected in (("", default), (str(absolute), absolute)):
            with (
                self.subTest(value=value),
                patch.dict(environ, {"XDG_DATA_HOME": value}),
            ):
                self.assertEqual(os_linux.get_xdg_data_home(), expected)

        with (
            patch.dict(environ, {"XDG_DATA_HOME": "relative/xdg_data"}),
            self.assertLogs("qgis_deployment_toolbelt.utils.os_linux", level="DEBUG"),
        ):
            self.assertEqual(os_linux.get_xdg_data_home(), default)

    # -- Environment variables in the shell profile ---------------------------------
    ENV_VALUES = (
        "/home/jdoe/Mes Documents/QGIS",
        "it's",
        "$HOME `id`; echo injected",
        "simple",
        "",
    )

    def test_set_environment_variable_value_read_by_shell(self):
        """The value written in the profile file is the one the shell assigns."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_file = Path(tmp_dir, ".profile")
            for value in self.ENV_VALUES:
                profile_file.write_text("", encoding="UTF-8")
                with (
                    self.subTest(value=value),
                    patch.object(
                        os_linux, "get_profile_file", return_value=profile_file
                    ),
                ):
                    self.assertTrue(
                        os_linux.set_environment_variable("QDT_TEST_VAR", value)
                    )
                    self.assertEqual(
                        os_linux.get_environment_variable("QDT_TEST_VAR"), value
                    )
                    # read by a POSIX shell
                    if shutil.which("sh"):
                        shell_value = subprocess.run(  # noqa: S603
                            [
                                "sh",
                                "-c",
                                f'. "{profile_file}"; printf %s "$QDT_TEST_VAR"',
                            ],
                            capture_output=True,
                            check=True,
                            text=True,
                        )
                        self.assertEqual(shell_value.stdout, value)
                        self.assertEqual(shell_value.stderr, "")

    def test_set_environment_variable_rewrites_once(self):
        """Setting a variable again doesn't duplicate its line, and a legacy unquoted
        line with spaces is rewritten."""
        value = "/home/jdoe/Mes Documents/QGIS"
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_file = Path(tmp_dir, ".profile")
            profile_file.write_text(
                f"{os_linux.qdt_block_comment_start}\n"
                f"export QDT_TEST_VAR={value}\n"
                f"{os_linux.qdt_block_comment_end}\n",
                encoding="UTF-8",
            )
            with patch.object(os_linux, "get_profile_file", return_value=profile_file):
                # the shell only assigns the first word of the legacy line
                self.assertEqual(
                    os_linux.get_environment_variable("QDT_TEST_VAR"),
                    "/home/jdoe/Mes",
                )
                for _ in range(2):
                    os_linux.set_environment_variable("QDT_TEST_VAR", value)

            export_lines = [
                line
                for line in profile_file.read_text(encoding="UTF-8").splitlines()
                if line.startswith("export QDT_TEST_VAR=")
            ]
            self.assertEqual(export_lines, ["export QDT_TEST_VAR='" + value + "'"])

    def test_get_environment_variable_exact_name(self):
        """Only the export line of the variable is read, not a line that contains
        its name."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_file = Path(tmp_dir, ".profile")
            profile_file.write_text(
                "export QDT_TEST_VAR=right\n"
                "export QDT_TEST_VAR_OTHER=wrong\n"
                "# QDT_TEST_VAR=comment\n",
                encoding="UTF-8",
            )
            with patch.object(os_linux, "get_profile_file", return_value=profile_file):
                self.assertEqual(
                    os_linux.get_environment_variable("QDT_TEST_VAR"), "right"
                )
                self.assertIsNone(os_linux.get_environment_variable("QDT_TEST"))

    def test_set_environment_variable_bad_name(self):
        """A name refused by the shell is not written."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_file = Path(tmp_dir, ".profile")
            profile_file.write_text("", encoding="UTF-8")
            for name in ("ProgramFiles(x86)", "1QDT", "QDT-VAR", "QDT VAR"):
                with (
                    self.subTest(name=name),
                    patch.object(
                        os_linux, "get_profile_file", return_value=profile_file
                    ),
                ):
                    self.assertFalse(os_linux.set_environment_variable(name, "x"))
                    self.assertEqual(profile_file.read_text(encoding="UTF-8"), "")

    def test_set_environment_variable_block_ends_with_newline(self):
        """A line appended after the QDT block by another tool stays on its own
        line."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_file = Path(tmp_dir, ".profile")
            profile_file.write_text("", encoding="UTF-8")
            with patch.object(os_linux, "get_profile_file", return_value=profile_file):
                os_linux.set_environment_variable("QDT_TEST_VAR", "1")
            # e.g. echo "export OTHER=2" >> ~/.profile
            with profile_file.open("a", encoding="UTF-8") as file:
                file.write("export OTHER=2\n")

            self.assertIn(
                f"{os_linux.qdt_block_comment_end}\nexport OTHER=2\n",
                profile_file.read_text(encoding="UTF-8"),
            )

    def test_delete_environment_variable_keeps_others(self):
        """Removing a variable keeps the other variables of the QDT block, and the
        block is removed with its last variable."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_file = Path(tmp_dir, ".profile")
            profile_file.write_text("# user line\n", encoding="UTF-8")
            with patch.object(os_linux, "get_profile_file", return_value=profile_file):
                os_linux.set_environment_variable("QDT_TEST_ONE", "1")
                os_linux.set_environment_variable("QDT_TEST_TWO", "2")
                # changing a value removes then writes the line again
                os_linux.set_environment_variable("QDT_TEST_ONE", "one")

                self.assertTrue(os_linux.delete_environment_variable("QDT_TEST_TWO"))
                self.assertEqual(
                    profile_file.read_text(encoding="UTF-8").split(),
                    [
                        "#",
                        "user",
                        "line",
                        *os_linux.qdt_block_comment_start.split(),
                        "export",
                        "QDT_TEST_ONE=one",
                        *os_linux.qdt_block_comment_end.split(),
                    ],
                )

                self.assertTrue(os_linux.delete_environment_variable("QDT_TEST_ONE"))
                self.assertEqual(
                    profile_file.read_text(encoding="UTF-8").strip(), "# user line"
                )
                # nothing to remove
                self.assertTrue(os_linux.delete_environment_variable("QDT_TEST_ONE"))
                self.assertEqual(
                    profile_file.read_text(encoding="UTF-8").strip(), "# user line"
                )

    def test_set_environment_variable_changes_value_in_scope_file(self):
        """Changing the value of a system variable doesn't touch the user file."""
        with tempfile.TemporaryDirectory(prefix="QDT_test_os_linux_") as tmp_dir:
            profile_files = {
                "system": Path(tmp_dir, "system_profile"),
                "user": Path(tmp_dir, ".profile"),
            }
            profile_files["system"].write_text("", encoding="UTF-8")
            profile_files["user"].write_text(
                "export QDT_TEST_VAR=user\n", encoding="UTF-8"
            )
            with patch.object(
                os_linux,
                "get_profile_file",
                side_effect=lambda scope: profile_files[scope],
            ):
                os_linux.set_environment_variable("QDT_TEST_VAR", "old", "system")
                os_linux.set_environment_variable("QDT_TEST_VAR", "new", "system")

            self.assertEqual(
                profile_files["user"].read_text(encoding="UTF-8"),
                "export QDT_TEST_VAR=user\n",
            )
            self.assertEqual(
                [
                    line
                    for line in profile_files["system"]
                    .read_text(encoding="UTF-8")
                    .splitlines()
                    if line.startswith("export")
                ],
                ["export QDT_TEST_VAR=new"],
            )


# ############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
