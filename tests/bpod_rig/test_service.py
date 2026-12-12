"""Tests for the Parameters plugin and the session service."""

import datetime
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Literal
from unittest.mock import Mock

import pytest
from bpod_core.bpod import Bpod
from bpod_core.ipc import RemoteError
from pydantic import BaseModel, Field
from typer.testing import CliRunner

import bpod_rig.__main__ as cli
from bpod_rig.plugins import Control, Parameters
from bpod_rig.service import SessionClient
from bpod_rig.session import (
    BpodSession,
    SessionConfig,
    create_session_folder,
    session_dir_for,
    start_bpod_session,
)

NOW = datetime.datetime(2026, 12, 12, 14, 57, 34).astimezone()


class Settings(BaseModel):
    reward_ms: int = Field(30, gt=0)
    side: Literal["left", "right"] = "left"


class TestParameters:
    def test_changes_wait_for_sync(self) -> None:
        parameters = Parameters(Settings)
        assert parameters.handle("set", {"reward_ms": 50})["ok"]
        assert parameters.values.reward_ms == 30
        assert parameters.handle("get", None)["pending"] == {"reward_ms": 50}
        assert parameters.sync().reward_ms == 50
        assert parameters.handle("get", None)["pending"] == {}

    def test_changes_accumulate_until_sync(self) -> None:
        parameters = Parameters(Settings)
        parameters.handle("set", {"reward_ms": 50})
        parameters.handle("set", {"side": "right"})
        assert parameters.sync() == Settings(reward_ms=50, side="right")

    def test_invalid_change_is_rejected_and_not_kept(self) -> None:
        parameters = Parameters(Settings)
        parameters.handle("set", {"reward_ms": 50})
        reply = parameters.handle("set", {"side": "up"})
        assert not reply["ok"]
        assert "side" in reply["errors"][0]
        assert parameters.sync() == Settings(reward_ms=50)

    def test_get_has_schema(self) -> None:
        reply = Parameters(Settings).handle("get", None)
        assert reply["values"] == {"reward_ms": 30, "side": "left"}
        assert reply["schema"]["properties"]["reward_ms"]["exclusiveMinimum"] == 0

    def test_unknown_operation_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown operation"):
            Parameters(Settings).handle("nope", None)


@pytest.fixture
def sessions() -> Iterator[list[BpodSession]]:
    """Sessions started by a test; their services are closed afterwards."""
    started: list[BpodSession] = []
    yield started
    for session in started:
        session.service.close()


@pytest.fixture
def start_session(sessions: list[BpodSession], tmp_path: Path):
    protocol_file = tmp_path / "stage1.py"
    protocol_file.write_text("")

    def start(
        subject: str = "s1", serial_number: str = "1234", plugins: tuple = ()
    ) -> BpodSession:
        config = SessionConfig.new(protocol_file, subject, now=NOW)
        session_dir = create_session_folder(
            session_dir_for(tmp_path / "data", config.protocol, subject, NOW), config
        )
        bpod = Mock(spec=Bpod, port="/dev/ttyACM0", serial_number=serial_number)
        session = start_bpod_session(
            bpod, plugins=plugins, _overrides={"session_dir": session_dir}
        )
        sessions.append(session)
        return session

    return start


def test_control_is_always_available(start_session) -> None:  # noqa: ANN001
    session = start_session()
    assert isinstance(session.control, Control)
    with SessionClient(session_dir=session.session_dir, timeout=5) as client:
        client.request("control", "stop")
    assert session.control.stop_requested


def test_declaring_control_again_is_rejected(start_session) -> None:  # noqa: ANN001
    with pytest.raises(ValueError, match="same name"):
        start_session(plugins=(Control(),))


def test_duplicate_plugin_names_are_rejected(start_session) -> None:  # noqa: ANN001
    with pytest.raises(ValueError, match="same name"):
        start_session(plugins=(Parameters(Settings), Parameters(Settings)))


class TestEndToEnd:
    """A protocol and a panel talking over real ZeroMQ sockets."""

    def test_panel_changes_parameters(self, start_session) -> None:  # noqa: ANN001
        parameters = Parameters(Settings)
        session = start_session(plugins=(parameters,))
        with SessionClient(session_dir=session.session_dir, timeout=5) as client:
            assert client.request("parameters", "get")["values"]["reward_ms"] == 30
            assert client.request("parameters", "set", {"reward_ms": 50})["ok"]
            assert parameters.values.reward_ms == 30  # not until the protocol syncs
            assert parameters.sync().reward_ms == 50
            assert client.request("parameters", "get")["values"]["reward_ms"] == 50

    def test_unknown_plugin_raises_in_the_panel(self, start_session) -> None:  # noqa: ANN001
        start_session(plugins=(Parameters(Settings),))
        with (
            SessionClient(serial_number="1234", timeout=5) as client,
            pytest.raises(RemoteError),
        ):
            client.request("nope", "get")

    def test_serial_number_picks_the_session(self, start_session) -> None:  # noqa: ANN001
        start_session(plugins=(Parameters(Settings),))
        start_session(
            subject="s2",
            serial_number="5678",
            plugins=(Parameters(Settings, Settings(reward_ms=99)),),
        )
        with SessionClient(serial_number="5678", timeout=5) as client:
            assert client.request("parameters", "get")["values"]["reward_ms"] == 99

    def test_no_matching_session_times_out(self) -> None:
        with pytest.raises(TimeoutError):
            SessionClient(serial_number="0000", timeout=0.5)


class TestControl:
    def test_nothing_requested_by_default(self) -> None:
        control = Control()
        assert not control.stop_requested
        assert not control.checkpoint()

    def test_stop_is_seen_at_the_checkpoint(self) -> None:
        control = Control()
        assert control.handle("stop", None) == {"ok": True}
        assert control.stop_requested
        assert control.checkpoint()

    def test_pause_holds_the_checkpoint_until_resume(self) -> None:
        control = Control()
        control.handle("pause", None)
        results: list[bool] = []
        thread = threading.Thread(target=lambda: results.append(control.checkpoint()))
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        control.handle("resume", None)
        thread.join(5)
        assert results == [False]

    def test_stop_releases_a_pause(self) -> None:
        control = Control()
        control.handle("pause", None)
        results: list[bool] = []
        thread = threading.Thread(target=lambda: results.append(control.checkpoint()))
        thread.start()
        control.handle("stop", None)
        thread.join(5)
        assert results == [True]

    def test_force_stop_aborts_the_trial(self) -> None:
        control = Control()
        bpod = Mock(spec=Bpod)
        control.attach(bpod)
        control.handle("force_stop", None)
        bpod.stop_state_machine.assert_called_once_with()
        assert control.stop_requested

    def test_plain_stop_does_not_abort_the_trial(self) -> None:
        control = Control()
        bpod = Mock(spec=Bpod)
        control.attach(bpod)
        control.handle("stop", None)
        bpod.stop_state_machine.assert_not_called()

    def test_force_stop_without_a_bpod_still_requests_stop(self) -> None:
        control = Control()
        control.handle("force_stop", None)
        assert control.stop_requested

    def test_unknown_operation_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown operation"):
            Control().handle("nope", None)

    def test_session_attaches_its_bpod(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        session.control.handle("force_stop", None)
        session.bpod.stop_state_machine.assert_called_once_with()  # pyright: ignore[reportAttributeAccessIssue]


class TestControlCommands:
    def run(self, *args: str) -> int:
        return (
            CliRunner()
            .invoke(cli.app, ["session", *args, "--serial-number", "1234"])
            .exit_code
        )

    def test_stop(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        assert self.run("stop") == 0
        assert session.control.stop_requested
        session.bpod.stop_state_machine.assert_not_called()  # pyright: ignore[reportAttributeAccessIssue]

    def test_force_stop(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        assert self.run("stop", "--force") == 0
        assert session.control.stop_requested
        session.bpod.stop_state_machine.assert_called_once_with()  # pyright: ignore[reportAttributeAccessIssue]

    def test_pause_and_resume(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        assert self.run("pause") == 0
        assert session.control._paused
        assert self.run("resume") == 0
        assert not session.control._paused

    def test_nothing_running(self) -> None:
        result = CliRunner().invoke(
            cli.app, ["session", "stop", "--serial-number", "0000"]
        )
        assert result.exit_code == 1
