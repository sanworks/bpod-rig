import datetime as dt
import logging
import os
import tempfile
from collections.abc import Generator
from dataclasses import dataclass
from logging.config import dictConfig
from pathlib import Path
from typing import cast

import pytest

from bpod_rig import defaults
from bpod_rig.config import startup, system_settings
from bpod_rig.config.base import SettingsMetadata
from bpod_rig.config.bpod_paths import BpodPaths
from bpod_rig.log import BpodLogger, DynamicFileHandler, get_log_config


def get_logger() -> BpodLogger:
    root = logging.getLogger()
    pytest_handlers = [
        h for h in root.handlers if h.__class__.__module__.startswith("_pytest")
    ]
    logging_config = get_log_config(debug=True)
    dictConfig(logging_config)
    for handler in pytest_handlers:
        root.addHandler(handler)
    logging.setLoggerClass(BpodLogger)
    logger: BpodLogger = cast("BpodLogger", logging.getLogger(__name__))
    logger.file_handler = next(
        (h for h in logger.root.handlers if isinstance(h, DynamicFileHandler)),
        None,
    )
    return logger


def assert_bpod_dirs_exist(bpod_paths: BpodPaths) -> None:
    assert bpod_paths.base_dir.is_dir()
    subdirs = bpod_paths.get_dirs()
    assert subdirs
    for subdir in subdirs.values():
        assert subdir.is_dir(), f"Expected directory to exist: {subdir}"


def assert_logged(caplog: pytest.LogCaptureFixture, level: int, substring: str) -> None:
    assert any(
        record.levelno == level and substring in record.getMessage()
        for record in caplog.records
    ), f"Expected {logging.getLevelName(level)} log containing {substring!r}"


@dataclass
class TempSetup:
    temp_path: Path
    bpod_path: Path
    system_path: Path


@pytest.fixture
def temp_setup(monkeypatch: pytest.MonkeyPatch) -> Generator[TempSetup, None, None]:
    """Fixture to create temporary directories for testing."""
    temp_dir = tempfile.TemporaryDirectory()
    temp_path = Path(temp_dir.name)
    bpod_path = temp_path / "Bpod"
    system_path = temp_path / "sanworks"
    system_path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(defaults, "DEFAULT_BPOD_PATH", bpod_path)
    monkeypatch.setattr(defaults, "SYSTEM_DIR", system_path)
    monkeypatch.setattr(
        defaults, "SYSTEM_CONFIG_FILE", system_path.joinpath("config.json")
    )

    try:
        yield TempSetup(
            temp_path=temp_path,
            bpod_path=bpod_path,
            system_path=system_path,
        )
    finally:
        for handler in logging.getLogger().handlers:
            if isinstance(handler, DynamicFileHandler):
                handler.close()  # Windows needs to close before cleanup
        temp_dir.cleanup()


@pytest.fixture
def bpod_paths(temp_setup: TempSetup) -> BpodPaths:
    paths = BpodPaths.create(temp_setup.bpod_path)
    startup.create_default_directories(paths)
    return paths


@pytest.fixture
def invalid_bpod_paths(temp_setup: TempSetup) -> BpodPaths:
    invalid_bpod_path = temp_setup.temp_path / "InvalidBpod"
    system_paths = BpodPaths.create(base_dir=invalid_bpod_path)
    startup.create_default_directories(system_paths)
    defaults.SYSTEM_CONFIG_FILE.write_text(
        system_settings.SystemSettings.create(system_paths).model_dump_json()
    )
    system_paths.log_dir.rmdir()
    return system_paths


@pytest.fixture
def custom_invalid_system_settings(
    temp_setup: TempSetup,
) -> system_settings.SystemSettings:
    invalid_bpod_path = temp_setup.temp_path / "InvalidBpod"
    custom_protocol_dir = temp_setup.temp_path / "CustomProtocols"
    system_paths = BpodPaths.create(
        base_dir=invalid_bpod_path,
        protocol_dir=custom_protocol_dir,
        metadata=SettingsMetadata(
            creation_date=dt.date(2024, 1, 10), username="PathsOwner"
        ),
    )
    startup.create_default_directories(system_paths)
    existing = system_settings.SystemSettings.create(
        paths=system_paths,
        current_version="1.2.3",
        phone_home_opt_in=True,
        debug=True,
        metadata=SettingsMetadata(creation_date=dt.date(2024, 1, 15), username="Alice"),
    )
    defaults.SYSTEM_CONFIG_FILE.write_text(existing.model_dump_json())
    system_paths.log_dir.rmdir()
    return existing


@dataclass
class ConfigurableChoiceAdapter(startup.StartupChoiceProtocol):
    """Adapter to provide configurable choices for testing purposes.

    The default values should always lead to successful initialization.

    Example usage:

        adapter = ConfigurableChoiceAdapter(
            override_path=Path("/custom/path"),
            )
    """

    override_path: Path | None = None
    abort_override_path: bool = False
    reuse_bpod_paths: bool | None = True
    reinitialize_system_config: bool | None = True
    reinitialize: bool | None = True
    copy_defaults: bool | None = True

    def choose_override_path(self, default_path: Path) -> Path | None:
        if self.abort_override_path:
            return None
        if self.override_path is not None:
            return self.override_path
        return default_path

    def choose_reuse_bpod_paths(self, existing_path: Path) -> bool | None:
        return self.reuse_bpod_paths

    def choose_reinitialize_invalid_system_config(
        self, invalid_path: Path
    ) -> bool | None:
        return self.reinitialize_system_config

    def choose_reinitialize_invalid_dir(self, invalid_path: Path) -> bool | None:
        return self.reinitialize

    def choose_copy_defaults(self, bpod_path: Path) -> bool | None:
        return self.copy_defaults


class TestCreateDefaultDirectories:
    def test_folder_creation(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        bpod_paths = BpodPaths.create(temp_setup.bpod_path)
        with caplog.at_level(logging.DEBUG):
            startup.create_default_directories(bpod_paths)

        assert_bpod_dirs_exist(bpod_paths)
        assert_logged(
            caplog,
            logging.DEBUG,
            f"Creating default Bpod user directory in {bpod_paths.base_dir}",
        )
        for subdir in bpod_paths.get_dirs().values():
            assert_logged(
                caplog, logging.DEBUG, f"Creating default subdirectory: {subdir}"
            )

    def test_invalid_path(self, caplog: pytest.LogCaptureFixture):
        # Provide an invalid path to create_default_directories
        if os.name == "nt":
            invalid_path = Path(
                "NULL:/googy_egg/invalid_path_for_testing"
            )  # Invalid path for Windows
        else:
            invalid_path = Path("/googy_egg/invalid_path_for_testing")
        with (
            caplog.at_level(logging.DEBUG),
            pytest.raises(OSError),  # OSError for Mac, PermissionError for Linux
        ):
            startup.create_default_directories(BpodPaths.create(invalid_path))

        assert_logged(
            caplog,
            logging.DEBUG,
            f"Creating default Bpod user directory in {invalid_path}",
        )

    def test_existing_directories_preserve_data(
        self, bpod_paths: BpodPaths, caplog: pytest.LogCaptureFixture
    ):
        sentinel_file = bpod_paths.data_dir / "keep.txt"
        sentinel_file.write_text("existing data")
        bpod_paths.log_dir.rmdir()
        caplog.clear()

        with caplog.at_level(logging.DEBUG):
            startup.create_default_directories(bpod_paths)

        assert_bpod_dirs_exist(bpod_paths)
        assert sentinel_file.read_text() == "existing data"
        assert_logged(
            caplog,
            logging.DEBUG,
            f"Bpod user directory found: {bpod_paths.base_dir}",
        )
        assert_logged(
            caplog,
            logging.DEBUG,
            f"Creating default subdirectory: {bpod_paths.log_dir}",
        )
        assert_logged(
            caplog,
            logging.DEBUG,
            f"Subdirectory already exists: {bpod_paths.data_dir}",
        )

    def test_debug_check_passes(
        self, temp_setup: TempSetup, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(startup, "DEBUG", True)
        bpod_paths = BpodPaths.create(temp_setup.bpod_path)

        startup.create_default_directories(bpod_paths)

        assert_bpod_dirs_exist(bpod_paths)

    def test_debug_check_raises_when_verify_fails(
        self,
        temp_setup: TempSetup,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        monkeypatch.setattr(startup, "DEBUG", True)
        monkeypatch.setattr(BpodPaths, "verify", lambda _self: False)
        bpod_paths = BpodPaths.create(temp_setup.bpod_path)

        with caplog.at_level(logging.ERROR), pytest.raises(RuntimeError):
            startup.create_default_directories(bpod_paths)

        assert_logged(
            caplog,
            logging.ERROR,
            f"Failed to verify default Bpod directories for {bpod_paths.base_dir}",
        )

    def test_debug_check_skipped_when_debug_false(
        self, temp_setup: TempSetup, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(startup, "DEBUG", False)
        monkeypatch.setattr(BpodPaths, "verify", lambda _self: False)
        bpod_paths = BpodPaths.create(temp_setup.bpod_path)

        startup.create_default_directories(bpod_paths)


class TestInitializeBpodSystem:
    def test_unsupported_environment(
        self,
        temp_setup: TempSetup,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        same_python = Path("/usr/bin/python")
        monkeypatch.setattr(defaults, "SYSTEM_PYTHON", same_python)
        monkeypatch.setattr(defaults, "BPOD_RIG_PYTHON", same_python)

        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.FAILED
        message = (
            "".join(result.message)
            if isinstance(result.message, list)
            else result.message
        )
        assert "virtual environment" in message
        assert not temp_setup.bpod_path.exists()
        assert not defaults.SYSTEM_CONFIG_FILE.exists()
        assert_logged(caplog, logging.INFO, "Initializing bpod-rig")
        assert_logged(caplog, logging.DEBUG, "bpod-rig interpreter:")
        assert "Virtual environment verified!" not in caplog.text

    def test_happy_path(self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture):
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(),
                logger=get_logger(),
            )

        expected_result = startup.InitResult(
            state=startup.InitState.COMPLETED,
            message="Initialization successful.",
            bpod_path=temp_setup.bpod_path,
            copied_defaults=True,
            details=None,
            config_path=temp_setup.system_path.joinpath("config.json"),
        )
        assert result == expected_result
        assert_bpod_dirs_exist(BpodPaths.create(temp_setup.bpod_path))
        assert temp_setup.system_path.joinpath("config.json").is_file()
        assert_logged(caplog, logging.INFO, "Initializing bpod-rig")
        assert_logged(caplog, logging.DEBUG, "Virtual environment verified!")
        assert_logged(caplog, logging.INFO, "Initializing a new bpod-rig install!")
        assert_logged(
            caplog,
            logging.INFO,
            f"Copying default files to {temp_setup.bpod_path} (override=True)",
        )

    @pytest.mark.parametrize(
        "bad_content",
        [
            pytest.param("{ malformed json }", id="malformed_json"),
            pytest.param("{}", id="invalid_schema"),
        ],
    )
    def test_invalid_system_config_reinitialized(
        self, temp_setup: TempSetup, bad_content: str, caplog: pytest.LogCaptureFixture
    ):
        defaults.SYSTEM_CONFIG_FILE.write_text(bad_content)
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.COMPLETED
        assert result.bpod_path == temp_setup.bpod_path
        assert_logged(
            caplog, logging.DEBUG, "Attempting to read system configuration from disk"
        )
        assert_logged(
            caplog, logging.WARNING, "Unable to load system configuration from disk:"
        )
        assert_logged(
            caplog,
            logging.INFO,
            "Reinitializing Bpod system after invalid system configuration.",
        )

    @pytest.mark.parametrize(
        "bad_content",
        [
            pytest.param("{ malformed json }", id="malformed_json"),
            pytest.param("{}", id="invalid_schema"),
        ],
    )
    def test_invalid_system_config_declined(
        self, temp_setup: TempSetup, bad_content: str, caplog: pytest.LogCaptureFixture
    ):
        defaults.SYSTEM_CONFIG_FILE.write_text(bad_content)
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(reinitialize_system_config=False),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.FAILED
        assert result.config_path == defaults.SYSTEM_CONFIG_FILE
        assert_logged(
            caplog, logging.DEBUG, "Attempting to read system configuration from disk"
        )
        assert_logged(
            caplog, logging.WARNING, "Unable to load system configuration from disk:"
        )
        assert (
            "Reinitializing Bpod system after invalid system configuration."
            not in caplog.text
        )

    def test_choose_override_path_first_init(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        # Provide a custom override path for the first initialization
        custom_path = temp_setup.temp_path / "CustomBpod"
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(override_path=custom_path),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.COMPLETED
        assert result.bpod_path == custom_path
        assert custom_path.exists()
        assert_logged(caplog, logging.INFO, "Initializing a new bpod-rig install!")
        assert_logged(
            caplog,
            logging.INFO,
            f"Copying default files to {custom_path} (override=True)",
        )

    def test_choose_reinitialize_invalid_dir(
        self, invalid_bpod_paths: BpodPaths, caplog: pytest.LogCaptureFixture
    ):
        assert startup.check_system_is_initialized()
        assert not invalid_bpod_paths.verify()

        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(reinitialize=False),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.FAILED, result
        assert_logged(
            caplog,
            logging.INFO,
            f"Bpod directory at {invalid_bpod_paths.base_dir} failed verification.",
        )

        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(reinitialize=True),
                logger=get_logger(),
            )

        assert_logged(
            caplog,
            logging.INFO,
            "Reinitializing Bpod directory after failed verification.",
        )
        assert result.state == startup.InitState.COMPLETED
        assert result.bpod_path == invalid_bpod_paths.base_dir
        assert_bpod_dirs_exist(invalid_bpod_paths)

    def test_reinitialize_invalid_dir_reuse_preserves_settings_and_custom_subdirs(
        self,
        custom_invalid_system_settings: system_settings.SystemSettings,
        caplog: pytest.LogCaptureFixture,
    ):
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(
                    reinitialize=True, reuse_bpod_paths=True
                ),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.COMPLETED
        assert result.bpod_path == custom_invalid_system_settings.paths.base_dir
        assert_bpod_dirs_exist(custom_invalid_system_settings.paths)

        saved = system_settings.load_system_configuration(defaults.SYSTEM_CONFIG_FILE)
        assert saved.current_version == "1.2.3"
        assert saved.phone_home_opt_in is True
        assert saved.debug is True
        assert saved.metadata.username == "Alice"
        assert saved.metadata.creation_date == dt.date(2024, 1, 15)
        assert saved.metadata.modified_datetime is not None
        assert saved.paths.base_dir == custom_invalid_system_settings.paths.base_dir
        assert (
            saved.paths.protocol_dir
            == custom_invalid_system_settings.paths.protocol_dir
        )
        assert saved.paths.metadata.username == "PathsOwner"
        assert saved.paths.metadata.creation_date == dt.date(2024, 1, 10)

        assert_logged(caplog, logging.INFO, "failed verification.")
        assert_logged(
            caplog,
            logging.INFO,
            "Reinitializing Bpod directory after failed verification.",
        )

    def test_reinitialize_invalid_dir_change_path_preserves_settings(
        self,
        temp_setup: TempSetup,
        custom_invalid_system_settings: system_settings.SystemSettings,
        caplog: pytest.LogCaptureFixture,
    ):
        new_bpod_path = temp_setup.temp_path / "ReplacementBpod"
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(
                    reinitialize=True,
                    reuse_bpod_paths=False,
                    override_path=new_bpod_path,
                ),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.COMPLETED
        assert result.bpod_path == new_bpod_path
        assert_bpod_dirs_exist(BpodPaths.create(new_bpod_path))
        assert not custom_invalid_system_settings.paths.log_dir.exists()

        saved = system_settings.load_system_configuration(defaults.SYSTEM_CONFIG_FILE)
        assert saved.paths.base_dir == new_bpod_path
        assert saved.paths.protocol_dir == new_bpod_path / "Protocols"
        assert saved.current_version == "1.2.3"
        assert saved.phone_home_opt_in is True
        assert saved.debug is True
        assert saved.metadata.username == "Alice"
        assert saved.metadata.creation_date == dt.date(2024, 1, 15)
        assert saved.metadata.modified_datetime is not None

        assert_logged(caplog, logging.INFO, "failed verification.")
        assert_logged(
            caplog,
            logging.INFO,
            "Reinitializing Bpod directory after failed verification.",
        )

    def test_log_swap_stream(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        # Test that the logger's stream is swapped to the Bpod folder
        logger = get_logger()
        if logger.file_handler is None:
            raise RuntimeError(
                "Logger does not have a file handler for testing log stream swapping."
            )
        assert Path(logger.file_handler.baseFilename).is_relative_to(
            Path(tempfile.gettempdir())
        )

        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(),
                logger=logger,
            )

        assert result.state == startup.InitState.COMPLETED
        assert logger.file_handler.log_dir == temp_setup.bpod_path.joinpath("Logs")
        assert_logged(caplog, logging.INFO, "Initializing bpod-rig")
        assert_logged(
            caplog,
            logging.DEBUG,
            f"Logging directory set to: {temp_setup.bpod_path / 'Logs'}",
        )

    def test_existing_valid_system_config(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        # Create a valid system config file
        result = startup.initialize_bpod_system(
            choices=ConfigurableChoiceAdapter(),
            logger=get_logger(),
        )
        assert result.state == startup.InitState.COMPLETED

        # Test skip result
        skip_logger = get_logger()
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(),
                logger=skip_logger,
            )
        assert result.state == startup.InitState.SKIPPED
        assert result.message == "Bpod is already initialized and valid."
        assert result.bpod_path == temp_setup.bpod_path
        assert result.config_path == defaults.SYSTEM_CONFIG_FILE
        assert skip_logger.file_handler is not None
        assert skip_logger.file_handler.log_dir == temp_setup.bpod_path / "Logs"
        assert_logged(caplog, logging.INFO, "Initializing bpod-rig")
        assert_logged(caplog, logging.DEBUG, "Virtual environment verified!")
        assert_logged(
            caplog, logging.DEBUG, "Attempting to read system configuration from disk"
        )
        assert "Initializing a new bpod-rig install!" not in caplog.text

    def test_skip_copy_defaults(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(copy_defaults=False),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.COMPLETED
        assert result.copied_defaults is False
        paths = BpodPaths.create(temp_setup.bpod_path)
        assert_bpod_dirs_exist(paths)
        assert list(paths.calibration_dir.iterdir()) == []
        assert list(paths.protocol_dir.iterdir()) == []
        assert_logged(
            caplog,
            logging.INFO,
            f"Skipped copying default files to {temp_setup.bpod_path}",
        )

    def test_unexpected_exception(
        self,
        temp_setup: TempSetup,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        def raise_error(_bpod_paths: BpodPaths) -> None:
            raise RuntimeError("boom")  # Gemini Neon has jokes lmao

        monkeypatch.setattr(startup, "create_default_directories", raise_error)

        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.FAILED
        assert result.message == "Unexpected error occurred: boom"
        assert_logged(caplog, logging.ERROR, "Unexpected error during initialization")

    def test_abort_override_path(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(abort_override_path=True),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.ABORTED
        assert result.bpod_path is None
        assert not temp_setup.bpod_path.exists()
        assert not defaults.SYSTEM_CONFIG_FILE.exists()
        assert_logged(caplog, logging.INFO, "Initializing a new bpod-rig install!")
        assert "Copying default files" not in caplog.text

    def test_abort_copy_defaults(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(copy_defaults=None),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.ABORTED
        assert result.bpod_path == temp_setup.bpod_path
        assert not temp_setup.bpod_path.exists()
        assert not defaults.SYSTEM_CONFIG_FILE.exists()
        assert_logged(caplog, logging.INFO, "Initializing a new bpod-rig install!")
        assert "Copying default files" not in caplog.text

    def test_abort_reinitialize_invalid_system_config(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        temp_setup.system_path.mkdir(parents=True, exist_ok=True)
        temp_setup.system_path.joinpath("config.json").write_text("{ malformed json }")

        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(reinitialize_system_config=None),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.ABORTED
        assert result.config_path == defaults.SYSTEM_CONFIG_FILE
        assert not temp_setup.bpod_path.exists()
        assert_logged(
            caplog, logging.WARNING, "Unable to load system configuration from disk:"
        )
        assert (
            "Reinitializing Bpod system after invalid system configuration."
            not in caplog.text
        )

    def test_abort_reinitialize_invalid_dir(
        self, invalid_bpod_paths: BpodPaths, caplog: pytest.LogCaptureFixture
    ):
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(reinitialize=None),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.ABORTED
        assert result.bpod_path == invalid_bpod_paths.base_dir
        assert not invalid_bpod_paths.log_dir.exists()
        assert_logged(
            caplog,
            logging.INFO,
            f"Bpod directory at {invalid_bpod_paths.base_dir} failed verification.",
        )
        assert (
            "Reinitializing Bpod directory after failed verification."
            not in caplog.text
        )

    def test_abort_reuse_bpod_paths(
        self, invalid_bpod_paths: BpodPaths, caplog: pytest.LogCaptureFixture
    ):
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(
                    reinitialize=True, reuse_bpod_paths=None
                ),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.ABORTED
        assert result.bpod_path == invalid_bpod_paths.base_dir
        assert result.message == "User aborted path reuse decision."
        assert not invalid_bpod_paths.log_dir.exists()
        assert_logged(
            caplog,
            logging.INFO,
            f"Bpod directory at {invalid_bpod_paths.base_dir} failed verification.",
        )
        assert (
            "Reinitializing Bpod directory after failed verification."
            not in caplog.text
        )

    def test_abort_override_path_after_declining_reuse(
        self, invalid_bpod_paths: BpodPaths, caplog: pytest.LogCaptureFixture
    ):
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            result = startup.initialize_bpod_system(
                choices=ConfigurableChoiceAdapter(
                    reinitialize=True,
                    reuse_bpod_paths=False,
                    abort_override_path=True,
                ),
                logger=get_logger(),
            )

        assert result.state == startup.InitState.ABORTED
        assert result.bpod_path is None
        assert not invalid_bpod_paths.log_dir.exists()
        assert_logged(
            caplog,
            logging.INFO,
            "Reinitializing Bpod directory after failed verification.",
        )
        assert "Copying default files" not in caplog.text


class TestCheckSystemIsInitialized:
    def test_happy_system_config_load(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        temp_setup.system_path.mkdir(parents=True, exist_ok=True)
        valid_config_path = temp_setup.system_path.joinpath("config.json")
        system_config = system_settings.SystemSettings.create(
            BpodPaths.create(temp_setup.bpod_path)
        )
        valid_config_path.write_text(system_config.model_dump_json())

        with caplog.at_level(logging.DEBUG):
            assert startup.check_system_is_initialized()

        assert_logged(
            caplog,
            logging.DEBUG,
            f"System configuration file found: {defaults.SYSTEM_CONFIG_FILE}",
        )

    def test_nonexistent_system_config_load(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        temp_setup.system_path.rmdir()
        with caplog.at_level(logging.DEBUG):
            assert not startup.check_system_is_initialized(), "Folder shouldn't exist"
            temp_setup.system_path.mkdir(parents=True, exist_ok=True)
            assert not startup.check_system_is_initialized(), "File shouldn't exist"

        assert caplog.records == []

    def test_malformed_system_config_load(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        # Create a malformed system config file
        temp_setup.system_path.mkdir(parents=True, exist_ok=True)
        malformed_config_path = temp_setup.system_path.joinpath("config.json")
        malformed_config_path.write_text(
            '{"key": "value",}'
        )  # Invalid JSON due to trailing comma

        # check_system_is_initialized() only checks file existence;
        # JSON/schema validation occurs inside initialize_bpod_system().
        with caplog.at_level(logging.DEBUG):
            assert startup.check_system_is_initialized()

        assert_logged(
            caplog,
            logging.DEBUG,
            f"System configuration file found: {defaults.SYSTEM_CONFIG_FILE}",
        )

    def test_invalid_system_config_load(
        self, temp_setup: TempSetup, caplog: pytest.LogCaptureFixture
    ):
        # Create a system config file with missing required fields
        temp_setup.system_path.mkdir(parents=True, exist_ok=True)
        invalid_config_path = temp_setup.system_path.joinpath("config.json")
        invalid_config_path.write_text("{}")  # Empty JSON, missing required fields
        # check_system_is_initialized() only checks file existence;
        # JSON/schema validation occurs inside initialize_bpod_system().
        with caplog.at_level(logging.DEBUG):
            assert startup.check_system_is_initialized()

        assert_logged(
            caplog,
            logging.DEBUG,
            f"System configuration file found: {defaults.SYSTEM_CONFIG_FILE}",
        )


class TestCheckSupportedEnvironment:
    def test_supported_in_venv(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ):
        monkeypatch.setattr(defaults, "SYSTEM_PYTHON", Path("/usr/bin/python"))
        monkeypatch.setattr(defaults, "BPOD_RIG_PYTHON", Path("/opt/venv"))

        with caplog.at_level(logging.DEBUG):
            assert startup.check_supported_environment() is True

        assert caplog.records == []

    def test_unsupported_system_python(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ):
        same_python = Path("/usr/bin/python")
        monkeypatch.setattr(defaults, "SYSTEM_PYTHON", same_python)
        monkeypatch.setattr(defaults, "BPOD_RIG_PYTHON", same_python)

        with caplog.at_level(logging.DEBUG):
            assert startup.check_supported_environment() is False

        assert_logged(caplog, logging.DEBUG, "bpod-rig interpreter:")
        assert str(same_python) in caplog.text


class TestCLIStartupChoiceAdapter:
    @pytest.fixture
    def adapter(self) -> startup.CLIStartupChoiceAdapter:
        return startup.CLIStartupChoiceAdapter()

    def test_choose_override_path_abort(
        self,
        adapter: startup.CLIStartupChoiceAdapter,
        monkeypatch: pytest.MonkeyPatch,
    ):
        monkeypatch.setattr(startup, "yes_no_prompt", lambda _prompt: None)

        assert adapter.choose_override_path(Path("/default")) is None

    def test_choose_override_path_keep_default(
        self,
        adapter: startup.CLIStartupChoiceAdapter,
        monkeypatch: pytest.MonkeyPatch,
    ):
        monkeypatch.setattr(startup, "yes_no_prompt", lambda _prompt: False)

        assert adapter.choose_override_path(Path("/default")) == Path("/default")

    def test_choose_override_path_custom(
        self,
        adapter: startup.CLIStartupChoiceAdapter,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ):
        custom_dir = tmp_path / "Custom"
        recorded_must_exist: list[bool] = []

        def fake_prompt_for_path(
            _prompt: str, *, must_exist: bool = True
        ) -> Path | None:
            recorded_must_exist.append(must_exist)
            return custom_dir

        monkeypatch.setattr(startup, "yes_no_prompt", lambda _prompt: True)
        monkeypatch.setattr(startup, "prompt_for_path", fake_prompt_for_path)

        assert adapter.choose_override_path(Path("/default")) == custom_dir
        assert recorded_must_exist == [False]

    @pytest.mark.parametrize(
        "method_name",
        [
            "choose_reuse_bpod_paths",
            "choose_reinitialize_invalid_dir",
            "choose_reinitialize_invalid_system_config",
            "choose_copy_defaults",
        ],
    )
    @pytest.mark.parametrize("response", [True, False, None])
    def test_yes_no_prompt_delegation(
        self,
        adapter: startup.CLIStartupChoiceAdapter,
        monkeypatch: pytest.MonkeyPatch,
        method_name: str,
        response: bool | None,  # noqa: FBT001
    ):
        monkeypatch.setattr(startup, "yes_no_prompt", lambda _prompt: response)

        method = getattr(adapter, method_name)
        assert method(Path("/some/path")) is response
