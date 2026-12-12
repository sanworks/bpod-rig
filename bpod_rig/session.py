"""Create and load the session folder handed to a protocol."""

import datetime as dt
import importlib.metadata
import os
import platform
import re
import socket
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, TypedDict

from bpod_core.bpod import Bpod
from pydantic import BaseModel, Field

from bpod_rig import __version__
from bpod_rig.defaults import SESSION_TIME_FORMAT
from bpod_rig.IO import json_handler
from bpod_rig.log import get_logger
from bpod_rig.plugins import Control, Plugin
from bpod_rig.service import SessionService

logger = get_logger(__name__)

# Environment variable holding the path of the session folder of a protocol process.
ENV_SESSION_DIR = "BPOD_RIG_SESSION_DIR"

# Environment variables used by bpod-core for Bpod().
# We test that these exist within Bpod.__init__ to maintain compatibility.
ENV_PORT = "BPOD_OVERRIDE_PORT"
ENV_SERIAL_NUMBER = "BPOD_OVERRIDE_SERIAL_NUMBER"

CONFIG_DIR_NAME = "config"
SESSION_FILE_NAME = "session.json"
MACHINE_FILE_NAME = "machine.json"

# The subject becomes a folder name: no separators, no leading dot.
_SUBJECT_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


class SessionError(Exception):
    """A session folder could not be created or found."""


# TODO: use in UI to validate subject registration
def validate_subject(subject: str) -> str:
    """Check that a subject identifier is usable as a folder name.

    Returns
    -------
        The subject, unchanged.

    Raises
    ------
    ValueError
        If the subject contains path separators, spaces or other unsafe characters,
        or starts with ``.`` or ``-``.
    """
    if not _SUBJECT_PATTERN.fullmatch(subject):
        raise ValueError(
            f"Invalid subject {subject!r}: use letters, digits, '_', '-' and '.', "
            "and don't start with '.' or '-'."
        )
    return subject


def subject_dir(data_dir: Path, protocol: str, subject: str) -> Path:
    """Return the folder holding all sessions of a subject on a protocol.

    Parameters
    ----------
    data_dir
        Directory holding all session data.
    protocol
        Name of the protocol.
    subject
        Subject identifier; validated with :func:`validate_subject`.

    Returns
    -------
        ``<data_dir>/<protocol>/<subject>``. The folder is not created.
    """
    return data_dir / protocol / validate_subject(subject)


def session_name(subject: str, protocol: str, started: dt.datetime) -> str:
    """Return the name of a session.

    The name follows Bpod_Gen2's data file names, except that the timestamp keeps the
    ``T`` between date and time (ISO 8601 basic format) where Gen2 uses ``_``.

    Returns
    -------
        ``<subject>_<protocol>_<YYYYMMDDTHHMMSS>``, e.g.
        ``mouse7_stage1_20261212T154631``.
    """
    return f"{subject}_{protocol}_{started.strftime(SESSION_TIME_FORMAT)}"


def session_dir_for(
    data_dir: Path, protocol: str, subject: str, started: dt.datetime
) -> Path:
    """Return the folder of the session of a subject on a protocol at a given time.

    Returns
    -------
        ``<data_dir>/<protocol>/<subject>/<session name>``. The folder is not created.
    """
    return subject_dir(data_dir, protocol, subject) / session_name(
        subject, protocol, started
    )


class SessionConfig(BaseModel):
    """Configuration loaded into every protocol."""

    protocol: Annotated[str, Field(description="Name of the protocol.")]
    protocol_path: Annotated[Path, Field(description="Path to the protocol file.")]
    subject: Annotated[str, Field(description="Subject identifier.")]
    started: Annotated[dt.datetime, Field(description="When the session was created.")]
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
            started=(now or dt.datetime.now()).astimezone(),
            port=port,
            serial_number=None if serial_number is None else str(serial_number),
        )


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


def create_session_folder(session_dir: Path, config: SessionConfig) -> Path:
    """Create a session folder and write its configuration.

    The folder can be anywhere. See :func:`session_dir_for` for the standard location.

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
    config_dir = session_dir / CONFIG_DIR_NAME
    config_dir.mkdir(parents=True)
    protocol_copy_path = config_dir / config.protocol_path.name
    protocol_copy_path.write_bytes(config.protocol_path.read_bytes())
    json_handler.write_json(config.model_dump_json(indent=2), config_dir, "session")
    return session_dir


@dataclass(frozen=True)
class BpodSession:
    """The session of a running protocol.

    Returned by :func:`start_bpod_session`: protocols shouldn't construct it themselves.
    """

    session_dir: Path
    """The session folder, which holds everything recorded for this session."""

    config: SessionConfig
    """The configuration loaded from ``config/session.json``.

    Includes the protocol, subject and start time.
    """

    bpod: Bpod
    """The connected Bpod the protocol is running on."""

    control: Control
    """Lets other processes pause and stop the protocol.

    Call ``control.checkpoint()`` at the start of each trial.

    >>> if control.checkpoint():
    ...     break  # told to stop
    """

    service: SessionService
    """Lets other processes reach the session's plugins."""

    def __post_init__(self) -> None:
        if not self.session_dir.exists():
            raise SessionError(f"Session folder {self.session_dir} does not exist.")
        if not self.session_dir.is_dir():
            raise SessionError(f"Session folder {self.session_dir} is not a directory.")

    @property
    def config_dir(self) -> Path:
        """The ``config`` folder inside the session folder.

        Holds ``session.json`` and ``machine.json``.
        """
        return self.session_dir / CONFIG_DIR_NAME

    @property
    def machine_info(self) -> MachineInfo:
        """Information about the machine, software and Bpod that ran the session.

        Loaded from ``config/machine.json``.
        """
        return MachineInfo.model_validate_json(
            json_handler.read_json(self.config_dir / MACHINE_FILE_NAME)
        )

    def save_data(self, trial: int, data: None) -> None:
        raise NotImplementedError("Saving of trial data not yet implemented.")

    def check_session_state(self) -> bool:
        """Check if the session is paused/stopped."""
        raise NotImplementedError("Session state checking not yet implemented.")

    def _register_plugin(self) -> None:
        # This is a private method because I expect the plugin to be:
        # myplugin = MyPlugin(session)
        raise NotImplementedError("Plugin registration not yet implemented.")


class SessionOverrides(TypedDict, total=False):
    """Internals of a session that ``bpod run`` fills in and tests may replace.

    Protocols should not need these; build the dict yourself only if you are
    deliberately overriding something.
    """

    session_dir: Path
    """The session folder, instead of the one named by ``BPOD_RIG_SESSION_DIR``."""


def start_bpod_session(
    bpod: Bpod | None = None,
    *,
    plugins: Sequence[Plugin] = (),
    _overrides: SessionOverrides | None = None,
) -> BpodSession:
    """Start the session of the running protocol.

    Call this once near the top of a protocol. It loads the session configuration
    that ``bpod run`` wrote to the session folder, connects to the Bpod if one is
    not given, and records details of the machine and Bpod in
    ``config/machine.json``.

    The session folder is found through ``BPOD_RIG_SESSION_DIR``, which ``bpod run``
    sets, so a protocol can only start a session when launched with ``bpod run``.

    Parameters
    ----------
    bpod
        The connected Bpod. Created for you if not given.
    plugins
        Extra plugins to enable for this session.
    _overrides
        Internal; replaces parts of the session that ``bpod run`` normally provides,
        mainly for tests. See :class:`SessionOverrides`.

    Returns
    -------
        The session, holding its folder, configuration and Bpod.

    Raises
    ------
    SessionError
        If ``BPOD_RIG_SESSION_DIR`` is not set, i.e. the protocol was not started
        with ``bpod run``.
    FileNotFoundError
        If the session folder has no ``config/session.json``.
    pydantic.ValidationError
        If ``config/session.json`` is not a valid session configuration.

    Examples
    --------
    >>> from bpod_core.bpod import Bpod
    >>> from bpod_rig.session import start_bpod_session
    >>> bpod = Bpod()
    >>> session = start_bpod_session(bpod)
    >>> session.config.subject
    'mouse01'
    """
    overrides = _overrides or {}
    session_dir = overrides.get("session_dir")
    if session_dir is None:
        # this is set prior to hand-off of the protocol process
        env_value = os.environ.get(ENV_SESSION_DIR)
        if not env_value:
            raise SessionError(
                f"No session folder: {ENV_SESSION_DIR} is not set. "
                "Start the protocol with `bpod run`."
            )
        session_dir = Path(env_value)
        logger.debug("Session folder from %s: %s", ENV_SESSION_DIR, session_dir)
    config_dir = session_dir / CONFIG_DIR_NAME
    config = SessionConfig.model_validate_json(
        json_handler.read_json(config_dir / SESSION_FILE_NAME)
    )
    if bpod is None:
        # after the config is read, so a bad session folder fails before connecting
        logger.debug("No Bpod given: connecting to Bpod() with default arguments.")
        bpod = Bpod()
    json_handler.write_json(
        MachineInfo.collect(bpod).model_dump_json(indent=2), config_dir, "machine"
    )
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

    return BpodSession(
        session_dir=session_dir,
        config=config,
        bpod=bpod,
        control=control,
        service=service,
    )
