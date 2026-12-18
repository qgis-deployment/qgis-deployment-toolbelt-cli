#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_options
    # for specific
    python -m unittest tests.test_job_options.TestJobOptions.test_defaults_applied
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import unittest
import warnings
from typing import Literal

# 3rd party
from pydantic import Field, ValidationError

# package
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
    JobOptionMissingError,
)
from qgis_deployment_toolbelt.jobs.job_profiles_synchronizer import (
    JobProfilesSynchronizer,
)
from qgis_deployment_toolbelt.jobs.options import JobOptions


# #############################################################################
# ########## Classes ###############
# ##################################


class ItemOptionsFixture(JobOptions):
    """Options of a nested item."""

    label: str


class OptionsFixture(JobOptions):
    """Options covering the default values and errors cases."""

    mode: Literal["fast", "safe"] = "safe"
    threads: int = 5
    strict: bool = False
    scopes: list[str] = ["plugins_cache"]
    policy: Literal["trash", "delete"] | None = None
    items: list[ItemOptionsFixture] = []
    source: str


class OptionalOptionsFixture(JobOptions):
    """Options all having a default value."""

    mode: Literal["fast", "safe"] = "safe"
    threads: int = 5


class DeprecatedItemOptionsFixture(JobOptions):
    """Options of a nested item, with a deprecated option."""

    label: str
    old_label: str | None = Field(default=None, deprecated="Use 'label' instead.")


class DeprecatedOptionsFixture(JobOptions):
    """Options with deprecated options and values."""

    mode: Literal["fast", "safe", "legacy"] = "safe"
    flag: bool = Field(default=False, deprecated=True)
    tags: list[str] = []
    items: list[DeprecatedItemOptionsFixture] = []

    DEPRECATED_VALUES = {
        "mode": {"legacy": "Use 'safe' instead."},
        "tags": {"old": "Not used anymore."},
    }


class TestJobOptions(unittest.TestCase):
    """Test the base model of jobs options."""

    def test_defaults_applied(self):
        """Options not set get their default value, set ones are kept."""
        options = OptionsFixture.from_dict(
            {"source": "here", "threads": 2}, job_id="test"
        )

        self.assertEqual(options.source, "here")
        self.assertEqual(options.threads, 2)
        self.assertEqual(options.mode, "safe")
        self.assertIs(options.strict, False)
        self.assertEqual(options.scopes, ["plugins_cache"])
        self.assertIsNone(options.policy)

    def test_mutable_default_not_shared(self):
        """Each instance gets its own copy of a mutable default value."""
        first = OptionsFixture.from_dict({"source": "here"}, job_id="test")
        second = OptionsFixture.from_dict({"source": "here"}, job_id="test")

        first.scopes.append("plugins_installed")

        self.assertEqual(second.scopes, ["plugins_cache"])

    def test_nested_options(self):
        """Nested options are validated as models."""
        options = OptionsFixture.from_dict(
            {"source": "here", "items": [{"label": "QGIS"}]}, job_id="test"
        )

        self.assertEqual(options.items[0].label, "QGIS")

    def test_read_only(self):
        """Validated options can't be modified."""
        options = OptionsFixture.from_dict({"source": "here"}, job_id="test")

        with self.assertRaises(ValidationError):
            options.mode = "fast"

    def test_invalid_options(self):
        """Invalid options raise the matching QDT errors, naming the job and the
        option."""
        cases = (
            ({"source": "here", "unknown": 1}, JobOptionBadNameError, "unknown"),
            ({}, JobOptionMissingError, "source"),
            ({"source": 1}, JobOptionBadValueTypeError, "source"),
            # strict mode: no conversion from string
            ({"source": "here", "threads": "5"}, JobOptionBadValueTypeError, "threads"),
            ({"source": "here", "strict": "yes"}, JobOptionBadValueTypeError, "strict"),
            ({"source": "here", "mode": "slow"}, JobOptionBadValueError, "mode"),
            ({"source": "here", "policy": "keep"}, JobOptionBadValueError, "policy"),
            ({"source": "here", "items": [{}]}, JobOptionMissingError, "items.0.label"),
        )
        for raw_options, expected_error, option_name in cases:
            with (
                self.subTest(options=raw_options),
                self.assertRaises(expected_error) as ctx,
            ):
                OptionsFixture.from_dict(raw_options, job_id="test-job")
            self.assertIn("test-job", str(ctx.exception))
            self.assertIn(f"'{option_name}'", str(ctx.exception))

    def test_bad_value_lists_accepted_values(self):
        """The error on a closed set of values lists the accepted ones."""
        with self.assertRaises(JobOptionBadValueError) as ctx:
            OptionsFixture.from_dict({"source": "here", "mode": "slow"}, job_id="test")

        self.assertIn("fast,safe", str(ctx.exception))

    def test_options_none(self):
        """None options (step without 'with' key) are handled as no options set:
        default values are applied, required options are reported missing."""
        options = OptionalOptionsFixture.from_dict(None, job_id="test")
        self.assertEqual(options.mode, "safe")
        self.assertEqual(options.threads, 5)

        with self.assertRaises(JobOptionMissingError) as ctx:
            OptionsFixture.from_dict(None, job_id="test-job")
        self.assertIn("'source'", str(ctx.exception))

    def test_options_not_a_mapping(self):
        """Options must be a mapping (or None)."""
        for raw_options in (["source"], "source"):
            with self.subTest(options=raw_options), self.assertRaises(TypeError):
                OptionsFixture.from_dict(raw_options, job_id="test")


class TestJobOptionsDeprecations(unittest.TestCase):
    """Test the warnings on deprecated options and values."""

    LOGGER = "qgis_deployment_toolbelt.jobs.options"

    def test_deprecated_option_set(self):
        """A deprecated option set by the user is accepted, with a warning naming the
        job, the option and the deprecation message."""
        with (
            warnings.catch_warnings(),
            self.assertLogs(self.LOGGER, level="WARNING") as logs,
        ):
            # reading the options must not emit any Python DeprecationWarning
            warnings.simplefilter("error")
            DeprecatedOptionsFixture.from_dict(
                {"flag": True, "items": [{"label": "a", "old_label": "b"}]},
                job_id="test-job",
            )

        self.assertEqual(len(logs.output), 2)
        self.assertIn("test-job", logs.output[0])
        self.assertIn("option 'flag' is deprecated", logs.output[0])
        self.assertTrue(logs.output[0].endswith("future version."))
        self.assertIn("option 'items.0.old_label' is deprecated", logs.output[1])
        self.assertIn("Use 'label' instead.", logs.output[1])

    def test_deprecated_value_set(self):
        """A deprecated value set by the user is accepted, with a warning naming the
        job, the value, the option and the deprecation message."""
        with self.assertLogs(self.LOGGER, level="WARNING") as logs:
            options = DeprecatedOptionsFixture.from_dict(
                {"mode": "legacy"}, job_id="test-job"
            )

        self.assertEqual(options.mode, "legacy")
        self.assertEqual(len(logs.output), 1)
        self.assertIn("test-job", logs.output[0])
        self.assertIn("value 'legacy' of option 'mode' is deprecated", logs.output[0])
        self.assertIn("Use 'safe' instead.", logs.output[0])

    def test_no_warning(self):
        """No warning without deprecated option nor value set, including for an
        unhashable value."""
        for raw_options in (
            None,
            {"mode": "fast", "tags": ["old"], "items": [{"label": "a"}]},
        ):
            with (
                self.subTest(options=raw_options),
                self.assertNoLogs(self.LOGGER),
            ):
                DeprecatedOptionsFixture.from_dict(raw_options, job_id="test")

    def test_deprecated_values_unknown_option(self):
        """Deprecated values must be declared on existing options."""
        with self.assertRaises(TypeError) as ctx:

            class BadOptions(JobOptions):
                mode: str = "safe"

                DEPRECATED_VALUES = {"unknown": {"value": "message"}}

        self.assertIn("unknown", str(ctx.exception))


class TestJobProfilesSynchronizerOptions(unittest.TestCase):
    """Test the options of the first job migrated to JobOptions."""

    def test_sync_mode_default(self):
        """Without sync_mode, the documented default is used."""
        job = JobProfilesSynchronizer(options={})

        self.assertEqual(job.options.sync_mode, "only_missing")

    def test_without_options(self):
        """A step without 'with' key gives None options: defaults are used."""
        job = JobProfilesSynchronizer(options=None)

        self.assertEqual(job.options.sync_mode, "only_missing")
        self.assertEqual(job.options.qdt_watermark, "none")

    def test_sync_mode_set(self):
        """A valid sync_mode is kept, an invalid one is rejected."""
        job = JobProfilesSynchronizer(options={"sync_mode": "overwrite"})
        self.assertEqual(job.options.sync_mode, "overwrite")

        with self.assertRaises(JobOptionBadValueError):
            JobProfilesSynchronizer(options={"sync_mode": "always"})


# ############################################################################
# ####### Stand-alone run ########
# ################################
if __name__ == "__main__":
    unittest.main()
