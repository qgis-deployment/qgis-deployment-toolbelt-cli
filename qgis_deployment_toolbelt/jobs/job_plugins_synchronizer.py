#! python3  # noqa: E265

"""
Synchronize plugins between downloaded and installed profiles.

Author: Julien Moura (https://github.com/guts)
"""


# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import logging
from os.path import expandvars
from pathlib import Path
from shutil import ReadError, unpack_archive
from typing import Literal

# package
from qgis_deployment_toolbelt.constants import (
    MANAGED_PLUGINS_MANIFEST_FILENAME,
    DeletionPolicy,
)
from qgis_deployment_toolbelt.jobs.generic_job import GenericJob
from qgis_deployment_toolbelt.jobs.options import JobOptions
from qgis_deployment_toolbelt.plugins.manifest import (
    _add_plugin_to_manifest,
    _read_qdt_managed_plugins_manifest,
    _write_qdt_managed_plugins_manifest,
)
from qgis_deployment_toolbelt.plugins.plugin import QgisPlugin
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile
from qgis_deployment_toolbelt.utils.trash_or_delete import move_files_to_trash_or_delete


# #############################################################################
# ########## Globals ###############
# ##################################

# logs
logger = logging.getLogger(__name__)


# #############################################################################
# ########## Classes ###############
# ##################################


class PluginsSynchronizerOptions(JobOptions):
    """Options of the qplugins-synchronizer job."""

    #: deletion policy to apply when removing plugins.
    #: None = QDT_DELETION_POLICY environment variable
    deletion_policy: DeletionPolicy | None = None
    #: which profile.json files list the plugins: those of the profiles downloaded
    #: by the running scenario or those of the installed profiles
    profile_ref: Literal["downloaded", "installed"]
    #: folder holding the plugins archives, as downloaded by qplugins-downloader.
    #: '~' and environment variables are expanded. None = plugins folder of QDT.
    source: str | None = None


class JobPluginsSynchronizer(GenericJob):
    """
    Job to download and synchronize plugins.
    """

    # inherited
    ID: str = "qplugins-synchronizer"

    # custom
    OPTIONS = PluginsSynchronizerOptions

    def __init__(self, options: dict | None) -> None:
        """Instantiate the class.

        Args:
            options (dict | None): options set in the ``with`` key of the scenario
                step, see PluginsSynchronizerOptions
        """
        super().__init__()
        self.options = PluginsSynchronizerOptions.from_dict(options, job_id=self.ID)

        # where QDT downloads plugins
        self._ensure_folder_exists(
            folder_path=self.qdt_plugins_folder, log_label="QDT plugins folder"
        )
        logger.debug(f"QDT plugins folder: {self.qdt_plugins_folder}")

        # where to find the plugins archives
        self.plugins_archives_folder = self.qdt_plugins_folder
        if self.options.source:
            self.plugins_archives_folder = Path(
                expandvars(self.options.source)
            ).expanduser()
            if not self.plugins_archives_folder.is_dir():
                logger.warning(
                    f"Plugins source folder {self.plugins_archives_folder} doesn't "
                    "exist: no plugin archive will be found there."
                )
        logger.debug(f"Plugins archives folder: {self.plugins_archives_folder}")

        # which profile.json file to use
        if self.options.profile_ref == "installed":
            self.profiles_path = self.qgis_profiles_path
            logger.debug(
                "Using plugins listed into profile.json files found into profiles "
                "already installed under the QGIS3 user folder: "
                f"{self.profiles_path.resolve()}"
            )
        else:
            self.profiles_path = self.qdt_downloaded_repositories
            logger.debug(
                "Using plugins listed into profile.json files found into profiles "
                "downloaded by the running scenario under the QDT local folder: "
                f"{self.profiles_path.resolve()}"
            )

    def run(self) -> None:
        """Execute job logic."""
        # local vars
        profile_plugins_to_create: list[tuple[QdtProfile, QgisPlugin, Path]] = []
        profile_plugins_to_restore = []
        profile_plugins_to_upgrade: list[tuple[QdtProfile, QgisPlugin, Path]] = []

        # get profiles, downloaded or installed
        qdt_profiles = self.filter_profiles_folder(
            start_parent_folder=self.profiles_path
        )

        if qdt_profiles is None:
            logger.error(
                f"No QGIS profile found in {self.options.profile_ref} folder: "
                f"{self.profiles_path}"
            )
            return

        for qdt_profile in qdt_profiles:
            # determine folder
            if self.options.profile_ref == "installed":
                profile_plugins_folder = qdt_profile.folder / "python/plugins"
            # check if the profile is installed
            elif not qdt_profile.path_in_qgis.joinpath("profile.json").is_file():
                if qdt_profile.plugins:
                    logger.info(
                        f"Profile '{qdt_profile.name}' is not installed in "
                        f"{qdt_profile.path_in_qgis}. Its plugins are not "
                        "synchronized."
                    )
                continue
            else:
                profile_plugins_folder = qdt_profile.path_in_qgis / "python/plugins"

            # parse plugins in profile
            for expected_plugin in qdt_profile.plugins:
                # expected_plugin = expected version to be installed into the profile

                # is the plugin downloaded
                plugin_downloaded_zip_source = (
                    self.plugins_archives_folder
                    / f"{expected_plugin.id_with_version}.zip"
                )
                if not plugin_downloaded_zip_source.is_file():
                    logger.warning(
                        f"Profile {qdt_profile.name} - "
                        f"Plugin {expected_plugin.name} version "
                        f"{expected_plugin.version} should be installed but its "
                        f"archive is not found: {plugin_downloaded_zip_source}"
                    )
                    continue

                # check if the plugin is already installed or not
                plugin_installed_folder = Path(
                    profile_plugins_folder, expected_plugin.installation_folder_name
                )
                if not plugin_installed_folder.is_dir():
                    logger.debug(
                        f"Profile {qdt_profile.name} - "
                        f"Plugin {expected_plugin.name} is not present. It will be added."
                    )
                    profile_plugins_to_create.append(
                        (
                            qdt_profile,
                            expected_plugin,
                            plugin_downloaded_zip_source,
                        )
                    )
                    continue

                # if the plugin is already present into the profile
                plugin_installed: QgisPlugin = QgisPlugin.from_plugin_folder(
                    input_plugin_folder=plugin_installed_folder
                )

                # if the installed plugin has the same version, don't touch anything
                if plugin_installed.version == expected_plugin.version:
                    logger.debug(
                        f"Profile {qdt_profile.name} - "
                        f"Plugin {expected_plugin.name} is already installed "
                        f"with the expected version: {expected_plugin.version}"
                    )
                    continue

                # if versions are different
                if plugin_installed.is_older_than(expected_plugin):
                    logger.info(
                        f"Profile {qdt_profile.name} - "
                        f"Plugin {expected_plugin.name} is already installed "
                        f"but in an older version: {plugin_installed.version} < "
                        f"{expected_plugin.version}. It will be upgraded."
                    )
                    profile_plugins_to_upgrade.append(
                        (qdt_profile, expected_plugin, plugin_downloaded_zip_source)
                    )
                else:
                    logger.debug(
                        f"Profile {qdt_profile.name} - "
                        f"Plugin {expected_plugin.name} is already installed "
                        f"but in a newer version: {plugin_installed.version} > "
                        f"{expected_plugin.version}. It will be kept as is."
                    )

        # log parse results
        if not any(
            (
                profile_plugins_to_create,
                profile_plugins_to_restore,
                profile_plugins_to_upgrade,
            )
        ):
            logger.info(
                f"Every plugins are up to date in the {len(qdt_profiles)} profiles parsed."
            )
        else:
            self.install_plugin_into_profile(
                profile_plugins_to_create + profile_plugins_to_upgrade
            )

        logger.debug(f"Job {self.ID} ran successfully.")

    # -- INTERNAL LOGIC ------------------------------------------------------
    def install_plugin_into_profile(
        self, list_plugins_to_profiles: list[tuple[QdtProfile, QgisPlugin, Path]]
    ):
        """Unzip downloaded plugins into the matching profiles.

        Args:
            list_plugins_to_profiles (List[Tuple[QdtProfile, QgisPlugin, Path]]): list \
                of tuples containing the target profile, the plugin object and the ZIP path.
        """
        # Manifest to keep track of plugins managed by QDT
        qdt_managed_plugins_manifests: dict[Path, dict[str, dict[str, str]]] = {}

        for profile, plugin, source_path in list_plugins_to_profiles:
            if self.options.profile_ref == "installed":
                profile_plugins_folder = profile.folder / "python/plugins"
            else:
                profile_plugins_folder = profile.path_in_qgis / "python/plugins"

            # make sure destination folder exists
            self._ensure_folder_exists(
                folder_path=profile_plugins_folder,
                log_label=f"{profile.name} plugins folder",
            )

            if plugin.upgrade_mode == "delete":
                # if the plugin is already present into the profile, delete it before installing the new version
                plugin_installed_folder = Path(
                    profile_plugins_folder, plugin.installation_folder_name
                )
                if plugin_installed_folder.is_dir():
                    logger.debug(
                        f"Profile {profile.name} - "
                        f"Plugin {plugin.name} is already installed. It will be deleted "
                        "before installing the new version."
                    )
                    try:
                        move_files_to_trash_or_delete(
                            files_to_trash=plugin_installed_folder,
                            policy=self.options.deletion_policy,
                        )
                    except OSError as err:
                        logger.error(
                            f"Profile {profile.name} - "
                            f"Plugin {plugin.name} could not be deleted before "
                            f"installing the new version. Trace: {err}"
                        )
                        continue

            # in some cases related to proxies issues, the plugin archive download
            # returns a success but in fact it's just some HTML error from the proxy
            # (but with wrong HTTP error code...) so the ZIP file is not really a zip...
            try:
                unpack_archive(filename=source_path, extract_dir=profile_plugins_folder)
            except ReadError as err:
                logger.error(
                    f"Plugin {plugin.name} ({plugin.version}) could not be unzipped nor "
                    f"installed in profile {profile.name}. Probably because of corrupted "
                    f"zip file. Is the plugin download worked before? Trace: {err}"
                )
                continue

            # Manifest of profile's plugins managed by QDT
            manifest_path = profile_plugins_folder / MANAGED_PLUGINS_MANIFEST_FILENAME
            if manifest_path not in qdt_managed_plugins_manifests:
                qdt_managed_plugins_manifests[manifest_path] = (
                    _read_qdt_managed_plugins_manifest(manifest_path=manifest_path)
                )
            _add_plugin_to_manifest(
                manifest=qdt_managed_plugins_manifests[manifest_path], plugin=plugin
            )

            logger.info(
                f"Profile {profile.name} - "
                f"Plugin {plugin.name} {plugin.version} has been unzipped from "
                f"{source_path} to {profile_plugins_folder}"
            )

        # save manifests
        for manifest_path, manifest in qdt_managed_plugins_manifests.items():
            _write_qdt_managed_plugins_manifest(
                manifest_path=manifest_path, manifest=manifest
            )


# #############################################################################
# ##### Stand alone program ########
# ##################################

if __name__ == "__main__":
    """Standalone execution."""
    pass
