#! python3  # noqa: E265

"""
Manage splash screens for QGIS Profiles.

Author: Julien Moura (https://github.com/guts)
"""


# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import logging
from pathlib import Path
from typing import Literal

# package
from qgis_deployment_toolbelt.constants import QGIS_PROFILE_CUSTOMIZATION_XML_FILENAME
from qgis_deployment_toolbelt.exceptions import SplashScreenBadDimensionsError
from qgis_deployment_toolbelt.jobs.generic_job import GenericJob
from qgis_deployment_toolbelt.jobs.options import JobOptions
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile
from qgis_deployment_toolbelt.profiles.qgis_customization_xml_handler import (
    QgisCustomizationXmlHelper,
)
from qgis_deployment_toolbelt.profiles.qgis_ini_handler import QgisIniHelper
from qgis_deployment_toolbelt.utils.check_image_size import check_image_dimensions


# #############################################################################
# ########## Globals ###############
# ##################################

# logs
logger = logging.getLogger(__name__)


# #############################################################################
# ########## Classes ###############
# ##################################


class SplashScreenManagerOptions(JobOptions):
    """Options of the splash-screen-manager job."""

    #: what to do with the splash screen
    action: Literal["create", "create_or_restore", "remove"] = "create_or_restore"
    #: raise an error if the image dimensions don't comply with QGIS recommendations
    strict: bool = False

    DEPRECATED_VALUES = {
        "action": {
            "create": "It does the same as 'create_or_restore': use "
            "'create_or_restore' instead or remove the 'action' option."
        }
    }


class JobSplashScreenManager(GenericJob):
    """
    Job to set-up splash screen for QGIS profile.
    """

    ID: str = "splash-screen-manager"
    OPTIONS = SplashScreenManagerOptions
    DEFAULT_SPLASH_FILEPATH: str = "images/splash.png"
    SPLASH_FILENAME: str = "splash.png"

    def __init__(self, options: dict | None) -> None:
        """Instantiate the class.

        Args:
            options (dict | None): options set in the ``with`` key of the scenario
                step, see SplashScreenManagerOptions. None (no ``with`` key) means
                default values.
        """
        super().__init__()
        self.options = SplashScreenManagerOptions.from_dict(options, job_id=self.ID)

    def run(self) -> None:
        """Execute job logic."""
        # check of there are some profiles folders within the downloaded folder
        downloaded_profiles = self.list_downloaded_profiles()

        if downloaded_profiles is None:
            logger.error("No QGIS profile found in the downloaded folder.")
            return

        # iterate over downloaded profiles
        for profile_downloaded in downloaded_profiles:
            logger.debug(
                f"Applying splash screen for downloaded profile '{profile_downloaded.name}'"
            )
            profile_installed = profile_downloaded.installed_profile
            # target QGIS configuration files
            if isinstance(profile_installed, QdtProfile):
                qini_helper_installed = profile_installed.get_qgis_ini_helper()
            else:
                qini_helper_installed = QgisIniHelper(
                    ini_filepath=profile_downloaded.path_in_qgis
                    / "QGIS"
                    / self.os_config.qgis_profile_ini_filename,
                    ini_type="profile_settings",
                )

            if self.options.action == "remove":
                self.set_customization_splash_screen(
                    qini_helper=qini_helper_installed, switch=False
                )
            elif self.options.action in ("create", "create_or_restore"):
                # default absolute splash screen path
                installed_splash_screen_filepath = (
                    profile_downloaded.path_in_qgis / self.DEFAULT_SPLASH_FILEPATH
                )
                # check if a profile.json exists
                if isinstance(profile_installed, QdtProfile):
                    # if the splash image referenced into the profile.json exists, make
                    # sure it complies QGIS splash screen naming rules
                    if (
                        isinstance(profile_installed.splash, Path)
                        and profile_installed.splash.is_file()
                    ):
                        # make sure that the filename complies with what QGIS expects
                        if (
                            profile_installed.splash.name
                            != installed_splash_screen_filepath.name
                        ):
                            splash_filepath = profile_installed.splash.with_name(
                                self.SPLASH_FILENAME
                            )
                            profile_installed.splash.replace(splash_filepath)
                            logger.debug(
                                f"Specified splash screen renamed into {splash_filepath} "
                                "to comply with QGIS expectations."
                            )
                        else:
                            # homogeneize filepath var name
                            logger.debug(
                                f"{profile_installed.name} Splash screen already exists "
                                f"at {profile_installed.splash} and it complies QGIS "
                                "rules."
                            )

                else:
                    logger.info(
                        f"No profile.json found for profile '{profile_downloaded.folder}'"
                    )

                # now, splash screen image should be at {profile_dir}/images/splash.png
                if not installed_splash_screen_filepath.is_file():
                    if isinstance(profile_installed, QdtProfile):
                        logger.debug(
                            "No splash screen found or defined for profile: "
                            f"{profile_installed.name} ({profile_installed.path_in_qgis})"
                        )
                    else:
                        logger.debug(
                            "No splash screen found or defined for profile: "
                            f"{profile_downloaded.folder} ({profile_downloaded.path_in_qgis})"
                        )
                    continue

                # check image size to fit QGIS restrictions
                is_img_compliant = check_image_dimensions(
                    image_filepath=installed_splash_screen_filepath.resolve(),
                    max_width=605,
                    max_height=305,
                    allowed_images_extensions=(".png",),
                )
                if not is_img_compliant:
                    err = SplashScreenBadDimensionsError(
                        image_filepath=installed_splash_screen_filepath,
                        profile_name=profile_installed.name,
                    )
                    if self.options.strict:
                        raise err
                    else:
                        logger.info(err.message)

                # enable UI customization
                qini_helper_installed.set_ui_customization_enabled(
                    switch=True,
                )
                logger.info(
                    f"Profile {profile_installed.name}: customization enabled "
                    f"in {qini_helper_installed.profile_config_path}"
                )

                # set the splash screen into the customization file
                if self.set_customization_splash_screen(
                    qini_helper=qini_helper_installed,
                    splash_screen_filepath=installed_splash_screen_filepath.resolve(),
                    switch=True,
                ):
                    logger.info(f"Profile {profile_installed.name}: splash screen set")

            else:
                raise NotImplementedError

        logger.debug(f"Job {self.ID} ran successfully.")

    @staticmethod
    def set_customization_splash_screen(
        qini_helper: QgisIniHelper,
        splash_screen_filepath: Path | None = None,
        switch: bool = True,
    ) -> bool:
        """Add/remove the splash screen in the customization file read by QGIS.

        Args:
            qini_helper (QgisIniHelper): helper of the profile settings file
            splash_screen_filepath (Path | None, optional): path to the splash screen
                image. Required if switch is True. Defaults to None.
            switch (bool, optional): True to add, False to remove. Defaults to True.

        Returns:
            bool: True if the customization files are in the expected state.
        """
        ini_filepath = qini_helper.profile_customization_path
        if qini_helper.qgis_version_major < 4:
            return qini_helper.set_splash_screen(
                ini_file=ini_filepath,
                splash_screen_filepath=splash_screen_filepath,
                switch=switch,
            )

        xml_helper = QgisCustomizationXmlHelper(
            xml_filepath=ini_filepath.with_name(QGIS_PROFILE_CUSTOMIZATION_XML_FILENAME)
        )

        if not switch:
            # also clean the legacy file, imported again if the XML file is deleted
            qini_helper.set_splash_screen(ini_file=ini_filepath, switch=False)
            return xml_helper.set_splash_screen(switch=False)

        if (
            not xml_helper.xml_filepath.exists()
            and qini_helper.has_other_customizations_than_splash_screen(ini_filepath)
        ):
            logger.warning(
                f"{ini_filepath} holds UI customizations that QGIS "
                f"{qini_helper.qgis_version_major} imports only while "
                f"{xml_helper.xml_filepath.name} does not exist: splash screen set in "
                "the legacy file to preserve them."
            )
            return qini_helper.set_splash_screen(
                ini_file=ini_filepath,
                splash_screen_filepath=splash_screen_filepath,
                switch=True,
            )

        return xml_helper.set_splash_screen(
            splash_screen_filepath=splash_screen_filepath, switch=True
        )
