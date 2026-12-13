"""Tests for the session service, its client and the Control plugin."""

import datetime
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from bpod_core.bpod import Bpod
from bpod_core.ipc import RemoteError
from pydantic import BaseModel, Field
from typer.testing import CliRunner

import bpod_rig.__main__ as cli
from bpod_rig.client import SessionClient, find_sessions
from bpod_rig.plugins import (
    Control,
    ControlClient,
    Parameters,
    ParametersClient,
    Plugin,
)
from bpod_rig.session import (
    BpodSession,
    SessionConfig,
    create_session_folder,
    session_dir_for,
    start_bpod_session,
)

NOW = datetime.datetime(2026, 12, 12, 14, 57, 34).astimezone()


class Settings(BaseModel):
    reward_ms: float = Field(default=30, ge=0, le=100)


class Echo(Plugin):
    """A plugin answering every request with what it was sent."""

    name = "echo"

    def __init__(self, label: str = "echo") -> None:
        self.label = label

    def handle(self, op: str, data: Any) -> dict[str, Any]:  # noqa: ANN401
        return {"label": self.label, "op": op, "data": data}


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
        start_session(plugins=(Echo(), Echo()))


class TestEndToEnd:
    """A protocol and a panel talking over real ZeroMQ sockets."""

    def test_panel_talks_to_a_plugin(self, start_session) -> None:  # noqa: ANN001
        session = start_session(plugins=(Echo(),))
        with SessionClient(session_dir=session.session_dir, timeout=5) as client:
            reply = client.request("echo", "ping", {"a": 1})
        assert reply == {"label": "echo", "op": "ping", "data": {"a": 1}}

    def test_unknown_plugin_raises_in_the_panel(self, start_session) -> None:  # noqa: ANN001
        start_session()
        with (
            SessionClient(serial_number="1234", timeout=5) as client,
            pytest.raises(RemoteError),
        ):
            client.request("nope", "get")

    def test_serial_number_picks_the_session(self, start_session) -> None:  # noqa: ANN001
        start_session(plugins=(Echo("first"),))
        start_session(subject="s2", serial_number="5678", plugins=(Echo("second"),))
        with SessionClient(serial_number="5678", timeout=5) as client:
            assert client.request("echo", "get")["label"] == "second"
        with SessionClient(serial_number="1234", timeout=5) as client:
            assert client.request("echo", "get")["label"] == "first"

    def test_no_matching_session_times_out(self) -> None:
        with pytest.raises(TimeoutError):
            SessionClient(serial_number="0000", timeout=0.5)


class TestFindSessions:
    def test_lists_the_session_with_its_plugins(self, start_session) -> None:  # noqa: ANN001
        session = start_session(plugins=[Echo()])
        [info] = find_sessions()
        assert info.serial_number == "1234"
        assert info.subject == "s1"
        assert info.session_dir == session.session_dir
        assert info.plugins == ("control", Echo.name)

    def test_lists_every_session(self, start_session) -> None:  # noqa: ANN001
        start_session(serial_number="1234")
        start_session(subject="s2", serial_number="5678", plugins=[Echo()])
        found = {info.serial_number: info.plugins for info in find_sessions()}
        assert found == {"1234": ("control",), "5678": ("control", Echo.name)}

    def test_nothing_running(self) -> None:
        assert find_sessions() == []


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


class TestControlClient:
    def test_pause_and_resume(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        with ControlClient(serial_number="1234") as client:
            client.pause()
            assert session.control._paused
            client.resume()
            assert not session.control._paused

    def test_stop(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        with ControlClient(serial_number="1234") as client:
            client.stop()
        assert session.control.stop_requested
        session.bpod.stop_state_machine.assert_not_called()  # pyright: ignore[reportAttributeAccessIssue]

    def test_force_stop(self, start_session) -> None:  # noqa: ANN001
        session = start_session()
        with ControlClient(serial_number="1234") as client:
            client.stop(force=True)
        assert session.control.stop_requested
        session.bpod.stop_state_machine.assert_called_once_with()  # pyright: ignore[reportAttributeAccessIssue]


class TestParametersClient:
    def test_edit_while_the_protocol_runs(self, start_session) -> None:  # noqa: ANN001
        parameters = Parameters(Settings())
        start_session(plugins=[parameters])
        with ParametersClient(serial_number="1234", timeout=5) as client:
            assert client.schema()["properties"]["reward_ms"]["maximum"] == 100
            assert client.set("reward_ms", 25)["reward_ms"] == 25
            assert client.values()["reward_ms"] == 25
        assert parameters.sync().reward_ms == 25

    def test_a_bad_value_comes_back_as_an_error(self, start_session) -> None:  # noqa: ANN001
        parameters = Parameters(Settings())
        start_session(plugins=[parameters])
        with (
            ParametersClient(serial_number="1234", timeout=5) as client,
            pytest.raises(RemoteError, match="less than or equal to 100"),
        ):
            client.set("reward_ms", 500)
        assert parameters.sync().reward_ms == 30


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
