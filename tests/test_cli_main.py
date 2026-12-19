#! python3  # noqa: E265

"""
Test CLI's main command.

Author: Julien Moura (Oslandia)
"""

# #############################################################################
# ########## Libraries #############
# ##################################

# Standard library
import json
import tempfile
import time
import warnings
from os import environ, getenv
from pathlib import Path

# 3rd party
import pytest

# project
from qgis_deployment_toolbelt import __about__, cli
from qgis_deployment_toolbelt.profiles.qdt_profile import QdtProfile


# #############################################################################
# ######## Globals #################
# ##################################

# plugins referenced in profiles are downloaded from a local server
# instead of the official repository (plugins.qgis.org)
pytestmark = pytest.mark.usefixtures("qgis_plugins_repository")

sample_scenario_good: Path = Path(
    "tests/fixtures/scenarios/good_scenario_sample.qdt.yml"
)
sample_scenario_good_with_unexisting_jobs: Path = Path(
    "tests/fixtures/scenarios/good_scenario_with_unexisting_jobs.qdt.yml"
)
sample_scenario_good_splash_removal: Path = Path(
    "tests/fixtures/scenarios/good_scenario_splash_screen_remove.qdt.yml"
)

sample_scenario_false: Path = Path(
    "tests/fixtures/scenarios/false_scenario_sample.qdt.yml"
)
sample_scenario_imaginary: Path = Path(
    "tests/fixtures/scenarios/imaginary_scenario_sample.qdt.yml"
)

good_scenarios = [
    ["deploy", f"--scenario={scenario_path.resolve()}"]
    for scenario_path in Path("tests/fixtures/scenarios/").glob("good_*.qdt.yml")
]

# #############################################################################
# ######## Classes #################
# ##################################


@pytest.mark.parametrize("option", ("-h", "--help"))
def test_cli_help(capsys, option):
    """Test CLI help."""
    with pytest.raises(SystemExit):
        cli.main([option])

    out, err = capsys.readouterr()

    assert (
        f"{__about__.__title__} {__about__.__version__} - {__about__.__summary__}"
        in out
    )
    assert err == ""


@pytest.mark.parametrize("option", (["--version"]))
def test_cli_version(capsys, option):
    """Test CLI version."""
    with pytest.raises(SystemExit):
        cli.main([option])

    out, err = capsys.readouterr()

    assert f"{__about__.__version__}\n" == out

    assert err == ""


@pytest.fixture(autouse=True)
def remove_created_shortcuts(monkeypatch, tmp_path):
    """Keep track of the shortcuts created by the scenarios in a dedicated manifest, to
    remove them after each test."""
    manifest_path = tmp_path.joinpath("shortcuts.json")
    monkeypatch.setenv("QDT_SHORTCUTS_MANIFEST_PATH", str(manifest_path))

    yield

    if manifest_path.is_file():
        for shortcut in json.loads(manifest_path.read_text(encoding="UTF-8")):
            _remove_shortcut(Path(shortcut))


def _remove_shortcut(shortcut: Path, attempts: int = 5, delay: float = 0.5) -> None:
    """Remove a shortcut created by a test. On Windows, the Explorer or an antivirus
    may lock a shortcut just created on the desktop for a moment: retry, then only
    warn, since a leftover shortcut doesn't make the test fail."""
    for attempt in range(attempts):
        try:
            shortcut.unlink(missing_ok=True)
            return
        except PermissionError as err:
            if attempt == attempts - 1:
                warnings.warn(
                    f"Shortcut created by the test not removed: {shortcut}. {err}",
                    stacklevel=2,
                )
                return
            time.sleep(delay)


@pytest.mark.parametrize("option", good_scenarios)
def test_main_run(capsys, option):
    """Test main cli command"""

    with tempfile.TemporaryDirectory(
        prefix="QDT_test_cli_run_",
        ignore_cleanup_errors=True,
    ) as tmpdirname:
        # customize QDT working folder and profiles destination folder
        tmp_dir = Path(tmpdirname).joinpath(f"scenario_{good_scenarios.index(option)}")
        qdt_working_folder = Path(tmpdirname).joinpath("qdt_working_folder")
        environ["QDT_LOCAL_WORK_DIR"] = f"{qdt_working_folder.resolve()}"
        environ["QGIS_CUSTOM_CONFIG_PATH"] = f"{tmp_dir.resolve()}"
        environ["QDT_LOGS_DELAY_FILE_CREATION"] = "False"

        assert getenv("QGIS_CUSTOM_CONFIG_PATH") is not None

        with pytest.raises(SystemExit):
            cli.main(option)

        _, err = capsys.readouterr()
        assert err == ""

        # checks
        created_profiles = [
            QdtProfile.from_json(profile_json_path=f, profile_folder=f.parent)
            for f in tmp_dir.glob("**/profile.json")
        ]

        assert Path(getenv("QGIS_CUSTOM_CONFIG_PATH")).is_dir()
        assert len(created_profiles) > 0

        assert any(Path(qdt_working_folder / "logs").glob("*.log"))

    # clean up environment vars
    environ.pop("QGIS_CUSTOM_CONFIG_PATH")
    environ.pop("QDT_LOGS_DELAY_FILE_CREATION")


def test_main_run_no_log_file(capsys):
    """Test main cli command without log file"""

    with tempfile.TemporaryDirectory(
        prefix="QDT_test_cli_run_no_log_file_",
        ignore_cleanup_errors=True,
    ) as tmpdirname:
        # customize QDT working folder and profiles destination folder
        tmp_dir = Path(tmpdirname)
        qdt_working_folder = Path(tmpdirname).joinpath("qdt_working_folder")
        environ["QDT_LOCAL_WORK_DIR"] = f"{qdt_working_folder.resolve()}"
        environ["QGIS_CUSTOM_CONFIG_PATH"] = f"{tmp_dir.resolve()}"

        assert getenv("QGIS_CUSTOM_CONFIG_PATH") is not None

        with pytest.raises(SystemExit):
            cli.main(
                [
                    "--no-logfile",
                    "deploy",
                    f"--scenario={sample_scenario_good.resolve()}",
                ]
            )

        _, err = capsys.readouterr()
        assert err == ""

        # checks
        created_profiles = [
            QdtProfile.from_json(profile_json_path=f, profile_folder=f.parent)
            for f in tmp_dir.glob("**/profile.json")
        ]

        assert Path(getenv("QGIS_CUSTOM_CONFIG_PATH")).is_dir()
        assert len(created_profiles) > 0

        assert not any(Path(qdt_working_folder / "logs").glob("*.log"))

    # clean up environment vars
    environ.pop("QGIS_CUSTOM_CONFIG_PATH")


def test_main_run_log_filename(capsys):
    """Test main cli command with log filename definition"""

    with tempfile.TemporaryDirectory(
        prefix="QDT_test_cli_run_log_filename_",
        ignore_cleanup_errors=True,
    ) as tmpdirname:
        # customize QDT working folder and profiles destination folder
        tmp_dir = Path(tmpdirname)
        qdt_working_folder = Path(tmpdirname).joinpath("qdt_working_folder")
        environ["QDT_LOCAL_WORK_DIR"] = f"{qdt_working_folder.resolve()}"
        environ["QGIS_CUSTOM_CONFIG_PATH"] = f"{tmp_dir.resolve()}"
        environ["QDT_LOGS_DELAY_FILE_CREATION"] = "False"

        assert getenv("QGIS_CUSTOM_CONFIG_PATH") is not None

        with pytest.raises(SystemExit):
            cli.main(
                [
                    "deploy",
                    "--logs-filename=custom_qdt_logfile.log",
                    f"--scenario={sample_scenario_good.resolve()}",
                    "-vv",
                ]
            )

        _, err = capsys.readouterr()
        assert err == ""

        # checks
        created_profiles = [
            QdtProfile.from_json(profile_json_path=f, profile_folder=f.parent)
            for f in tmp_dir.glob("**/profile.json")
        ]

        assert Path(getenv("QGIS_CUSTOM_CONFIG_PATH")).is_dir()
        assert len(created_profiles) > 0

        assert Path(qdt_working_folder / "logs" / "custom_qdt_logfile.log").exists()

    # clean up environment vars
    environ.pop("QGIS_CUSTOM_CONFIG_PATH")
    environ.pop("QDT_LOGS_DELAY_FILE_CREATION")


def test_main_run_as_admin(capsys):
    """Test main cli command on scenario requiring admin rights"""
    with pytest.raises(SystemExit):
        cli.main(
            [
                "deploy",
                f"--scenario={Path('tests/fixtures/scenarios/scenario_sample_as_admin.qdt.yml').resolve()}",
            ]
        )

    _, err = capsys.readouterr()
    assert err == ""


def test_main_run_unexising_jobs(capsys):
    """Test main cli command"""
    with pytest.raises(SystemExit):
        cli.main(
            [
                "deploy",
                f"--scenario={str(sample_scenario_good_with_unexisting_jobs.resolve())}",
            ]
        )

    _, err = capsys.readouterr()
    assert err == ""


def test_main_run_failed(caplog):
    """Test that an error escaping a command ends with a clean exit, and that its
    traceback is logged (so it reaches the log file)."""
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["deploy", f"--scenario={str(sample_scenario_false.resolve())}"])

    # exit message is the error message, not a raw traceback
    assert "doesn't exist" in str(exc_info.value.code)
    assert any(
        record.levelname == "ERROR"
        and record.exc_info is not None
        and isinstance(record.exc_info[1], FileNotFoundError)
        for record in caplog.records
    )


def test_main_run_removing_splash(capsys):
    """Test main cli command"""
    with tempfile.TemporaryDirectory(
        prefix="qdt_test_cli_main_", ignore_cleanup_errors=True
    ) as tmpdirname:
        environ["QGIS_CUSTOM_CONFIG_PATH"] = tmpdirname
        with pytest.raises(SystemExit):
            cli.main(
                [
                    "deploy",
                    f"--scenario={sample_scenario_good_splash_removal.resolve()}",
                ]
            )

        _, err = capsys.readouterr()
        assert err == ""
