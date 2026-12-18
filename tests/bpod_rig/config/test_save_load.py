from pathlib import Path
from typing import TypedDict

import pytest
from pydantic import ValidationError

from bpod_rig import config, defaults
from bpod_rig.config.bpod_paths import BpodPaths
from bpod_rig.config.system_settings import (
    SystemSettings,
    load_system_configuration,
)

JSON_STRING = '{"first_key":{"second_key": "1234"}}'


class TempConfigDict(TypedDict):
    system_settings: SystemSettings
    full_file_path: Path
    bpod_dir: Path


@pytest.fixture
def temp_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TempConfigDict:
    """
    A pytest fixture that sets up a temporary directory structure and
    configuration objects for testing.
    """
    fake_system_dir = tmp_path / "system"
    fake_system_dir.mkdir()
    full_file_path = fake_system_dir.joinpath("config.json")
    monkeypatch.setattr(defaults, "SYSTEM_CONFIG_FILE", full_file_path)
    # The config dir is now saved based on the location of the venv, monkeypatch so we
    # do not mess with that directory
    bpod_dir = tmp_path / "Bpod"
    bpod_dir.mkdir()
    sp = BpodPaths.create(base_dir=bpod_dir)
    ss = SystemSettings.create(paths=sp)

    return TempConfigDict(
        system_settings=ss,
        full_file_path=full_file_path,
        bpod_dir=bpod_dir,
    )


class TestSave:
    def test_save(self, temp_config: TempConfigDict) -> None:
        """Tests that the configuration is saved to the default path correctly."""
        save_path = temp_config["system_settings"].save_system_configuration()
        full_file_path = temp_config["full_file_path"]

        assert save_path == full_file_path
        assert full_file_path.exists()

        with full_file_path.open() as fs:
            assert fs.read() == temp_config["system_settings"].model_dump_json(indent=2)

    def test_save_path_override(self, temp_config: TempConfigDict) -> None:
        """Tests that the configuration can be saved to a non-default directory."""
        save_dir = temp_config["system_settings"].paths.base_dir

        save_path = temp_config["system_settings"].save_system_configuration(
            save_dir_override=save_dir
        )

        alt_file_path = save_dir.joinpath("config.json")

        assert save_path == alt_file_path
        assert alt_file_path.exists()

        with alt_file_path.open() as fs:
            assert fs.read() == temp_config["system_settings"].model_dump_json(indent=2)

    def test_invalid_default_path(
        self, monkeypatch: pytest.MonkeyPatch, temp_config: TempConfigDict
    ) -> None:
        """Tests that saving errors if the default directory does not exist."""
        monkeypatch.setattr(
            defaults,
            "SYSTEM_CONFIG_FILE",
            Path("this_file_does_not_exist") / "config.json",
        )
        with pytest.raises(FileNotFoundError):
            _ = temp_config["system_settings"].save_system_configuration()

    def test_invalid_override_path(self, temp_config: TempConfigDict) -> None:
        """Tests that saving errors if the override directory does not exist."""
        invalid_dir = Path("InvalidDir")
        with pytest.raises(FileNotFoundError):
            _ = temp_config["system_settings"].save_system_configuration(
                save_dir_override=invalid_dir
            )

    def test_save_updates_modification_time(self, temp_config: TempConfigDict) -> None:
        """Tests that saving updates modified_datetime on settings and paths."""
        settings = temp_config["system_settings"]
        assert settings.metadata.modified_datetime is None
        assert settings.paths.metadata.modified_datetime is None

        _ = settings.save_system_configuration()

        assert settings.metadata.modified_datetime is not None
        assert settings.paths.metadata.modified_datetime is not None


@pytest.fixture
def write_config(temp_config: TempConfigDict):
    with temp_config["full_file_path"].open("w") as fs:
        fs.write(temp_config["system_settings"].model_dump_json(indent=2))

    with temp_config["full_file_path"].with_stem("config_bad").open("w") as fs:
        fs.write(temp_config["system_settings"].model_dump_json(indent=2)[:-1])

    with temp_config["full_file_path"].with_stem("config_bad_schema").open("w") as fs:
        fs.write(JSON_STRING)


@pytest.mark.usefixtures("write_config")
class TestLoad:
    def test_load(self, temp_config: TempConfigDict) -> None:
        """Tests that a valid configuration file can be loaded
        into a SystemSettings object.
        """
        loaded_system_settings = load_system_configuration(
            temp_config["full_file_path"]
        )
        assert loaded_system_settings == temp_config["system_settings"]

    def test_bad_json(self, temp_config: TempConfigDict) -> None:
        """Tests that loading errors when the file contains invalid JSON."""
        with pytest.raises(ValueError):
            _ = load_system_configuration(
                temp_config["full_file_path"].with_stem("config_bad")
            )

    def test_invalid_schema(self, temp_config: TempConfigDict) -> None:
        """
        Tests that loading raises ValidationError when the JSON does not match
        the pydantic model schema.
        """
        with pytest.raises(ValidationError):
            _ = load_system_configuration(
                temp_config["full_file_path"].with_stem("config_bad_schema")
            )

    def test_missing_file(self, temp_config: TempConfigDict) -> None:
        """Tests that loading errors when the configuration file does not exist."""
        with pytest.raises(FileNotFoundError):
            _ = load_system_configuration(
                temp_config["full_file_path"].with_stem("nonexistent")
            )


class TestGetSettings:
    def test_get_settings_loads_config(self, temp_config: TempConfigDict) -> None:
        """Tests that get_settings loads from defaults.SYSTEM_CONFIG_FILE."""
        _ = temp_config["system_settings"].save_system_configuration()

        loaded = config.get_settings()

        assert loaded == temp_config["system_settings"]

    def test_get_settings_missing_file(self, temp_config: TempConfigDict) -> None:
        """Tests that get_settings raises FileNotFoundError when file is missing."""
        with pytest.raises(FileNotFoundError):
            _ = config.get_settings()
