#! python3  # noqa: E265

"""
Tools to manage the environment setup (variables, etc.)

Author: Julien Moura (https://github.com/guts)
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import logging
import os
from os.path import expanduser, expandvars
from pathlib import Path
from sys import platform as opersys
from typing import Literal

# 3rd party
from pydantic import Field

# package
from qgis_deployment_toolbelt.exceptions import JobOptionMissingError
from qgis_deployment_toolbelt.jobs.generic_job import GenericJob
from qgis_deployment_toolbelt.jobs.options import JobOptions
from qgis_deployment_toolbelt.utils.check_path import (
    check_path_exists,
    check_var_can_be_path,
)
from qgis_deployment_toolbelt.utils.os_router import (
    delete_environment_variable,
    refresh_environment,
    set_environment_variable,
)
from qgis_deployment_toolbelt.utils.str2bool import str2bool
from qgis_deployment_toolbelt.utils.url_helpers import check_str_is_url


# #############################################################################
# ########## Globals ###############
# ##################################


# logs
logger = logging.getLogger(__name__)

# #############################################################################
# ########## Classes ###############
# ##################################


class EnvironmentVariableOptions(JobOptions):
    """Options of one environment variable managed by the manage-env-vars job: the
    ``with`` key of the job is a list of them."""

    #: what to do with the environment variable
    action: Literal["add", "remove"]
    #: name of the environment variable: not empty, without '=' (forbidden char
    name: str = Field(pattern=r"^[^=]+$")
    #: level of the environment variable
    scope: Literal["system", "user"] = "user"
    #: value to set. Required to add the variable, ignored to remove it.
    value: bool | int | str | list | None = None
    #: type of the value, to prepare it (path expansion, URL check...)
    value_type: Literal["bool", "path", "str", "url"] = "str"
    #: for a path, replace backslashs by slashs to use it in a QGIS .ini file
    qgis_ini_use: bool = False


class JobEnvironmentVariables(GenericJob):
    """Class to manage the environment variables of QGIS installation."""

    # inherited
    ID: str = "manage-env-vars"

    # custom
    OPTIONS = EnvironmentVariableOptions

    def __init__(self, options: list[dict]) -> None:
        """Instantiate the class.

        Args:
            options (list[dict]): list set in the ``with`` key of the scenario step,
                one item per environment variable to set or remove, see
                EnvironmentVariableOptions

        Raises:
            TypeError: if options is not a list
            JobOptionMissingError: if a variable to add has no value
        """
        super().__init__()
        if not isinstance(options, list):
            raise TypeError(
                f"Options of job {self.ID} must be a list, not {type(options)}."
            )

        self.options: list[EnvironmentVariableOptions] = [
            EnvironmentVariableOptions.from_dict(opt, job_id=self.ID) for opt in options
        ]
        for env_var in self.options:
            if env_var.action == "add" and env_var.value is None:
                raise JobOptionMissingError(job_id=self.ID, missing_option_name="value")

    def run(self) -> None:
        """Apply environment variables from dictionary to the system."""

        if opersys not in ("linux", "win32"):
            logger.error(f"This job does not support your operating system: {opersys}")
            return

        for env_var in self.options:
            if env_var.action == "add":
                try:
                    envvar_name = env_var.name
                    envvar_value = self.prepare_value(
                        value=env_var.value,
                        value_type=env_var.value_type,
                        qgis_ini_use=env_var.qgis_ini_use,
                    )
                    set_environment_variable(
                        envvar_name=envvar_name,
                        envvar_value=envvar_value,
                        scope=env_var.scope,
                    )
                    # Add to local environnement to be used in other QDT jobs
                    os.environ[envvar_name] = envvar_value
                except NameError:
                    logger.debug(f"Variable name '{env_var.name}' is not defined")
            elif env_var.action == "remove":
                try:
                    envvar_name = env_var.name
                    delete_environment_variable(
                        envvar_name=envvar_name,
                        scope=env_var.scope,
                    )
                    # Remove from local environnement so it won't be used in other QDT jobs
                    if envvar_name in os.environ:
                        del os.environ[envvar_name]
                except NameError:
                    logger.debug(f"Variable name '{env_var.name}' is not defined")

        # refresh environment to update variables
        refresh_environment()

        # log
        logger.debug(f"Job {self.ID} ran successfully.")

    # -- INTERNAL LOGIC ------------------------------------------------------
    def prepare_value(
        self,
        value: str,
        value_type: str | None = None,
        qgis_ini_use: bool = False,
    ) -> str:
        """Prepare value to be used in the environment variable.

        It performs some checks or operations depending on value type: user and
            variable expansion, check if URL is valid, etc.

        Args:
            value (str): value to prepare.
            value_type (str, optional): type of input value. Defaults to "str".
            qgis_ini_use (bool, optional): replace backslash by slash for `path` value_type. Defaults to False.

        Returns:
            str: prepared value.
        """

        if value_type == "url":
            if check_str_is_url(input_str=value, raise_error=False):
                logger.info(
                    f"{value} is a valid URL. Using it as environment variable value."
                )
            else:
                logger.warning(
                    f"{value} seems to be an invalid URL. It will be applied anyway."
                )

            return value.strip()
        elif value_type == "bool":
            # lowercase, understood by case-sensitive readers too (shell tests...)
            as_bool = str2bool(value if isinstance(value, bool) else str(value))
            if as_bool is None:
                logger.warning(
                    f"{value} is not a boolean value. It will be applied anyway."
                )
                return str(value).strip()
            return str(as_bool).lower()
        elif value_type == "str":
            return str(value).strip()
        elif value_type == "path":
            # test if value is a path
            if check_var_can_be_path(input_var=value, raise_error=False):
                value_as_path = Path(expanduser(expandvars(value)))  # noqa: PTH111
                if not check_path_exists(input_path=value_as_path, raise_error=False):
                    logger.warning(
                        f"{value} seems to be a valid path but does not exist (yet)."
                    )
                expanded_value = str(Path(value_as_path).resolve())
                if qgis_ini_use:
                    # Need to convert value to QGIS .ini supported value by replacing backslash by slash
                    expanded_value = expanded_value.replace("\\", "/")
                return expanded_value
            else:
                logger.debug(
                    f"Value {value} is not a valid path. The raw string will be used."
                )

        return str(value).strip()
