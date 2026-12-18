#! python3  # noqa: E265

"""Custom exceptions."""

# standard library
from collections.abc import Iterable
from pathlib import Path

# package
from qgis_deployment_toolbelt.utils.check_image_size import get_image_size


class QdtError(Exception):
    """Base class for QDT errors."""

    def __str__(self) -> str:
        """Return the human-readable message.

        Returns:
            str: the message attribute if set, the default representation if not.
        """
        return getattr(self, "message", None) or super().__str__()


class DomainControllerUnreachableError(QdtError):
    """When the domain controller can't be reached to retrieve user data."""

    def __init__(self, data_label: str):
        """Initialization method.

        Args:
            data_label (str): label of the user data which can't be retrieved
        """
        self.message = f"Domain controller unreachable to retrieve user {data_label}."
        super().__init__(self.message)


class InvalidScenarioError(QdtError, ValueError):
    """When a scenario file can't be parsed: YAML syntax or text encoding.

    Structure checks (required keys, steps...) are handled by
    ScenarioReader.validate_scenario().
    """

    def __init__(self, scenario_path: Path | str, reason: str):
        """Initialization method.

        Args:
            scenario_path (Path | str): path or name of the scenario
            reason (str): why the scenario can't be parsed
        """
        # a buffer has no path, only a name so do not resolve
        location = (
            scenario_path.resolve()
            if isinstance(scenario_path, Path)
            else scenario_path
        )
        self.message = f"Invalid scenario file '{location}': {reason}"
        super().__init__(self.message)


class JobOptionBadNameError(QdtError, KeyError):
    """When a job reveives an option which is not part of accepted ones."""

    def __init__(
        self, job_id: str, bad_option_name: str, expected_options_names: Iterable[str]
    ):
        """Initialization method.

        Args:
            job_id (str): job ID
            bad_option_name (str): name of bad option passed
            expected_options_names (Iterable[str]): list of accepted options
        """
        self.message = (
            f"Job: {job_id}. Option '{bad_option_name}' is not valid. "
            f"Valid options are: {','.join(expected_options_names)}"
        )

        super().__init__(self.message)


class JobOptionBadValueError(QdtError, ValueError):
    """When a job's option reveives a value which does not complies with condition."""

    def __init__(
        self,
        job_id: str,
        bad_option_name: str,
        bad_option_value: str,
        condition: str,
        accepted_values: Iterable[str] | None = None,
    ):
        """Initialization method.

        Args:
            job_id (str): job ID
            bad_option_name (str): name of bad option passed
            bad_option_type (str): type of bad option passed
            condition (str): condition
            accepted_values (Iterable[str] | None, optional): accepted types of values. Defaults to None.
        """
        self.message = (
            f"Job: {job_id}. Option '{bad_option_name}' 's value '{bad_option_value}' "
            f"does not comply with condition {condition}. "
            f"Accepted pattern: {','.join(accepted_values) if accepted_values else 'no defined'}"
        )

        super().__init__(self.message)


class JobOptionBadValueTypeError(QdtError, TypeError):
    """When a job reveives an option which is not of the expected type."""

    def __init__(
        self,
        job_id: str,
        bad_option_name: str,
        bad_option_value: str,
        expected_option_type: Iterable[str],
    ):
        """Initialization method.

        Args:
            job_id (str): job ID
            bad_option_name (str): name of bad option passed
            bad_option_value (str): value of bad option passed
            expected_option_type (Iterable[str]): accepted types of values
        """
        self.message = (
            f"Job: {job_id}. Option '{bad_option_name}' 's value '{bad_option_value}' "
            f"has an invalid type: {type(bad_option_value)}. "
            f"Valid type/s is/are: {expected_option_type}"
        )

        super().__init__(self.message)


class JobOptionMissingError(QdtError, KeyError):
    """When a required option of a job is not set."""

    def __init__(self, job_id: str, missing_option_name: str):
        """Initialization method.

        Args:
            job_id (str): job ID
            missing_option_name (str): name of the required option not set
        """
        self.message = (
            f"Job: {job_id}. Option '{missing_option_name}' is required but not set."
        )

        super().__init__(self.message)


class SplashScreenBadDimensionsError(QdtError):
    """When splash screen image does not comply with recommended dimensions."""

    def __init__(self, image_filepath: Path, profile_name: str | None = None):
        """Initialization method.

        Args:
            image_filepath (Path): path to the selected image to be set as splash screen
            profile_name (str, optional): name of profile. Defaults to None.
        """
        self.message = (
            f"Profile {profile_name} - {image_filepath.resolve()} dimensions "
            f"{get_image_size(image_filepath=image_filepath)} do not comply with the "
            "dimensions recommended by QGIS for splash screen: 600x300 (605x305 with "
            "tolerance margin)."
        )
        super().__init__(self.message)


class QgisInstallNotFoundError(QdtError):
    """When no QGIS installation are found."""

    def __init__(self):
        """Initialization method."""
        self.message = "No QGIS installation found."
        super().__init__(self.message)


class QgisCustomizationXmlError(QdtError, ValueError):
    """When an existing QGIS customization XML file can't be edited."""

    def __init__(self, xml_filepath: Path, reason: str):
        """Initialization method.

        Args:
            xml_filepath (Path): path to the QGISCUSTOMIZATION.xml file
            reason (str): why the file can't be edited
        """
        self.message = f"{xml_filepath}: {reason}"
        super().__init__(self.message)
