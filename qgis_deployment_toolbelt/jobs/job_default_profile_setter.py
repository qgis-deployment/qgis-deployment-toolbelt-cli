#! python3  # noqa: E265

"""
Set the default profile in profiles.ini file.

Author: Nicolas Godet (https://github.com/nicogodet)
"""


# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import logging
from os import getenv
from pathlib import Path
from sys import platform as opersys
from typing import Any, Literal

# 3rd party
from pydantic import field_validator
from pydantic_core import PydanticCustomError

# package
from qgis_deployment_toolbelt.constants import QGIS_FILE_ASSOCIATIONS_WINDOWS
from qgis_deployment_toolbelt.jobs.generic_job import GenericJob
from qgis_deployment_toolbelt.jobs.options import JobOptions
from qgis_deployment_toolbelt.utils.ini_parser_with_path import CustomConfigParser


# Imports depending on operating system
if opersys == "win32":
    """windows"""
    from qgis_deployment_toolbelt.utils.os_windows import (
        delete_file_association,
        get_file_association_command,
        get_long_path_name,
        has_user_choice,
        notify_file_associations_changed,
        set_file_association,
    )


# #############################################################################
# ########## Globals ###############
# ##################################

# logs
logger = logging.getLogger(__name__)


# #############################################################################
# ########## Classes ###############
# ##################################


class DefaultProfileSetterOptions(JobOptions):
    """Options of the default-profile-setter job."""

    #: name of the profile to set as default profile
    profile: str
    #: value forced for the profile selection policy (QGIS selectionPolicy):
    #: 0: last closed profile, 1: default profile, 2: ask at startup.
    #: None: the selection policy is left as is.
    force_profile_selection_policy: Literal[0, 1, 2] | None = None
    #: Windows only: associate QGIS files to the QGIS executable used by QDT, project
    #: files being opened in the profile
    set_file_associations: bool = False

    @field_validator("force_profile_selection_policy", mode="before")
    @classmethod
    def _int_only(cls, value: Any) -> Any:
        """Reject values which are not integers: even in strict mode, pydantic
        accepts booleans and floats equal to a literal (True as 1, 1.0 as 1)."""
        if value is not None and type(value) is not int:
            raise PydanticCustomError("int_type", "Input should be a valid integer")
        return value


class JobDefaultProfileSetter(GenericJob):
    """Job to set the default profile in profiles.ini file."""

    # inherited
    ID: str = "default-profile-setter"

    # custom
    OPTIONS = DefaultProfileSetterOptions
    # key under HKEY_CURRENT_USER where file associations are written (Windows)
    REGISTRY_CLASSES_ROOT: str = r"Software\Classes"

    def __init__(self, options: dict | None) -> None:
        """Instantiate the class.

        Args:
            options (dict | None): options set in the ``with`` key of the scenario
                step, see DefaultProfileSetterOptions
        """
        super().__init__()
        self.options = DefaultProfileSetterOptions.from_dict(options, job_id=self.ID)

    def run(self) -> None:
        """Execute job logic."""
        # check of there are some profiles folders within the installed folder
        installed_profiles = self.list_installed_profiles()
        if installed_profiles is None:
            logger.error("No QGIS profile found in the installed folder.")
            return

        # check if the provided profile name exists in the installed profiles
        qdt_profile = self.get_matching_profile_from_name(
            li_profiles=installed_profiles,
            profile_name=self.options.profile,
        )
        if not qdt_profile:
            logger.error("No QGIS profile matching the provided profile name.")
            return

        selection_policy = self.options.force_profile_selection_policy

        ini_profiles_path = self.qgis_profiles_path / "profiles.ini"

        # check if the profiles.ini file exists and create it with default profile set
        # if not
        if not ini_profiles_path.exists():
            logger.warning(
                "Configuration file profiles.ini doesn't exist. "
                "It will be created but maybe it was not the expected behavior."
            )
            ini_profiles_path.touch(exist_ok=True)
            data = f"[core]\ndefaultProfile={self.options.profile}"
            if selection_policy is not None:
                data += f"\nselectionPolicy={selection_policy}"
            ini_profiles_path.write_text(
                data=data,
                encoding="UTF8",
            )
            logger.info(f"Default profile set to {self.options.profile}")
            if self.options.set_file_associations:
                self._set_file_associations(profile_folder_name=qdt_profile.folder.name)
            logger.debug(f"Job {self.ID} ran successfully.")
            return

        ini_profiles = CustomConfigParser()
        ini_profiles.optionxform = str
        ini_profiles.read(self.qgis_profiles_path / "profiles.ini", encoding="UTF8")

        # set the default profile
        if not ini_profiles.has_section("core"):
            ini_profiles.add_section("core")

        ini_profiles.set("core", "defaultProfile", self.options.profile)
        if selection_policy is not None:
            if (
                ini_profiles.has_option("core", "selectionPolicy")
                and ini_profiles.getint("core", "selectionPolicy") != selection_policy
            ):
                logger.info(
                    "The selection policy is already set in the profiles.ini file. "
                    f"It will be overridden from {ini_profiles.getint('core', 'selectionPolicy')} to {selection_policy}."
                )
            elif not ini_profiles.has_option("core", "selectionPolicy"):
                logger.info(
                    "The selection policy is not set in the profiles.ini file. "
                    f"It will be set to {selection_policy}."
                )
            ini_profiles.set("core", "selectionPolicy", str(selection_policy))

        with ini_profiles_path.open("w", encoding="UTF8") as wf:
            ini_profiles.write(wf, space_around_delimiters=False)
            logger.info(f"Default profile set to {self.options.profile}")

        if self.options.set_file_associations:
            self._set_file_associations(profile_folder_name=qdt_profile.folder.name)

        logger.debug(f"Job {self.ID} ran successfully.")

    # -- INTERNAL LOGIC ------------------------------------------------------
    def _get_qgis_icon(self, qgis_exe: Path, icon_name: str) -> str:
        """Get the icon of a QGIS file type, as shipped by OSGeo4W installers:
        <root>/apps/<package>/icons/<icon_name>, next to <root>/bin/<package>-bin.exe.

        Args:
            qgis_exe (Path): path to the QGIS executable
            icon_name (str): icon file name (e.g. qgis-qgs.ico)

        Returns:
            str: path to the icon if it exists, else the QGIS executable's own icon
        """
        package_name = qgis_exe.stem.removesuffix("-bin")
        icon_path = qgis_exe.parent.parent / "apps" / package_name / "icons" / icon_name
        if icon_path.is_file():
            return str(icon_path)

        logger.debug(
            f"Icon {icon_path} not found. The QGIS executable icon is used instead."
        )
        return f'"{qgis_exe}",0'

    def _remove_stale_file_associations(self) -> None:
        """Remove the file associations written by a previous run if the QGIS
        executable they open does not exist anymore. Otherwise they would keep
        taking precedence over the working machine-wide ones.
        """
        project_prog_id = next(a[1] for a in QGIS_FILE_ASSOCIATIONS_WINDOWS if a[4])
        command = get_file_association_command(
            prog_id=project_prog_id, classes_root=self.REGISTRY_CLASSES_ROOT
        )
        if not command:
            return

        # the command written by QDT is: "<exe>" [options] "%1"
        registered_exe = command.split('"')[1] if command.startswith('"') else None
        if registered_exe and Path(registered_exe).is_file():
            logger.info(
                f"Existing file associations to {registered_exe} are kept as they are."
            )
            return

        for extension, prog_id, *_ in QGIS_FILE_ASSOCIATIONS_WINDOWS:
            delete_file_association(
                extension=extension,
                prog_id=prog_id,
                classes_root=self.REGISTRY_CLASSES_ROOT,
            )
        notify_file_associations_changed()
        logger.warning(
            "File associations previously set by QDT have been removed: they were "
            f"opening a QGIS executable which does not exist anymore ({command})."
        )

    def _set_file_associations(self, profile_folder_name: str) -> None:
        """Associate QGIS file types to the QGIS executable used by QDT, for the
        current user (Windows only). Project files are opened in the given profile.

        Args:
            profile_folder_name (str): name of the installed profile folder
        """
        if opersys != "win32":
            logger.warning(
                "Option 'set_file_associations' is only supported on Windows. "
                f"It is ignored on {opersys}."
            )
            return

        qgis_exe = self.os_config.get_qgis_bin_path()
        if not qgis_exe or not Path(qgis_exe).is_file():
            logger.error(
                f"QGIS executable not found: {qgis_exe}. File associations are not "
                "set. Check QDT_QGIS_EXE_PATH or use the qgis-installation-finder job."
            )
            self._remove_stale_file_associations()
            return
        # absolute path with long names, but without following junctions or links:
        # the configured path may be a stable alias to a versioned install folder
        qgis_exe = Path(get_long_path_name(str(Path(qgis_exe).absolute())))

        # Explorer may not start QGIS with the environment QDT runs in
        profiles_path_arg = ""
        if custom_config_path := getenv("QGIS_CUSTOM_CONFIG_PATH"):
            custom_config_path = str(Path(custom_config_path).absolute())
            if custom_config_path.endswith("\\"):
                # drive root: a single trailing backslash would escape the quote
                custom_config_path += "\\"
            profiles_path_arg = f' --profiles-path "{custom_config_path}"'

        open_command = (
            f'"{qgis_exe}"{profiles_path_arg} --profile "{profile_folder_name}" "%1"'
        )
        failed_extensions: list[str] = []
        for (
            extension,
            prog_id,
            description,
            icon_name,
            can_open,
        ) in QGIS_FILE_ASSOCIATIONS_WINDOWS:
            if not set_file_association(
                extension=extension,
                prog_id=prog_id,
                description=description,
                icon=self._get_qgis_icon(qgis_exe=qgis_exe, icon_name=icon_name),
                command=open_command if can_open else None,
                classes_root=self.REGISTRY_CLASSES_ROOT,
            ):
                failed_extensions.append(extension)
            elif has_user_choice(extension):
                logger.warning(
                    f"A default application has been chosen by the user for "
                    f"'{extension}' files ('Always open with'). Windows keeps this "
                    "choice over the association set by QDT."
                )

        notify_file_associations_changed()
        associated_extensions = [
            a[0]
            for a in QGIS_FILE_ASSOCIATIONS_WINDOWS
            if a[0] not in failed_extensions
        ]
        if failed_extensions:
            logger.warning(
                f"QGIS files {', '.join(failed_extensions)} could not be associated "
                "(see errors above)."
            )
        if associated_extensions:
            logger.info(
                f"QGIS files ({', '.join(associated_extensions)}) associated to "
                f"{qgis_exe} with profile '{profile_folder_name}'."
            )
