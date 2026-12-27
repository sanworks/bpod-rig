import inspect
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from bpod_core.bpod import Bpod
from typer.testing import CliRunner

import bpod_rig.__main__ as cli
import bpod_rig.cli.run as run_cli
from bpod_rig import defaults
from bpod_rig.protocols.runner import (
    build_bpod_env,
    build_command,
    start_protocol,
)
from bpod_rig.session import BpodSession


@pytest.fixture
def protocol_dir(tmp_path: Path) -> Path:
    """A protocol directory containing ``myprotocol/myprotocol.py``."""
    proto = tmp_path / "protocols" / "myprotocol"
    proto.mkdir(parents=True)
    (proto / "myprotocol.py").write_text("print('hi')\n")
    return tmp_path / "protocols"


class TestEnvVarNames:
    @pytest.mark.parametrize("name", [defaults.ENV_PORT, defaults.ENV_SERIAL_NUMBER])
    def test_bpod_core_reads_name(self, name: str) -> None:
        # Look inside Bpod.__init__'s code for the names.
        # Failure means that bpod-core definitely changed.
        # Test pass isn't a guarantee that the names are being used in the same way.
        assert f"'{name}'" in inspect.getsource(Bpod.__init__)


class TestBuildBpodEnv:
    def test_sets_port_and_serial_number(self) -> None:
        env = build_bpod_env("COM3", 1234, base_env={})
        assert env == {defaults.ENV_PORT: "COM3", defaults.ENV_SERIAL_NUMBER: "1234"}

    def test_serial_number_is_string(self) -> None:
        env = build_bpod_env(serial_number=42, base_env={})
        assert env[defaults.ENV_SERIAL_NUMBER] == "42"

    def test_omits_unset(self) -> None:
        assert build_bpod_env(base_env={"A": "1"}) == {"A": "1"}

    def test_does_not_mutate_base_env(self) -> None:
        base = {"A": "1"}
        build_bpod_env("COM3", base_env=base)
        assert base == {"A": "1"}

    def test_defaults_to_process_environment(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SOME_VAR", "x")
        env = build_bpod_env("COM3")
        assert env["SOME_VAR"] == "x"
        assert env[defaults.ENV_PORT] == "COM3"

    def test_sets_session_dir(self, tmp_path: Path) -> None:
        env = build_bpod_env(base_env={}, session_dir=tmp_path)
        assert env == {defaults.ENV_SESSION_DIR: str(tmp_path)}

    def test_overrides_inherited_values(self) -> None:
        env = build_bpod_env("COM4", base_env={defaults.ENV_PORT: "COM3"})
        assert env[defaults.ENV_PORT] == "COM4"


class TestBuildCommand:
    def test_uses_current_interpreter(self) -> None:
        assert build_command(Path("p.py")) == [sys.executable, "p.py"]

    def test_splits_protocol_args(self) -> None:
        cmd = build_command(Path("p.py"), "--foo 'a b' -n 2")
        assert cmd[2:] == ["--foo", "a b", "-n", "2"]


class TestRunProtocol:
    def test_passes_env_and_returns_exit_code(self, tmp_path: Path) -> None:
        script = tmp_path / "probe.py"
        out = tmp_path / "out.txt"
        script.write_text(
            "import os, sys\n"
            f"keys = ({defaults.ENV_PORT!r}, {defaults.ENV_SERIAL_NUMBER!r})\n"
            "vals = [os.environ.get(k, '') for k in keys]\n"
            "vals.append(' '.join(sys.argv[1:]))\n"
            f"open({str(out)!r}, 'w').write('|'.join(vals))\n"
            "sys.exit(3)\n"
        )
        code = start_protocol(
            script, port="COM9", serial_number=77, protocol_args="--a 'b c'"
        )
        assert code == 3
        assert out.read_text() == "COM9|77|--a b c"

    def test_calls_subprocess_with_built_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: dict = {}

        def fake_run(cmd: list[str], **kwargs: object) -> Mock:
            calls.update(cmd=cmd, **kwargs)
            return Mock(returncode=0)

        monkeypatch.setattr(subprocess, "run", fake_run)
        start_protocol(Path("p.py"), port="COM1")
        assert calls["cmd"] == [sys.executable, "p.py"]
        assert calls["env"][defaults.ENV_PORT] == "COM1"


class TestRunCommand:
    @staticmethod
    def _patch_settings(
        monkeypatch: pytest.MonkeyPatch, protocol_dir: Path, data_dir: Path
    ) -> None:
        paths = Mock(protocol_dir=protocol_dir, data_dir=data_dir)
        monkeypatch.setattr(run_cli, "get_settings", lambda: Mock(paths=paths))

    def test_run_by_name(
        self, monkeypatch: pytest.MonkeyPatch, protocol_dir: Path, tmp_path: Path
    ) -> None:
        self._patch_settings(monkeypatch, protocol_dir, tmp_path / "data")
        seen: dict = {}

        def fake_start_protocol(path: Path, **kwargs: object) -> int:
            seen.update(path=path, **kwargs)
            return 5

        monkeypatch.setattr(run_cli, "start_protocol", fake_start_protocol)
        result = CliRunner().invoke(
            cli.app,
            ["run", "myprotocol", "subj", "--port", "COM3", "--serial-number", "12"],
        )
        assert result.exit_code == 5
        assert seen["path"].name == "myprotocol.py"
        assert seen["port"] == "COM3"
        assert seen["serial_number"] == 12

        # the protocol is handed a session folder holding its config
        monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(seen["session_dir"]))
        session = BpodSession(Mock(spec=Bpod, port="COM3", serial_number="12"))
        assert session.config.protocol == "myprotocol"
        assert session.config.subject == "subj"
        assert session.config.port == "COM3"
        assert session.config.serial_number == "12"
        assert seen["session_dir"].is_relative_to(tmp_path / "data")

    def test_invalid_subject_exits_1(
        self, monkeypatch: pytest.MonkeyPatch, protocol_dir: Path, tmp_path: Path
    ) -> None:
        self._patch_settings(monkeypatch, protocol_dir, tmp_path / "data")
        run = Mock()
        monkeypatch.setattr(run_cli, "start_protocol", run)
        result = CliRunner().invoke(cli.app, ["run", "myprotocol", "../evil"])
        assert result.exit_code == 1
        run.assert_not_called()
        assert not (tmp_path / "data").exists()

    def test_unknown_protocol_exits_1(
        self, monkeypatch: pytest.MonkeyPatch, protocol_dir: Path, tmp_path: Path
    ) -> None:
        self._patch_settings(monkeypatch, protocol_dir, tmp_path / "data")
        result = CliRunner().invoke(cli.app, ["run", "nope", "subj"])
        assert result.exit_code == 1


class TestSessionHandoff:
    def test_protocol_process_loads_its_session(
        self, protocol_dir: Path, tmp_path: Path
    ) -> None:
        """A real subprocess finds its config through BPOD_RIG_SESSION_DIR."""
        from bpod_rig.session import (  # noqa: PLC0415
            SessionConfig,
            create_session_folder,
        )

        protocol = protocol_dir / "myprotocol" / "myprotocol.py"
        out = tmp_path / "out.txt"
        protocol.write_text(
            "from types import SimpleNamespace\n"
            "from bpod_rig.session import BpodSession\n"
            "bpod = SimpleNamespace(port='COM3', serial_number='12')\n"
            "c = BpodSession(bpod).config\n"
            f"open({str(out)!r}, 'w').write(c.subject + '|' + c.protocol)\n"
        )
        session_dir = create_session_folder(
            tmp_path / "session", SessionConfig.new(protocol, "subj1")
        )
        assert start_protocol(protocol, session_dir=session_dir) == 0
        assert out.read_text() == "subj1|myprotocol"
