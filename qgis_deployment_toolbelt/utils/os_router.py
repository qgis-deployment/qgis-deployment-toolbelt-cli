#! python3
# ruff: noqa: F401

"""Just a router to functions depending on operating system."""

# #############################################################################
# ########## Libraries #############
# ##################################

# standard
from sys import platform as opersys


__all__ = [
    "delete_environment_variable",
    "delete_file_association",
    "get_environment_variable",
    "get_file_association_command",
    "get_long_path_name",
    "get_user_desktop_folder",
    "get_user_home_folder",
    "get_user_startmenu_folder",
    "has_user_choice",
    "notify_file_associations_changed",
    "read_shortcut",
    "refresh_environment",
    "set_environment_variable",
    "set_file_association",
]


if opersys == "win32":
    from qgis_deployment_toolbelt.utils.os_windows import (
        delete_environment_variable,
        delete_file_association,
        get_environment_variable,
        get_file_association_command,
        get_long_path_name,
        get_user_desktop_folder,
        get_user_home_folder,
        get_user_startmenu_folder,
        has_user_choice,
        notify_file_associations_changed,
        read_shortcut,
        refresh_environment,
        set_environment_variable,
        set_file_association,
    )
elif opersys == "linux":
    from qgis_deployment_toolbelt.utils.os_linux import (
        delete_environment_variable,
        get_environment_variable,
        get_user_desktop_folder,
        get_user_home_folder,
        get_user_startmenu_folder,
        read_shortcut,
        refresh_environment,
        set_environment_variable,
    )

    delete_file_association = None
    get_file_association_command = None
    get_long_path_name = None
    has_user_choice = None
    notify_file_associations_changed = None
    set_file_association = None
elif opersys == "darwin":
    from qgis_deployment_toolbelt.utils.os_mac import (
        get_user_desktop_folder,
        get_user_home_folder,
        get_user_startmenu_folder,
    )

    delete_environment_variable = None
    delete_file_association = None
    get_environment_variable = None
    get_file_association_command = None
    get_long_path_name = None
    has_user_choice = None
    notify_file_associations_changed = None
    read_shortcut = None
    refresh_environment = None
    set_environment_variable = None
    set_file_association = None
else:
    delete_environment_variable = None
    delete_file_association = None
    get_environment_variable = None
    get_file_association_command = None
    get_long_path_name = None
    get_user_desktop_folder = None
    get_user_home_folder = None
    get_user_startmenu_folder = None
    has_user_choice = None
    notify_file_associations_changed = None
    read_shortcut = None
    refresh_environment = None
    set_environment_variable = None
    set_file_association = None
