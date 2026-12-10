#! python3  # noqa: E265

"""
Download remote QGIS profiles to QDT working folder.

Author: Julien Moura (https://github.com/guts)
"""


# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import logging
from typing import get_args

# 3rd party
from pydantic import Field

# package
from qgis_deployment_toolbelt.constants import DeletionPolicy, ProfilesProtocol
from qgis_deployment_toolbelt.exceptions import JobOptionMissingError
from qgis_deployment_toolbelt.jobs.generic_job import GenericJob
from qgis_deployment_toolbelt.jobs.options import JobOptions
from qgis_deployment_toolbelt.profiles import LocalGitHandler, RemoteGitHandler
from qgis_deployment_toolbelt.profiles.remote_http_handler import HttpHandler


# #############################################################################
# ########## Globals ###############
# ##################################

# logs
logger = logging.getLogger(__name__)


# #############################################################################
# ########## Classes ###############
# ##################################


class ProfilesDownloaderOptions(JobOptions):
    """Options of the qprofiles-downloader job."""

    #: branch of the git repository. Required with the git protocols, ignored with http
    branch: str | None = Field(default=None, min_length=1)
    #: deletion policy to apply when removing files of a git repository.
    #: None = QDT_DELETION_POLICY environment variable
    deletion_policy: DeletionPolicy | None = None
    #: how to download profiles
    protocol: ProfilesProtocol
    #: location of the profiles: URL or file URI
    source: str = Field(pattern=r"^(https?|git|file)://")


class JobProfilesDownloader(GenericJob):
    """
    Job to download remote profiles and set them.
    """

    # inherited
    ID: str = "qprofiles-downloader"

    # custom
    OPTIONS = ProfilesDownloaderOptions
    PROFILES_NAMES_DOWNLOADED: list = []

    def __init__(self, options: dict | None) -> None:
        """Instantiate the class.

        Args:
            options (dict | None): options set in the ``with`` key of the scenario
                step, see ProfilesDownloaderOptions

        Raises:
            JobOptionMissingError: if a git protocol is used without branch
        """
        super().__init__()
        self.options = ProfilesDownloaderOptions.from_dict(options, job_id=self.ID)
        if self.options.protocol != "http" and self.options.branch is None:
            raise JobOptionMissingError(job_id=self.ID, missing_option_name="branch")

        # where QDT downloads remote repositories
        self._ensure_folder_exists(
            folder_path=self.qdt_downloaded_repositories,
            log_label="Local repositories folder",
        )
        logger.debug(f"Local repositories folder: {self.qdt_downloaded_repositories}")

    def run(self) -> None:
        """Execute job logic."""
        # prepare remote source
        if self.options.protocol in ("git_local", "git_remote"):
            if self.options.protocol == "git_remote" or self.options.source.startswith(
                ("git://", "http://", "https://")
            ):
                logger.debug(
                    "Using remote git handler for downloading "
                    f"{self.options.source} "
                    f"(branch : {self.options.branch})"
                )
                downloader = RemoteGitHandler(
                    source_repository_url=self.options.source,
                    branch_to_use=self.options.branch,
                    deletion_policy=self.options.deletion_policy,
                )
            elif self.options.source.startswith("file://"):
                downloader = LocalGitHandler(
                    source_repository_path_or_uri=self.options.source,
                    branch_to_use=self.options.branch,
                    deletion_policy=self.options.deletion_policy,
                )
            else:
                logger.error(
                    f"Source type is not implemented yet: {self.options.source}"
                    f"for '{self.options.protocol}' protocol"
                )
                raise NotImplementedError
        elif self.options.protocol == "http":
            if not self.options.source.startswith(("http://", "https://")):
                logger.error(
                    f"Source type not implemented yet: {self.options.source} "
                    f"for '{self.options.protocol}' protocol"
                )
                raise NotImplementedError
            downloader = HttpHandler(
                source_repository_path_or_uri=self.options.source,
                deletion_policy=self.options.deletion_policy,
            )
        else:
            logger.critical(
                f"Protocol '{self.options.protocol}' is not part of supported ones: "
                f"{get_args(ProfilesProtocol)}"
            )
            raise NotImplementedError

        # run download operation
        downloader.download(destination_local_path=self.qdt_downloaded_repositories)

        # downloaded profiles may have been listed by a previous job: make sure this
        # job and the next ones use the freshly downloaded ones
        self.clear_profiles_cache(folder_path=self.qdt_downloaded_repositories)

        # check of there are some profiles folders within the downloaded folder
        profiles_folders = self.list_downloaded_profiles()
        if profiles_folders is None:
            logger.error("No QGIS profile found in the downloaded folder.")
            return

        # store downloaded profiles names
        self.PROFILES_NAMES_DOWNLOADED = [d.name for d in profiles_folders]
        logger.info(
            f"{len(self.PROFILES_NAMES_DOWNLOADED)} downloaded profiles: "
            f"{', '.join(self.PROFILES_NAMES_DOWNLOADED)}"
        )

        logger.debug(f"Job {self.ID} ran successfully.")


# #############################################################################
# ##### Stand alone program ########
# ##################################

if __name__ == "__main__":
    """Standalone execution."""
    pass
