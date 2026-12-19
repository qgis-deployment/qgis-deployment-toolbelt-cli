#! python3  # noqa: E265

"""Helpers shared by tests."""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import io
import zipfile
from sys import platform as opersys


if opersys == "win32":
    import winreg


# #############################################################################
# ########## Globals ###############
# ##################################

# Tests must never write in the real `HKCU\Software\Classes`: they use
# `TEST_CLASSES_ROOT` and remove `TEST_REGISTRY_ROOT` afterwards.
TEST_REGISTRY_ROOT: str = r"Software\QDT_tests"
TEST_CLASSES_ROOT: str = rf"{TEST_REGISTRY_ROOT}\Classes"


# #############################################################################
# ########## Functions #############
# ##################################


def build_fake_plugin_zip(
    folder_name: str, version: str, name: str | None = None
) -> bytes:
    """Build in memory a minimal QGIS plugin ZIP archive.

    Args:
        folder_name: name of the plugin folder at the root of the archive
        version: plugin version
        name: plugin name written in metadata.txt. Defaults to the folder name.

    Returns:
        ZIP archive content
    """
    metadata = (
        "[general]\n"
        f"name={name or folder_name}\n"
        f"version={version}\n"
        "qgisMinimumVersion=3.16\n"
        "qgisMaximumVersion=4.99\n"
        "description=Fake plugin used by QDT tests.\n"
        "author=QDT tests\n"
        "email=qdt@example.org\n"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w") as zf:
        zf.writestr(f"{folder_name}/metadata.txt", metadata)
        zf.writestr(f"{folder_name}/__init__.py", "")
    return buffer.getvalue()


def delete_hkcu_key_tree(key_path: str = TEST_REGISTRY_ROOT) -> None:
    """Recursively delete a key (and its subkeys) under HKEY_CURRENT_USER.

    Args:
        key_path: path of the key to delete under HKCU. Defaults to
            TEST_REGISTRY_ROOT.
    """
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            subkeys = []
            index = 0
            while True:
                try:
                    subkeys.append(winreg.EnumKey(key, index))
                    index += 1
                except OSError:
                    break
    except FileNotFoundError:
        return

    for subkey in subkeys:
        delete_hkcu_key_tree(rf"{key_path}\{subkey}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)


def hkcu_key_exists(key_path: str) -> bool:
    """Check if a key exists under HKEY_CURRENT_USER.

    Args:
        key_path: path of the key under HKCU

    Returns:
        True if the key exists
    """
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path):
            return True
    except FileNotFoundError:
        return False


def read_hkcu_default_value(key_path: str) -> str:
    """Read the default value of a key under HKEY_CURRENT_USER.

    Args:
        key_path: path of the key under HKCU

    Returns:
        default value of the key
    """
    return winreg.QueryValue(winreg.HKEY_CURRENT_USER, key_path)
