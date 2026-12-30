import os

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.environment import get_bool_environment, load_project_environment


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1", True),
        ("true", True),
        ("TRUE", True),
        ("yes", True),
        ("on", True),
        ("0", False),
        ("false", False),
        ("FALSE", False),
        ("no", False),
        ("off", False),
    ],
)
def test_boolean_environment_accepts_common_spellings(monkeypatch, value, expected):
    monkeypatch.setenv("HRIS_TEST_BOOLEAN", value)

    assert get_bool_environment("HRIS_TEST_BOOLEAN", default=not expected) is expected


def test_boolean_environment_rejects_unknown_values(monkeypatch):
    monkeypatch.setenv("HRIS_TEST_BOOLEAN", "sometimes")

    with pytest.raises(ImproperlyConfigured, match="HRIS_TEST_BOOLEAN"):
        get_bool_environment("HRIS_TEST_BOOLEAN", default=False)


def test_project_environment_loads_from_given_root_independent_of_cwd(
    tmp_path,
    monkeypatch,
):
    project_root = tmp_path / "project"
    unrelated_directory = tmp_path / "elsewhere"
    project_root.mkdir()
    unrelated_directory.mkdir()
    (project_root / ".env").write_text(
        "HRIS_DOTENV_TEST=loaded-from-project-root\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("HRIS_DOTENV_TEST", raising=False)
    monkeypatch.chdir(unrelated_directory)

    load_project_environment(project_root)

    assert os.environ["HRIS_DOTENV_TEST"] == "loaded-from-project-root"


def test_existing_process_environment_takes_precedence(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "HRIS_DOTENV_PRECEDENCE=dotenv-value\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HRIS_DOTENV_PRECEDENCE", "process-value")

    load_project_environment(tmp_path)

    assert os.environ["HRIS_DOTENV_PRECEDENCE"] == "process-value"
