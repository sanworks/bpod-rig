"""Resolve and launch protocol scripts as subprocesses."""

import os
import shlex
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from bpod_rig.protocols.manager import ProtocolManager
from bpod_rig.session import ENV_SESSION_DIR

# Environment variables read by ``bpod_core.bpod.Bpod.__init__``. They override the
# arguments the protocol passes to ``Bpod()``. Keep in sync with bpod-core; a test
# checks that bpod-core still reads these names.
ENV_PORT = "BPOD_OVERRIDE_PORT"
ENV_SERIAL_NUMBER = "BPOD_OVERRIDE_SERIAL_NUMBER"


def resolve_protocol(protocol: str, protocol_dir: Callable[[], Path]) -> Path:
    """Resolve a protocol name or path to a protocol file.

    Parameters
    ----------
    protocol
        Path to a ``.py`` file, or the name of a protocol in the protocol directory
        (see :meth:`ProtocolManager.find_protocol_file`).
    protocol_dir
        Returns the protocol directory.
        Only called when ``protocol`` is not a path to a file.

    Returns
    -------
        The protocol file.

    Raises
    ------
    FileNotFoundError
        If no matching protocol is found.
    ValueError
        If the name matches multiple protocols.
    """
    path = Path(protocol)
    if path.suffix == ".py" and path.is_file():
        return path
    return ProtocolManager(protocol_dir()).find_protocol_file(protocol)


def build_bpod_env(
    port: str | None = None,
    serial_number: int | str | None = None,
    base_env: Mapping[str, str] | None = None,
    session_dir: Path | None = None,
) -> dict[str, str]:
    """Build the environment for a protocol process.

    Parameters
    ----------
    port
        Serial port of the Bpod, exported as ``BPOD_OVERRIDE_PORT``.
    serial_number
        Serial number of the Bpod, exported as ``BPOD_OVERRIDE_SERIAL_NUMBER``.
    base_env
        Environment to extend. Defaults to the current process' environment.
    session_dir
        Session folder, exported as ``BPOD_RIG_SESSION_DIR``.

    Returns
    -------
        A new environment; ``base_env`` is not modified.
    """
    env = dict(os.environ if base_env is None else base_env)
    if port is not None:
        env[ENV_PORT] = port
    if serial_number is not None:
        env[ENV_SERIAL_NUMBER] = str(serial_number)
    if session_dir is not None:
        env[ENV_SESSION_DIR] = str(session_dir)
    return env


def build_command(protocol_path: Path, protocol_args: str | None = None) -> list[str]:
    """Build the command line that runs a protocol with the current interpreter."""
    return [
        sys.executable,
        str(protocol_path),
        *shlex.split(protocol_args or ""),  # split into list
    ]


def run_protocol(
    protocol_path: Path,
    *,
    port: str | None = None,
    serial_number: int | str | None = None,
    session_dir: Path | None = None,
    protocol_args: str | None = None,
) -> int:
    """Run a protocol in a subprocess and wait for it to finish.

    Parameters
    ----------
    protocol_path
        Path to the protocol file.
    port
        Serial port of the Bpod, exported as ``BPOD_OVERRIDE_PORT``.
    serial_number
        Serial number of the Bpod, exported as ``BPOD_OVERRIDE_SERIAL_NUMBER``.
    session_dir
        Session folder, exported as ``BPOD_RIG_SESSION_DIR``.
    protocol_args
        Additional arguments to pass to the protocol script. Will be split into a list
        using :func:`shlex.split`.

    Returns
    -------
        The protocol's exit code.
    """
    result = subprocess.run(  # noqa: S603
        build_command(protocol_path, protocol_args),
        env=build_bpod_env(port, serial_number, session_dir=session_dir),
        check=False,
    )
    return result.returncode
