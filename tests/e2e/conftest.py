"""End-to-end tests: ``bpod`` CLI commands against a real Bpod.

Each test gets a :class:`TestRig`: a Bpod system set up under ``tmp_path`` the way
``bpod init`` sets one up, which the CLI then uses in place of the machine's.
Protocols run exactly as they do for a user, in their own process, connecting to the
Bpod given with ``--port`` / ``--serial-number``.

Every test in this folder is marked ``hardware`` and ``e2e`` (see the root conftest),
so it only runs with ``--runhardware``:

>>> uv run pytest tests/e2e --runhardware --port /dev/ttyACM0
"""

import logging
import shutil
from collections.abc import Generator, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

import bpod_rig.config
from bpod_rig import examples
from bpod_rig.cli import run as run_cli
from bpod_rig.config import get_settings, startup
from bpod_rig.config.system_settings import SystemSettings
from bpod_rig.log import BpodLogger
from bpod_rig.session import (
    CONFIG_DIR_NAME,
    MACHINE_FILE_NAME,
    SESSION_FILE_NAME,
    MachineInfo,
    SessionConfig,
    subject_dir,
)

EXAMPLE_PROTOCOL_DIR = Path(examples.__path__[0]) / "protocols"
TEST_PROTOCOL_DIR = Path(__file__).parent / "protocols"


def _cli() -> typer.Typer:
    # The commands under test, without importing bpod_rig.__main__: that sets up
    # logging handlers (including a log file) for the whole pytest process.
    app = typer.Typer()
    app.callback()(lambda: None)  # keep `run` a subcommand, as in `bpod run`
    app.command()(run_cli.run)
    return app


class _InitChoices(startup.StartupChoiceProtocol):
    """Answers ``bpod init``'s questions as a user taking the defaults would."""

    def __init__(self, bpod_path: Path) -> None:
        self.bpod_path = bpod_path

    def choose_override_path_first_init(self, default_path: Path) -> Path:
        return self.bpod_path

    def choose_reinitialize_invalid_system_config(self, invalid_path: Path) -> bool:
        return True

    def choose_reinitialize_invalid_dir(self, invalid_path: Path) -> bool:
        return True

    def choose_copy_defaults(self, bpod_path: Path) -> bool:
        return True


class _InitLogger(BpodLogger):
    """Logs init to the test's log, instead of to a log file in the Bpod folder."""

    def __init__(self) -> None:
        super().__init__("tests.e2e.init")
        self.parent = logging.getLogger("tests.e2e")

    def swap_stream(self, logging_dir: Path | str) -> None:
        pass


@dataclass(frozen=True)
class ProtocolRun:
    """The outcome of one ``bpod run``."""

    exit_code: int
    output: str
    """What the CLI printed. The protocol process' own output is not captured."""
    session_dir: Path | None
    """The session folder the run created, if any."""

    def _config_file(self, name: str) -> Path:
        assert self.session_dir is not None, f"no session folder:\n{self.output}"
        return self.session_dir / CONFIG_DIR_NAME / name

    @property
    def session_config(self) -> SessionConfig:
        """The session.json that ``bpod run`` wrote."""
        return SessionConfig.model_validate_json(
            self._config_file(SESSION_FILE_NAME).read_text()
        )

    @property
    def machine_info(self) -> MachineInfo:
        """The machine.json that the protocol wrote when it started its session."""
        return MachineInfo.model_validate_json(
            self._config_file(MACHINE_FILE_NAME).read_text()
        )


class TestRig:
    """An initialized Bpod system, and a way to run protocols on it.

    Examples
    --------
    One run per test::

        def test_protocol(rig: TestRig):
            protocol = rig.add_example_protocol("example_2afc_light")
            run = rig.run(protocol, "mouse01")

    One run shared by the tests of a class, each checking one thing::

        class TestProtocol:
            @pytest.fixture(scope="class")
            @classmethod
            def run(cls, rig: TestRig) -> ProtocolRun:
                return rig.run(rig.add_example_protocol("example_2afc_light"), "m1")

            def test_exits_cleanly(self, run: ProtocolRun):
                assert run.exit_code == 0, run.output
    """

    __test__ = False  # not a test class, though imported into test modules

    settings: SystemSettings
    port: str | None
    serial_number: str | None

    def __init__(
        self, settings: SystemSettings, port: str | None, serial_number: str | None
    ) -> None:
        self.settings = settings
        self.paths = settings.paths
        self.port = port
        self.serial_number = serial_number
        self._runner = CliRunner()
        self._app = _cli()

    def add_protocol(self, source: Path) -> str:
        """Copy a protocol folder into the protocol directory.

        Parameters
        ----------
        source
            A protocol folder, ``<name>/<name>.py``, plus whatever else it holds.

        Returns
        -------
            The protocol's name, for :meth:`run`.
        """
        shutil.copytree(
            source,
            self.paths.protocol_dir / source.name,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        return source.name

    def add_example_protocol(self, name: str) -> str:
        """Copy one of bpod-rig's example protocols into the protocol directory."""
        return self.add_protocol(EXAMPLE_PROTOCOL_DIR / name)

    def add_test_protocol(self, name: str) -> str:
        """Copy a protocol from ``tests/e2e/protocols`` into the protocol directory."""
        return self.add_protocol(TEST_PROTOCOL_DIR / name)

    def run(
        self,
        protocol: str,
        subject: str,
        *,
        protocol_args: str | None = None,
        extra_args: Sequence[str] = (),
    ) -> ProtocolRun:
        """Run ``bpod run <protocol> <subject>`` on the target Bpod.

        Parameters
        ----------
        protocol
            Protocol name or path, as given to ``bpod run``.
        subject
            Subject identifier.
        protocol_args
            Passed on as ``--protocol-args``.
        extra_args
            More command line arguments for ``bpod run``.
        """
        args = ["run", protocol, subject]
        if self.port is not None:
            args += ["--port", self.port]
        if self.serial_number is not None:
            args += ["--serial-number", self.serial_number]
        if protocol_args is not None:
            args += ["--protocol-args", protocol_args]
        args += extra_args

        sessions = subject_dir(self.paths.data_dir, Path(protocol).stem, subject)
        before = set(sessions.iterdir()) if sessions.exists() else set()
        result = self._runner.invoke(self._app, args)
        if result.exception is not None and not isinstance(
            result.exception, SystemExit
        ):
            raise result.exception
        after = set(sessions.iterdir()) if sessions.exists() else set()

        new = after - before
        assert len(new) <= 1, f"one run made several session folders: {new}"
        return ProtocolRun(
            exit_code=result.exit_code,
            output=result.output,
            session_dir=new.pop() if new else None,
        )


@pytest.fixture(scope="class")
def rig(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Generator[TestRig, None, None]:
    """A Bpod system initialized as by ``bpod init``, in place of the machine's."""
    serial_number: str | None = request.config.getoption("--serial-number")
    serial_number = None if serial_number == "None" else serial_number
    port: str | None = request.config.getoption("--port")
    port = None if port == "None" else port

    base_dir = tmp_path_factory.mktemp("rig")
    with pytest.MonkeyPatch.context() as monkeypatch:
        # The machine-wide config that says where the Bpod folder is.
        system_config_dir = base_dir / "system"
        system_config_file = system_config_dir / "config.json"
        monkeypatch.setattr(startup, "SYSTEM_CONFIG_DIR", system_config_dir)
        monkeypatch.setattr(startup, "SYSTEM_CONFIG_FILE", system_config_file)
        monkeypatch.setattr(bpod_rig.config, "SYSTEM_CONFIG_FILE", system_config_file)

        result = startup.initialize_bpod_system(
            choices=_InitChoices(base_dir / "Bpod"),
            default_bpod_path=base_dir / "Bpod",
            logger=_InitLogger(),
        )
        assert result.state == startup.InitState.COMPLETED, result.message

        yield TestRig(get_settings(), port, serial_number)
