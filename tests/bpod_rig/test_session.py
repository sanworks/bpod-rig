"""Tests for creating and loading session folders."""

import datetime as dt
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from bpod_core.bpod import Bpod

import bpod_rig.session as session_module
from bpod_rig import defaults
from bpod_rig.session import (
    BpodSession,
    MachineInfo,
    SessionConfig,
    SessionError,
    create_session_folder,
)

NOW = dt.datetime(2026, 12, 12, 14, 57, 34).astimezone()


@pytest.fixture
def protocol_file(tmp_path: Path) -> Path:
    path = tmp_path / "protocols" / "stage1" / "stage1.py"
    path.parent.mkdir(parents=True)
    path.write_text("")
    return path


def make_session(
    data_dir: Path,
    protocol_file: Path,
    subject: str = "s1",
    *,
    port: str | None = None,
    serial_number: int | str | None = None,
) -> Path:
    """Create a session in the standard layout, the way ``bpod run`` does."""
    config = SessionConfig.new(
        protocol_file, subject, port=port, serial_number=serial_number, now=NOW
    )
    session_dir = config.get_session_dir(data_dir)
    return create_session_folder(session_dir, config)


@pytest.fixture
def bpod() -> Mock:
    """Stands in for a connected ``Bpod``; ``spec`` rejects attributes it lacks."""
    return Mock(spec=Bpod, port="/dev/ttyACM0", serial_number="1234")


def test_env_var_name() -> None:
    assert defaults.ENV_SESSION_DIR == "BPOD_RIG_SESSION_DIR"


class TestSessionPaths:
    def test_session_name_format(self, protocol_file: Path) -> None:
        config = SessionConfig.new(protocol_file, "mouse7", now=NOW)
        # Gen2's name, but keeping the 'T' of datestr(now, 30)
        assert config.session_name == "mouse7_stage1_20261212T145734"

    def test_get_session_dir(self, tmp_path: Path, protocol_file: Path) -> None:
        config = SessionConfig.new(protocol_file, "mouse7", now=NOW)
        assert config.get_session_dir(tmp_path) == (
            tmp_path / "stage1" / "mouse7" / "mouse7_stage1_20261212T145734"
        )

    def test_get_session_dir_rejects_unsafe_subject(
        self, tmp_path: Path, protocol_file: Path
    ) -> None:
        config = SessionConfig.new(protocol_file, "../x", now=NOW)
        with pytest.raises(ValueError, match="Invalid subject"):
            config.get_session_dir(tmp_path)


class TestSessionConfigNew:
    def test_contents(self, protocol_file: Path) -> None:
        config = SessionConfig.new(
            protocol_file, "s1", port="COM3", serial_number=12, now=NOW
        )
        assert config.protocol == "stage1"
        assert config.protocol_path == protocol_file.absolute()
        assert config.subject == "s1"
        assert config.start_time == NOW
        assert config.port == "COM3"
        assert config.serial_number == "12"

    def test_unspecified_bpod_is_none(self, protocol_file: Path) -> None:
        config = SessionConfig.new(protocol_file, "s1", now=NOW)
        assert config.port is None
        assert config.serial_number is None

    def test_started_defaults_to_now_with_timezone(self, protocol_file: Path) -> None:
        assert SessionConfig.new(protocol_file, "s1").start_time.tzinfo is not None


class TestConfigFiles:
    def test_session_config_roundtrip(self, tmp_path: Path, protocol_file: Path):
        config = SessionConfig.new(protocol_file, "s1", port="COM3", now=NOW)
        path = config.save(tmp_path)
        assert path == tmp_path / "config" / "session.json"
        assert SessionConfig.load(tmp_path) == config

    def test_machine_info_roundtrip(self, tmp_path: Path, bpod: Mock) -> None:
        info = MachineInfo.collect(bpod)
        path = info.save(tmp_path)
        assert path == tmp_path / "config" / "machine.json"
        assert MachineInfo.load(tmp_path) == info

    @pytest.mark.parametrize("model", [SessionConfig, MachineInfo])
    def test_load_missing_raises(
        self, tmp_path: Path, model: type[SessionConfig | MachineInfo]
    ) -> None:
        with pytest.raises(FileNotFoundError):
            model.load(tmp_path)


class TestCreateSession:
    def test_standard_layout(self, tmp_path: Path, protocol_file: Path) -> None:
        data = tmp_path / "data"
        session_dir = make_session(data, protocol_file, "subject-123")
        assert session_dir == (
            data / "stage1" / "subject-123" / "subject-123_stage1_20261212T145734"
        )
        assert (session_dir / "config" / "session.json").is_file()
        # machine.json needs the connected Bpod: written by BpodSession
        assert not (session_dir / "config" / "machine.json").exists()

    def test_folder_can_be_anywhere(self, tmp_path: Path, protocol_file: Path) -> None:
        config = SessionConfig.new(protocol_file, "s1", now=NOW)
        target = tmp_path / "anywhere" / "at" / "all"
        assert create_session_folder(target, config) == target
        assert (target / "config" / "session.json").is_file()

    def test_session_json_contents(self, tmp_path: Path, protocol_file: Path) -> None:
        session_dir = make_session(
            tmp_path, protocol_file, port="COM3", serial_number=12
        )
        raw = json.loads((session_dir / "config" / "session.json").read_text())
        assert raw["protocol"] == "stage1"
        assert raw["subject"] == "s1"
        assert raw["port"] == "COM3"
        assert raw["serial_number"] == "12"
        assert Path(raw["protocol_path"]) == protocol_file.absolute()

    def test_existing_folder_raises(self, tmp_path: Path, protocol_file: Path) -> None:
        make_session(tmp_path, protocol_file)
        with pytest.raises(SessionError):
            make_session(tmp_path, protocol_file)

    @pytest.mark.parametrize("subject", ["M001", "subject-123", "mouse_7", "s1.2"])
    def test_valid_subject(
        self, tmp_path: Path, protocol_file: Path, subject: str
    ) -> None:
        session_dir = make_session(tmp_path, protocol_file, subject)
        assert session_dir.parent.name == subject


class TestBpodSession:
    def test_roundtrip(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        protocol_file: Path,
        bpod: Mock,
    ) -> None:
        session_dir = make_session(tmp_path, protocol_file, port="COM3")
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(session_dir))
        session = BpodSession(bpod)
        assert session.session_dir == session_dir
        assert session.config_dir == session_dir / "config"
        assert session.bpod is bpod
        config = session.config
        assert config.protocol == "stage1"
        assert config.subject == "s1"
        assert config.port == "COM3"
        assert config.start_time == NOW

    def test_creates_bpod_if_not_given(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        protocol_file: Path,
        bpod: Mock,
    ) -> None:
        session_dir = make_session(tmp_path, protocol_file)
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(session_dir))
        bpod_class = Mock(return_value=bpod)
        monkeypatch.setattr(session_module, "Bpod", bpod_class)
        session = BpodSession()
        bpod_class.assert_called_once_with()
        assert session.bpod is bpod
        assert (session_dir / "config" / "machine.json").is_file()

    def test_bad_session_folder_does_not_create_bpod(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        bpod_class = Mock()
        monkeypatch.setattr(session_module, "Bpod", bpod_class)
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(tmp_path))
        with pytest.raises(FileNotFoundError):
            BpodSession()
        bpod_class.assert_not_called()

    def test_writes_machine_json(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        protocol_file: Path,
        bpod: Mock,
    ) -> None:
        session_dir = make_session(tmp_path, protocol_file)
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(session_dir))
        BpodSession(bpod)
        raw = (session_dir / "config" / "machine.json").read_text()
        info = MachineInfo.model_validate_json(raw)
        assert info == MachineInfo.collect(bpod)
        assert info.port == "/dev/ttyACM0"
        assert info.serial_number == "1234"

    def test_defaults_to_env_var(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        protocol_file: Path,
        bpod: Mock,
    ) -> None:
        session_dir = make_session(tmp_path, protocol_file)
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(session_dir))
        assert BpodSession(bpod).config.subject == "s1"

    def test_loading_does_not_revalidate_subject(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        protocol_file: Path,
        bpod: Mock,
    ) -> None:
        """An old session stays loadable if the subject rules change later."""
        session_dir = make_session(tmp_path, protocol_file)
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(session_dir))
        config_file = session_dir / "config" / "session.json"
        config_file.write_text(config_file.read_text().replace('"s1"', '"odd subject"'))
        assert BpodSession(bpod).config.subject == "odd subject"

    def test_unset_env_var_raises(
        self, monkeypatch: pytest.MonkeyPatch, bpod: Mock
    ) -> None:
        monkeypatch.delenv(defaults.ENV_SESSION_DIR, raising=False)
        with pytest.raises(SessionError, match=defaults.ENV_SESSION_DIR):
            BpodSession(bpod)

    def test_missing_config_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bpod: Mock
    ) -> None:
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(tmp_path))
        with pytest.raises(FileNotFoundError):
            BpodSession(bpod)
