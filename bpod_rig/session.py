"""Create and load the session folder handed to a protocol."""

import datetime as dt
import importlib.metadata
import os
import platform
import socket
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Final

from bpod_core.bpod import Bpod
from pydantic import BaseModel, Field

from bpod_rig import __version__, defaults
from bpod_rig.IO import json_handler
from bpod_rig.log import get_logger
from bpod_rig.plugins import Control, Plugin
from bpod_rig.service import SessionService
from bpod_rig.subjects import subject_dir

logger = get_logger(__name__)


class SessionError(Exception):
    """A session folder could not be created or found."""


def _read_config_file(session_dir: Path, file_name: str) -> str:
    """Read a file from the ``config`` folder of a session folder."""
    return json_handler.read_json(session_dir / defaults.CONFIG_DIR_NAME / file_name)


def _write_config_file(session_dir: Path, file_name: str, content: str) -> Path:
    """Write a file into the ``config`` folder of a session folder, creating it."""
    config_dir = session_dir / defaults.CONFIG_DIR_NAME
    config_dir.mkdir(exist_ok=True)
    return json_handler.write_json(content, config_dir, Path(file_name).stem)


class SessionConfig(BaseModel):
    """Configuration loaded into every protocol."""

    protocol: Annotated[str, Field(description="Name of the protocol.")]
    protocol_path: Annotated[Path, Field(description="Path to the protocol file.")]
    subject: Annotated[str, Field(description="Subject identifier.")]
    start_time: Annotated[
        dt.datetime, Field(description="When the session was created.")
    ]
    port: Annotated[
        str | None, Field(description="Serial port of the Bpod, if specified.")
    ] = None
    serial_number: Annotated[
        str | None, Field(description="Serial number of the Bpod, if specified.")
    ] = None

    @classmethod
    def new(
        cls,
        protocol_path: Path,
        subject: str,
        *,
        port: str | None = None,
        serial_number: int | str | None = None,
        now: dt.datetime | None = None,
    ) -> "SessionConfig":
        """Build the configuration of a session that starts now.

        Parameters
        ----------
        protocol_path
            Path to the protocol file. The file's stem is used as the protocol name.
        subject
            Subject identifier.
        port
            Serial port of the Bpod.
        serial_number
            Serial number of the Bpod.
        now
            Session start time. Defaults to the current local time.
        """
        return cls(
            protocol=protocol_path.stem,
            protocol_path=protocol_path.absolute(),
            subject=subject,
            start_time=(now or dt.datetime.now()).astimezone(),
            port=port,
            serial_number=None if serial_number is None else str(serial_number),
        )

    @classmethod
    def load(cls, session_dir: Path) -> "SessionConfig":
        """Read the configuration from ``config/session.json`` in a session folder.

        Raises
        ------
        FileNotFoundError
            If the session folder has no ``config/session.json``.
        pydantic.ValidationError
            If the file is not a valid session configuration.
        """
        return cls.model_validate_json(
            _read_config_file(session_dir, defaults.SESSION_FILE_NAME)
        )

    def save(self, session_dir: Path) -> Path:
        """Write the configuration to ``config/session.json`` in a session folder.

        Returns
        -------
            The path of the written file.
        """
        return _write_config_file(
            session_dir, defaults.SESSION_FILE_NAME, self.model_dump_json(indent=2)
        )

    @property
    def session_name(self) -> str:
        """The name of the session.

        The name follows Bpod_Gen2's data file names, except that the timestamp keeps
        the ``T`` between date and time (ISO 8601 basic format) where Gen2 uses ``_``.

        Returns
        -------
            ``<subject>_<protocol>_<YYYYMMDDTHHMMSS>``, e.g.
            ``mouse7_stage1_20261212T154631``.
        """
        started = self.start_time.strftime(defaults.SESSION_TIME_FORMAT)
        return f"{self.subject}_{self.protocol}_{started}"

    def get_session_dir(self, data_dir: Path) -> Path:
        """Return the standard folder of this session.

        Parameters
        ----------
        data_dir
            Directory holding all session data.

        Returns
        -------
            ``<data_dir>/<protocol>/<subject>/<session name>``. The folder is not
            created (see :func:`create_session_folder`).

        Raises
        ------
        ValueError
            If the subject is not usable as a folder name.
        """
        return subject_dir(data_dir, self.protocol, self.subject) / self.session_name


class MachineInfo(BaseModel):
    """Information about the machine, software and Bpod that ran the session."""

    hostname: Annotated[str, Field(description="Network name of the machine.")]
    platform: Annotated[
        str, Field(description="Operating system and version, e.g. 'macOS-15.1-arm64'.")
    ]
    python_version: Annotated[
        str,
        Field(description="Version of the Python interpreter running the protocol."),
    ]
    bpod_rig_version: Annotated[
        str, Field(description="Version of bpod-rig that ran the session.")
    ]
    bpod_core_version: Annotated[
        str, Field(description="Version of bpod-core that ran the session.")
    ]
    port: Annotated[str, Field(description="Serial port the Bpod is connected to.")]
    serial_number: Annotated[str, Field(description="Serial number of the Bpod.")]

    @classmethod
    def collect(cls, bpod: Bpod) -> "MachineInfo":
        """Collect information about the current machine and the connected Bpod."""
        return cls(
            hostname=socket.gethostname(),
            platform=platform.platform(),
            python_version=sys.version.split()[0],
            bpod_rig_version=__version__,
            bpod_core_version=importlib.metadata.version("bpod-core"),
            port=bpod.port,
            serial_number=str(bpod.serial_number),
        )

    @classmethod
    def load(cls, session_dir: Path) -> "MachineInfo":
        """Read the information from ``config/machine.json`` in a session folder.

        Raises
        ------
        FileNotFoundError
            If the session folder has no ``config/machine.json``.
        pydantic.ValidationError
            If the file is not valid machine information.
        """
        return cls.model_validate_json(
            _read_config_file(session_dir, defaults.MACHINE_FILE_NAME)
        )

    def save(self, session_dir: Path) -> Path:
        """Write the information to ``config/machine.json`` in a session folder.

        Returns
        -------
            The path of the written file.
        """
        return _write_config_file(
            session_dir, defaults.MACHINE_FILE_NAME, self.model_dump_json(indent=2)
        )


def create_session_folder(session_dir: Path, config: SessionConfig) -> Path:
    """Create a session folder and write its configuration.

    The folder can be anywhere. See :meth:`SessionConfig.get_session_dir` for the
    standard location.

    Parameters
    ----------
    session_dir
        The session folder to create. Its parents are created as needed.
    config
        The session configuration, written to ``config/session.json``.

    Returns
    -------
        The session folder, ``session_dir``.

    Raises
    ------
    SessionError
        If the session folder already exists.
    """
    if session_dir.exists():
        raise SessionError(f"Session folder {session_dir} already exists.")

    # Write config files
    config_dir = session_dir / defaults.CONFIG_DIR_NAME
    config_dir.mkdir(parents=True)
    protocol_copy_path = config_dir / config.protocol_path.name
    protocol_copy_path.write_bytes(config.protocol_path.read_bytes())
    config.save(session_dir)
    return session_dir


class BpodSession:
    """The session of a running protocol.

    Create it once near the top of a protocol. It loads the session configuration
    that ``bpod run`` wrote to the session folder, connects to the Bpod if one is
    not given, and records details of the machine and Bpod in
    ``config/machine.json``.

    It also starts the session's service, which lets other processes, such as
    ``bpod session pause`` or a GUI panel, find the session and talk to its plugins.

    The session folder is found through ``BPOD_RIG_SESSION_DIR``, which ``bpod run``
    sets, so a protocol can only create a session when launched with ``bpod run``.

    Parameters
    ----------
    bpod
        The Bpod the protocol runs on. If omitted, ``Bpod()`` is called with its
        default arguments. Either way, the port and serial number given to
        ``bpod run`` take priority over those the protocol passes to ``Bpod()``.
    plugins
        Extra plugins to enable for this session, such as
        :class:`~bpod_rig.plugins.Parameters`. ``Control`` is always included and
        must not be given again.

    Raises
    ------
    SessionError
        If ``BPOD_RIG_SESSION_DIR`` is not set, i.e. the protocol was not started
        with ``bpod run``.
    ValueError
        If two plugins have the same name.
    FileNotFoundError
        If the session folder has no ``config/session.json``.
    pydantic.ValidationError
        If ``config/session.json`` is not a valid session configuration.

    Examples
    --------
    >>> from bpod_core.bpod import Bpod
    >>> from bpod_rig.session import BpodSession
    >>> bpod = Bpod()
    >>> session = BpodSession(bpod)
    >>> session.config.subject
    'mouse01'
    """

    session_dir: Final[Path]
    """The session folder, which holds everything recorded for this session."""

    config: Final[SessionConfig]
    """The configuration loaded from ``config/session.json``.

    Includes the protocol, subject and start time.
    """

    bpod: Final[Bpod]
    """The connected Bpod the protocol is running on."""

    control: Final[Control]
    """Lets other processes pause and stop the protocol.

    Call ``control.checkpoint()`` at the start of each trial::

        for trial in range(100):
            if session.control.checkpoint():  # waits while paused
                break  # told to stop
            ...
    """

    service: Final[SessionService]
    """Lets other processes reach the session's plugins."""

    def __init__(
        self, bpod: Bpod | None = None, *, plugins: Sequence[Plugin] = ()
    ) -> None:
        # set prior to protocol launch
        env_value = os.environ.get(defaults.ENV_SESSION_DIR)
        if not env_value:
            raise SessionError(
                f"No session folder: {defaults.ENV_SESSION_DIR} is not set. "
                "Start the protocol with `bpod run`."
            )
        session_dir = Path(env_value)
        if not session_dir.is_dir():
            raise SessionError(
                f"Session folder {session_dir} does not exist or is not a directory."
            )
        logger.debug(
            "Session folder from %s: %s", defaults.ENV_SESSION_DIR, session_dir
        )
        config = SessionConfig.load(session_dir)
        if bpod is None:
            # after the config is read, so a bad session folder fails before connecting
            logger.debug("No Bpod given: connecting to Bpod() with default arguments.")
            bpod = Bpod()
        MachineInfo.collect(bpod).save(session_dir)
        # Always use the control plugin
        control = Control()
        all_plugins = [control, *plugins]
        for plugin in all_plugins:
            plugin.attach(bpod)
        service = SessionService(
            session_dir,
            name=session_dir.name,
            properties={
                "serial_number": str(bpod.serial_number),
                "subject": config.subject,
                "protocol": config.protocol,
            },
            plugins=all_plugins,
        )

        self.session_dir = session_dir
        self.config = config
        self.bpod = bpod
        self.control = control
        self.service = service

    @property
    def config_dir(self) -> Path:
        """The ``config`` folder inside the session folder.

        Holds ``session.json`` and ``machine.json``.
        """
        return self.session_dir / defaults.CONFIG_DIR_NAME

    @property
    def machine_info(self) -> MachineInfo:
        """Information about the machine, software and Bpod that ran the session.

        Loaded from ``config/machine.json``.
        """
        return MachineInfo.load(self.session_dir)

    def save_data(self, trial: int, data: None) -> None:
        raise NotImplementedError("Saving of trial data not yet implemented.")
