#! python3  # noqa E265

"""Usage from the repo root folder:

.. code-block:: python

    # for whole test
    python -m unittest tests.test_job_environment_variables
    # for specific
    python -m unittest tests.test_job_environment_variables
        .TestJobEnvironmentVariables.test_environment_variables_set
"""

# #############################################################################
# ########## Libraries #############
# ##################################
# Standard library
import unittest
from os import environ
from os.path import expanduser, expandvars
from pathlib import Path
from sys import platform as opersys
from unittest.mock import patch

# package
from qgis_deployment_toolbelt.exceptions import (
    JobOptionBadNameError,
    JobOptionBadValueError,
    JobOptionBadValueTypeError,
    JobOptionMissingError,
)
from qgis_deployment_toolbelt.jobs.job_environment_variables import (
    JobEnvironmentVariables,
)
from qgis_deployment_toolbelt.utils.os_router import get_environment_variable
from qgis_deployment_toolbelt.utils.str2bool import str2bool


# #############################################################################
# ########## Classes ###############
# ##################################


class TestJobEnvironmentVariables(unittest.TestCase):
    """Test module."""

    # -- Standard methods --------------------------------------------------------
    @classmethod
    def setUpClass(cls):
        """Executed when module is loaded before any test."""
        cls.good_scenario_files = sorted(
            Path("tests/fixtures/").glob("scenarios/good_*.y*ml")
        )

    # standard methods
    def setUp(self):
        """Fixtures prepared before each test."""
        pass

    def tearDown(self):
        """Executed after each test."""
        pass

    # -- OPTIONS -------------------------------------------------------
    def test_options_defaults(self):
        """Only the required options are set: the documented defaults apply."""
        job = JobEnvironmentVariables(
            [{"action": "add", "name": "QDT_TEST", "value": "v"}]
        )
        env_var = job.options[0]
        self.assertEqual(env_var.scope, "user")
        self.assertEqual(env_var.value_type, "str")
        self.assertFalse(env_var.qgis_ini_use)

    def test_options_set(self):
        """Valid options are kept as set, one item per variable."""
        job = JobEnvironmentVariables(
            [
                {
                    "action": "add",
                    "name": "QDT_TEST_PATH",
                    "scope": "system",
                    "value": "~/qgis",
                    "value_type": "path",
                    "qgis_ini_use": True,
                },
                # no value needed to remove a variable
                {"action": "remove", "name": "QDT_TEST_OLD"},
            ]
        )
        self.assertEqual(len(job.options), 2)
        self.assertEqual(job.options[0].scope, "system")
        self.assertEqual(job.options[0].value_type, "path")
        self.assertTrue(job.options[0].qgis_ini_use)
        self.assertEqual(job.options[1].action, "remove")
        self.assertIsNone(job.options[1].value)

    def test_options_value_types(self):
        """The value can be a bool, an int, a str or a list."""
        for value in (True, 1, "v", ["a", "b"]):
            with self.subTest(value=value):
                job = JobEnvironmentVariables(
                    [{"action": "add", "name": "QDT_TEST", "value": value}]
                )
                self.assertEqual(job.options[0].value, value)

    def test_options_invalid(self):
        """Invalid options raise the matching QDT errors."""
        cases = (
            # the with key is a list of variables
            (None, TypeError),
            ({}, TypeError),
            ({"action": "add", "name": "QDT_TEST", "value": "v"}, TypeError),
            ([{"action": "add", "value": "v"}], JobOptionMissingError),
            ([{"name": "QDT_TEST", "value": "v"}], JobOptionMissingError),
            ([{"action": "add", "name": "", "value": "v"}], JobOptionBadValueError),
            (
                [{"action": "add", "name": "QDT=TEST", "value": "v"}],
                JobOptionBadValueError,
            ),
            # a value is required to add a variable
            ([{"action": "add", "name": "QDT_TEST"}], JobOptionMissingError),
            (
                [{"name": "QDT_TEST", "action": "add", "value": None}],
                JobOptionMissingError,
            ),
            (
                [{"action": "add", "name": "QDT_TEST", "value": 1.5}],
                JobOptionBadValueTypeError,
            ),
            (
                [{"action": "add", "name": "QDT_TEST", "value": {"a": 1}}],
                JobOptionBadValueTypeError,
            ),
            (
                [{"name": "QDT_TEST", "value": "v", "action": "set"}],
                JobOptionBadValueError,
            ),
            (
                [{"action": "add", "name": "QDT_TEST", "value": "v", "scope": "all"}],
                JobOptionBadValueError,
            ),
            (
                [
                    {
                        "action": "add",
                        "name": "QDT_TEST",
                        "value": "v",
                        "value_type": "int",
                    }
                ],
                JobOptionBadValueError,
            ),
            (
                [
                    {
                        "action": "add",
                        "name": "QDT_TEST",
                        "value": "v",
                        "qgis_ini_use": "true",
                    }
                ],
                JobOptionBadValueTypeError,
            ),
            (
                [{"action": "add", "name": "QDT_TEST", "value": "v", "unknown": 1}],
                JobOptionBadNameError,
            ),
            # one invalid variable invalidates the whole list
            (
                [
                    {"action": "add", "name": "QDT_TEST", "value": "v"},
                    {"action": "add", "name": "QDT_TEST_2"},
                ],
                JobOptionMissingError,
            ),
        )
        for raw_options, expected_error in cases:
            with self.subTest(options=raw_options), self.assertRaises(expected_error):
                JobEnvironmentVariables(raw_options)

    def test_run_applies_default_scope(self):
        """Without scope, the variable is added at user level."""
        module = "qgis_deployment_toolbelt.jobs.job_environment_variables"
        job = JobEnvironmentVariables(
            [{"action": "add", "name": "QDT_TEST_DEFAULTS", "value": "v"}]
        )
        self.addCleanup(environ.pop, "QDT_TEST_DEFAULTS", None)
        with (
            patch(f"{module}.opersys", "linux"),
            patch(f"{module}.set_environment_variable") as mock_set,
            patch(f"{module}.refresh_environment"),
        ):
            job.run()

        mock_set.assert_called_once_with(
            envvar_name="QDT_TEST_DEFAULTS", envvar_value="v", scope="user"
        )
        self.assertEqual(environ["QDT_TEST_DEFAULTS"], "v")

    # -- TESTS ---------------------------------------------------------
    @unittest.skipIf(opersys == "darwin", f"Not supported operating system: {opersys}.")
    def test_environment_variables_set_unset(self):
        """Test YAML loader"""
        fake_env_vars = [
            {
                "action": "add",
                "name": "QDT_TEST_ENV_VAR",
                "scope": "user",
                "value": "this is a custom value",
            },
            {
                "action": "add",
                "name": "QDT_TEST_URL_API_PLUGIN",
                "scope": "user",
                "value": "http://api.intra.net",
                "value_type": "url",
            },
            {
                "action": "add",
                "name": "QDT_TEST_FAKE_ENV_VAR_BOOL",
                "scope": "user",
                "value": True,
                "value_type": "bool",
            },
            {
                "action": "add",
                "name": "QDT_TEST_FAKE_ENV_VAR_PATH",
                "scope": "user",
                "value": "~/scripts/qgis_startup.py",
                "value_type": "path",
            },
        ]
        job_env_vars = JobEnvironmentVariables(fake_env_vars)
        job_env_vars.run()

        # check if environment variables have been set
        if opersys == "win32":
            self.assertTrue(
                str2bool(
                    get_environment_variable("QDT_TEST_FAKE_ENV_VAR_BOOL", "user")
                ),
                True,
            )
            self.assertEqual(
                get_environment_variable("QDT_TEST_FAKE_ENV_VAR_PATH"),
                str(Path("~/scripts/qgis_startup.py").expanduser().resolve()),
            )
            self.assertEqual(
                get_environment_variable("QDT_TEST_URL_API_PLUGIN"),
                "http://api.intra.net",
            )
            self.assertEqual(
                get_environment_variable("QDT_TEST_ENV_VAR"),
                "this is a custom value",
            )

            # clean up
            fake_env_vars = [
                {
                    "name": "QDT_TEST_ENV_VAR",
                    "scope": "user",
                    "action": "remove",
                },
                {
                    "name": "QDT_TEST_URL_API_PLUGIN",
                    "scope": "user",
                    "action": "remove",
                },
                {
                    "name": "QDT_TEST_FAKE_ENV_VAR_BOOL",
                    "scope": "user",
                    "action": "remove",
                },
                {
                    "name": "QDT_TEST_FAKE_ENV_VAR_PATH",
                    "scope": "user",
                    "action": "remove",
                },
            ]
            job_env_vars = JobEnvironmentVariables(fake_env_vars)
            job_env_vars.run()

            self.assertIsNone(
                get_environment_variable("QDT_TEST_FAKE_ENV_VAR_BOOL", "user")
            )
            self.assertIsNone(
                get_environment_variable("QDT_TEST_FAKE_ENV_VAR_PATH"),
            )
        elif opersys == "linux":
            self.assertTrue(
                str2bool(
                    get_environment_variable("QDT_TEST_FAKE_ENV_VAR_BOOL", "user")
                ),
                True,
            )
            self.assertEqual(
                get_environment_variable("QDT_TEST_FAKE_ENV_VAR_PATH"),
                str(Path("~/scripts/qgis_startup.py").expanduser().resolve()),
            )
            self.assertEqual(
                get_environment_variable("QDT_TEST_URL_API_PLUGIN"),
                "http://api.intra.net",
            )
            self.assertEqual(
                get_environment_variable("QDT_TEST_ENV_VAR"),
                "this is a custom value",
            )

            # clean up
            fake_env_vars = [
                {
                    "name": "QDT_TEST_ENV_VAR",
                    "scope": "user",
                    "action": "remove",
                },
                {
                    "name": "QDT_TEST_URL_API_PLUGIN",
                    "scope": "user",
                    "action": "remove",
                },
                {
                    "name": "QDT_TEST_FAKE_ENV_VAR_BOOL",
                    "scope": "user",
                    "action": "remove",
                },
                {
                    "name": "QDT_TEST_FAKE_ENV_VAR_PATH",
                    "scope": "user",
                    "action": "remove",
                },
            ]
            job_env_vars = JobEnvironmentVariables(fake_env_vars)
            job_env_vars.run()

            self.assertIsNone(
                get_environment_variable("QDT_TEST_FAKE_ENV_VAR_BOOL", "user")
            )
            self.assertIsNone(
                get_environment_variable("QDT_TEST_FAKE_ENV_VAR_PATH"),
            )

    def test_prepare_value_bool(self):
        """Boolean values are written in lowercase, whatever their input form; other
        values are kept as is."""
        job_env_vars = JobEnvironmentVariables([])
        cases = (
            (True, "true"),
            (False, "false"),
            ("True", "true"),
            ("FALSE", "false"),
            (" yes ", "true"),
            (1, "true"),
            (0, "false"),
            ("maybe", "maybe"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(
                    job_env_vars.prepare_value(value=value, value_type="bool"),
                    expected,
                )

    def test_prepare_value(self):
        """Test prepare_value method"""
        job_env_vars = JobEnvironmentVariables([])
        value_test = f"tests/{Path(__file__).name}"
        self.assertEqual(
            job_env_vars.prepare_value(value=value_test, value_type="path"),
            str(Path().resolve() / value_test),
        )
        value_test = "imaginary/path"
        if opersys == "win32":
            self.assertEqual(
                job_env_vars.prepare_value(value=value_test, value_type="path"),
                str(Path().resolve() / value_test),
            )
            self.assertEqual(
                job_env_vars.prepare_value(value=[], value_type="str"),
                "[]",
            )
        else:
            self.assertEqual(
                job_env_vars.prepare_value(value=value_test, value_type="path"),
                str(Path().resolve() / value_test),
            )
            self.assertEqual(
                job_env_vars.prepare_value(value=[]),
                "[]",
            )

        value_test = "%HOME%/ressources_qdt"

        self.assertEqual(
            job_env_vars.prepare_value(
                value=value_test, value_type="path", qgis_ini_use=False
            ),
            str(Path(expanduser(expandvars(value_test))).resolve()),
        )

        self.assertEqual(
            job_env_vars.prepare_value(
                value=value_test, value_type="path", qgis_ini_use=True
            ),
            str(Path(expanduser(expandvars(value_test))).resolve()).replace("\\", "/"),
        )
