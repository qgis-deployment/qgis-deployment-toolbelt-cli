#! python3  # noqa: E265

"""Utilities specific for Linux.

Author: Julien Moura (https://github.com/guts)
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# standard
import logging
import os
import re
import shlex
from configparser import ConfigParser, Error as ConfigParserError
from functools import lru_cache
from os import getenv
from pathlib import Path
from typing import Literal

# project
from qgis_deployment_toolbelt.utils.check_path import check_path


# #############################################################################
# ########## Globals ###############
# ##################################

logger = logging.getLogger(__name__)


# bash startup files
bash_system_dot_bash_profile: Path = Path("/etc/profile.d/qdt")
bash_user_dot_bash_profile: Path = Path.home().joinpath(".bash_profile")
bash_user_dot_bash_login: Path = Path.home().joinpath(".bash_login")
bash_user_dot_profile: Path = Path.home().joinpath(".profile")

# QDT block in-file
qdt_block_comment_start = "# BEGIN QDT MANAGED BLOCK"
qdt_block_comment_end = "# END QDT MANAGED BLOCK"


# name rule of a shell variable in bash
# see: https://www.gnu.org/software/bash/manual/bash.html#Definitions
RE_BASH_VARIABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

shell_path_to_names = {
    "bash": ("/bin/bash", "/usr/bin/bash"),
}

# #############################################################################
# ########## Functions #############
# ##################################


def bash_user_which_file_to_store() -> Path:
    """Determine which file to use to store environment variables.

    Returns:
        Path: path to the file to use
    """
    # check if one of the bash file exists and using it. Order matters.
    if bash_user_dot_bash_profile.is_file():
        logger.debug(
            f"Using {bash_user_dot_bash_profile} to store environment variables."
        )
        return bash_user_dot_bash_profile
    elif bash_user_dot_bash_login.is_file():
        logger.debug(
            f"Using {bash_user_dot_bash_login} to store environment variables."
        )
        return bash_user_dot_bash_login
    elif bash_user_dot_profile.is_file():
        logger.debug(f"Using {bash_user_dot_profile} to store environment variables.")
        return bash_user_dot_profile

    logger.info(
        f"None of the files exist. Creating and using {bash_user_dot_profile} to store "
        "environment variables."
    )
    bash_user_dot_profile.touch()
    return bash_user_dot_profile


@lru_cache
def find_key_from_values(value_to_find: str) -> str | None:
    """Finds the key corresponding to a given value in a dictionary where values are
    tuples.

    Args:
        value_to_find (str): The value to search for in the dictionary values.

    Returns:
        str | None: The key corresponding to the found value. Returns None if the value
            is not found.
    """

    for key, values in shell_path_to_names.items():
        if value_to_find in values:
            return key
    return None


def get_environment_variable(envvar_name: str, scope: str = "user") -> str | None:
    """Get environment variable from Linux profile file.

    Args:
        envvar_name (str): environment variable name (= key) to retrieve
        scope (str, optional): environment variable scope. Must be "user" or "system",
            defaults to "user". Defaults to "user".

    Returns:
        str | None: environment variable value or None if not found
    """

    profile_file = get_profile_file(scope)

    if profile_file is not None:
        logger.debug(f"parsing {profile_file}")

        # Read file content
        with profile_file.open(mode="r", encoding="UTF-8") as file:
            lines = file.readlines()

        # look for export line, the last one wins as in the shell
        env_value = None
        export_prefix = f"export {envvar_name}="
        for line in lines:
            if line.strip().startswith(export_prefix):
                env_value = _read_export_value(line.strip()[len(export_prefix) :])

        logger.debug(f"Value for environment variable {envvar_name}: {env_value}")

        return env_value
    else:
        logger.error("Profile file was not found.")
        return None


def set_environment_variable(
    envvar_name: str, envvar_value: str | bool | int, scope: str = "user"
) -> bool:
    """Set environment variable in Linux profile file.

    Args:
        envvar_name (str): environment variable name (= key) to set
        envvar_value (str): environment variable value to set
        scope (str, optional): environment variable scope. Must be "user" or "system",
            defaults to "user". Defaults to "user".

    Returns:
        bool: True if environment variable correctly set or False if not
    """
    if not RE_BASH_VARIABLE_NAME.match(envvar_name):
        logger.error(
            f"'{envvar_name}' is not a valid name for a shell variable (letters, "
            "digits and underscores, not starting with a digit). Environment variable "
            "not set."
        )
        return False

    if isinstance(envvar_value, bool):
        envvar_value = str(bool(envvar_value)).lower()

    if get_environment_variable(envvar_name, scope) is not None:
        logger.info(f"Environment variable {envvar_name} already there")
        if get_environment_variable(envvar_name, scope) != envvar_value:
            logger.info("Environment variable value to be changed")
            delete_environment_variable(envvar_name)
        else:
            logger.info(f"Environment variable already set to {envvar_value}")
            return True

    profile_file = get_profile_file(scope)

    if profile_file is not None:
        logger.debug(f"parsing {profile_file}")

        export_line = f"export {envvar_name}={shlex.quote(str(envvar_value))}"
        block_start_found = False
        block_end_found = False
        block_end_line: int = 0
        line_found = False

        # Read file content
        with profile_file.open(mode="r", encoding="UTF-8") as file:
            lines = file.readlines()

        # look for block and export line
        line_number: int = 0
        for line in lines:
            if line.strip() == qdt_block_comment_start:
                block_start_found = True
            elif line.strip() == qdt_block_comment_end:
                block_end_found = True
                block_end_line = line_number
            elif line.strip() == export_line:
                line_found = True
            # line counter
            line_number += 1

        # check if block exist
        block_found = all([block_start_found, block_end_found])

        if line_found:
            logger.debug(
                f"Environment variable and key {envvar_name}={envvar_value} is already present"
            )
            return True
        else:
            if block_found:
                lines.insert(block_end_line, f"{export_line}\n")

                with profile_file.open(mode="w", encoding="UTF-8") as file:
                    file.writelines(lines)
                logger.info(
                    f"QDT block was already here but not the line: '{export_line}. "
                    "It has been added."
                )
                return True
            else:
                new_lines = (
                    f"\n{qdt_block_comment_start}\n",
                    f"{export_line}\n",
                    f"{qdt_block_comment_end}",
                )
                with profile_file.open(mode="a", encoding="UTF-8") as file:
                    file.writelines(new_lines)
                logger.info(
                    f"Nor QDT block and the line: '{export_line}' were present. "
                    "Both have been added."
                )
                return True
    else:
        logger.error("Profile file was not found.")
        return False


def delete_environment_variable(
    envvar_name: str, scope: Literal["system", "user"] = "user"
) -> bool:
    """Remove environment variable from Linux profile file.

    Args:
        envvar_name (str): environment variable name (= key) to remove
        scope (str, optional): environment variable scope. Must be "user" or "system",
            defaults to "user". Defaults to "user".

    Returns:
        bool: True if environment variable successfully removed or False if not
    """
    # check and get profile file
    profile_file = get_profile_file(scope=scope)
    if not profile_file:
        logger.error("Profile file was not found.")
        return False

    # start parsing it
    logger.debug(f"Parsing {profile_file}")

    line_begin = f"export {envvar_name}="
    block_start_found = False
    block_start_line: int = 0
    block_end_found = False
    block_end_line: int = 0
    line_found = False
    line_begin_line: int = 0

    # read file content
    with profile_file.open(mode="r", encoding="UTF-8") as file:
        lines = file.readlines()

    # look for block and beginning of line
    line_number: int = 0
    for line in lines:
        if line.strip() == qdt_block_comment_start:
            block_start_found = True
            block_start_line = line_number
        elif line.strip() == qdt_block_comment_end:
            block_end_found = True
            block_end_line = line_number
        elif line_begin in line.strip():
            line_found = True
            line_begin_line = line_number
        # line counter
        line_number += 1

    # check if block exist
    all([block_start_found, block_end_found])

    pos = []
    if line_found:
        pos.append(line_begin_line)
        logger.debug(
            f"Environment variable and key {envvar_name} was found. It will be removed"
        )
    if block_start_found:
        pos.append(block_start_line)
        logger.debug(
            f"QDT block start was found for '{envvar_name}'. Block start will be removed."
        )
    if block_end_found:
        pos.append(block_end_line)
        logger.info(
            f"QDT block end was found for: '{envvar_name}'. Block end will be removed."
        )

    new_lines = [lines[i] for i, e in enumerate(lines) if i not in pos]
    with profile_file.open(mode="w", encoding="UTF-8") as file:
        file.writelines(new_lines)
    logger.info(
        f"QDT block for environment variable '{envvar_name}' has been removed. "
        "Shell profile updated."
    )
    return True


def _read_export_value(raw_value: str) -> str:
    """Return the value that the shell assigns from the right side of an export line.

    Quotes are removed, as the shell does. For a legacy unquoted value holding spaces,
    the shell only assigns its first word: that's what is returned, so that the line
    is detected as different from the expected value and rewritten.

    Args:
        raw_value (str): text after ``export NAME=``

    Returns:
        str: value assigned by the shell, the raw text if it can't be parsed
    """
    try:
        words = shlex.split(raw_value)
    except ValueError:
        logger.warning(f"Unable to parse the shell value: {raw_value}")
        return raw_value

    return words[0] if words else ""


def refresh_environment() -> bool:
    """Just here to be equivalent with Windows logic.

    TODO: refacto merging win32 methods in a single class.

    Returns:
        bool: always True
    """
    logger.info(
        "Changes in environment variables wont' be applied until you log out/log in or "
        f"reload your profile: 'bash source {bash_user_which_file_to_store()}'"
    )
    return True


def get_profile_file(scope: Literal["system", "user"]) -> Path | None:
    """Get Linux profile file depending on shell and scope.

    Args:
        scope (str, optional): environment variable scope. Must be "user" or "system",
            defaults to "user". Defaults to "user".

    Returns:
        str | None: profile file path or None if not found
    """
    if scope == "system":
        try:
            if not bash_system_dot_bash_profile.is_file():
                bash_system_dot_bash_profile.touch()
            check_path(
                input_path=bash_system_dot_bash_profile,
                must_be_a_file=True,
                must_exists=True,
                must_be_writable=True,
                must_be_readable=True,
            )
            logger.debug(
                f"{bash_system_dot_bash_profile} exists and it's writable. It will be used."
            )
            return bash_system_dot_bash_profile
        except PermissionError as err:
            logger.error(
                f"{bash_system_dot_bash_profile} is not accessible to the user. Trace: {err}"
            )
            return

    elif scope == "user":
        return bash_user_which_file_to_store()
    else:
        logger.error(f"Scope {scope} not handled. Fallback to 'user'.")
        return get_profile_file(scope="user")


def get_user_desktop_folder() -> Path:
    """Return the user Desktop folder, as set in the XDG user directories
    configuration file (`~/.config/user-dirs.dirs`), else `~/Desktop`.

    Partly inspired from https://stackoverflow.com/a/13742626/2556577.

    Returns:
        Path: path to the current user Desktop folder.
    """
    default_value = Path(Path.home(), "Desktop")

    # have a look to XDG configuration file with user folders
    config_xdg_user_dirs = Path(get_user_home_folder(), ".config", "user-dirs.dirs")
    is_config_file_usable = check_path(
        input_path=config_xdg_user_dirs,
        must_be_a_file=True,
        must_be_readable=True,
        must_exists=True,
        raise_error=False,
    )
    if is_config_file_usable:
        with config_xdg_user_dirs.open(mode="r", encoding="UTF-8") as bf_config:
            data = bf_config.read()

        desktop_paths = re.findall('XDG_DESKTOP_DIR="([^"]*)', data)
        if len(desktop_paths):
            return Path(
                re.sub(r"\$HOME", str(Path("~").expanduser()), desktop_paths[0])
            )

    return default_value


def escape_freedesktop_exec_quoted(value: str) -> str:
    """Escape a value to be placed between double quotes in the Exec key of a
    desktop entry.

    Rules are applied in reverse order of the reading:

    1. quoting rule (backslash before reserved characters)
    2. then field codes (`%` doubled)
    3. then string
    escaping (backslash doubled).

    See: https://specifications.freedesktop.org/desktop-entry-spec/latest/exec-variables.html

    Args:
        value (str): value to escape

    Returns:
        str: escaped value, without surrounding quotes
    """
    escaped = re.sub(r'(["`$\\])', r"\\\1", value)
    return escaped.replace("%", "%%").replace("\\", "\\\\")


def get_user_home_folder() -> Path:
    """Return the user home folder.

    Returns:
        Path: path to the user home
    """
    home = None
    try:
        home = Path.home()
    except RuntimeError as err:
        logger.debug("Home directory can’t be resolved with pathlib: %s", err)
    # try another way
    if home is None:
        home = Path("~").expanduser()
    if home is None:
        home = os.path.normpath(os.environ.get("HOME", str(Path().resolve())))
    return Path(home)


def get_user_startmenu_folder() -> Path:
    """Return the folder where FreeDesktop applications launchers are stored for the
    user, i.e. the equivalent of the Windows Start Menu: `$XDG_DATA_HOME/applications`.

    See: https://specifications.freedesktop.org/desktop-entry-spec/latest/

    Returns:
        Path: path to the user applications folder
    """
    return get_xdg_data_home() / "applications"


def read_shortcut(shortcut_path: Path) -> tuple[str, Path | None] | None:
    """Read the description and the working directory of a FreeDesktop shortcut.

    Args:
        shortcut_path (Path): path to the .desktop file

    Returns:
        tuple[str, Path | None] | None: description ('Comment' key) and working
            directory, or None if the shortcut can't be read
    """
    parser = ConfigParser(interpolation=None)
    try:
        parser.read(shortcut_path, encoding="UTF-8")
        description = parser.get("Desktop Entry", "Comment", fallback="")
        work_dir = parser.get("Desktop Entry", "Path", fallback="") or (
            parser.get("Desktop Action ProfileFolder", "Exec", fallback="")
            .removeprefix("xdg-open")
            .strip()
        )
    except (ConfigParserError, UnicodeDecodeError) as err:
        logger.debug(f"Unable to read shortcut {shortcut_path}: {err}")
        return None

    return description, Path(work_dir) if work_dir else None


def get_xdg_data_home() -> Path:
    """Return the base folder for user data files, following the XDG Base Directory
    specification: `XDG_DATA_HOME`

    See: https://specifications.freedesktop.org/basedir-spec/latest/

    Returns:
        Path: path to the base folder for user data files.
    """
    xdg_data_home = getenv("XDG_DATA_HOME", "")

    if xdg_data_home and Path(xdg_data_home).is_absolute():
        return Path(xdg_data_home)

    if xdg_data_home:
        logger.debug(
            f"XDG_DATA_HOME environment variable is not an absolute path "
            f"('{xdg_data_home}'), so it's ignored as required by the XDG Base "
            "Directory specification."
        )
    return Path.home() / ".local/share"
