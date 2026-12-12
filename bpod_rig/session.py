"""Create and load the session folder handed to a protocol."""

import datetime
import importlib.metadata
import os
import platform
import re
import socket
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from bpod_core.bpod import Bpod
from pydantic import BaseModel, Field

from bpod_rig import __version__
from bpod_rig.defaults import SESSION_TIME_FORMAT
from bpod_rig.IO import json_handler

# Environment variable holding the path of the session folder of a protocol process.
ENV_SESSION_DIR = "BPOD_RIG_SESSION_DIR"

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


def session_name(subject: str, protocol: str, started: datetime.datetime) -> str:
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
    data_dir: Path, protocol: str, subject: str, started: datetime.datetime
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
    started: Annotated[
        datetime.datetime, Field(description="When the session was created.")
    ]
    port: Annotated[
        str | None, Field(description="Serial port of the Bpod, if specified.")
    ] = None
    serial_number: Annotated[
        str | None, Field(description="Serial number of the Bpod, if specified.")
    ] = None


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


def create_session_folder(
    data_dir: Path,
    protocol_path: Path,
    subject: str,
    *,
    port: str | None = None,
    serial_number: int | str | None = None,
    now: datetime.datetime | None = None,
) -> Path:
    """Create a timestamped session folder and write its configuration.

    Parameters
    ----------
    data_dir
        Directory holding all session data.
    protocol_path
        Path to the protocol file. The file's stem is used as the protocol name.
    subject
        Subject identifier. Must be usable as a folder name.
    port
        Serial port of the Bpod.
    serial_number
        Serial number of the Bpod.
    now
        Session start time. Defaults to the current local time.

    Returns
    -------
        The session folder.

    Raises
    ------
    ValueError
        If the subject is not a valid folder name (see :func:`validate_subject`).
    SessionError
        If the session folder already exists.
    """
    started = (now or datetime.datetime.now()).astimezone()
    config = SessionConfig(
        protocol=protocol_path.stem,
        protocol_path=protocol_path.absolute(),
        subject=subject,
        started=started,
        port=port,
        serial_number=None if serial_number is None else str(serial_number),
    )
    session_dir = session_dir_for(data_dir, config.protocol, config.subject, started)
    config_dir = session_dir / CONFIG_DIR_NAME
    try:
        config_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as e:
        raise SessionError(f"Session folder {session_dir} already exists.") from e

    json_handler.write_json(config.model_dump_json(indent=2), config_dir, "session")
    return session_dir


@dataclass(frozen=True)
class BpodSession:
    """A session as seen by a running protocol."""

    session_dir: Path
    """The session folder."""

    config: SessionConfig
    """The configuration loaded from ``config/session.json``."""

    @property
    def config_dir(self) -> Path:
        """The folder holding the session's configuration files."""
        return self.session_dir / CONFIG_DIR_NAME

    def save_data(self, trial: int, data: None) -> None:
        raise NotImplementedError("Saving of trial data not yet implemented.")


def start_bpod_session(bpod: Bpod, session_dir: Path | None = None) -> BpodSession:
    """Start this protocol's session: load its configuration and record the machine.

    Writes ``config/machine.json`` with the machine, software versions and the port and
    serial number of ``bpod``. These are only known once the Bpod is connected, which
    is why this runs inside the protocol rather than when the session folder is
    created. A session that is started again has its ``machine.json`` overwritten.

    Parameters
    ----------
    bpod
        The connected Bpod the protocol is running on.
    session_dir
        The session folder. Defaults to the one named by the
        ``BPOD_RIG_SESSION_DIR`` environment variable, which should automatically be
        set.

    Returns
    -------
        The session, including its configuration.

    Raises
    ------
    SessionError
        If no session folder is given and the environment variable is not set.
    FileNotFoundError
        If the session folder has no configuration.
    """
    if session_dir is None:
        env_value = os.environ.get(ENV_SESSION_DIR)
        if not env_value:
            raise SessionError(
                f"No session folder: {ENV_SESSION_DIR} is not set. Start the protocol "
                "with `bpod run`, or pass the session folder explicitly."
            )
        session_dir = Path(env_value)
    config_dir = session_dir / CONFIG_DIR_NAME
    config = SessionConfig.model_validate_json(
        json_handler.read_json(config_dir / SESSION_FILE_NAME)
    )
    json_handler.write_json(
        MachineInfo.collect(bpod).model_dump_json(indent=2), config_dir, "machine"
    )
    return BpodSession(session_dir=session_dir, config=config)
