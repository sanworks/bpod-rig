"""Attach to a running session from another process, such as a GUI."""

from pathlib import Path
from types import TracebackType
from typing import Any

from bpod_core.ipc import ServiceClient
from typing_extensions import Self

# Not "bpod": that is bpod-core's Bpod service.
SERVICE_TYPE = "bpod-rig-session"


class SessionClient:
    """Attach to a running session on this machine.

    Parameters
    ----------
    serial_number
        Serial number of the Bpod the session runs on. Give this or ``session_dir`` if
        more than one session may be running: without a filter, the first session found
        is used.
    session_dir
        The session folder.
    timeout
        Seconds to wait for a matching session.

    Raises
    ------
    TimeoutError
        If no matching session is found within ``timeout``.
    """

    def __init__(
        self,
        *,
        serial_number: str | None = None,
        session_dir: Path | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._client = ServiceClient(
            service_type=SERVICE_TYPE,
            txt_properties={
                "serial_number": serial_number,
                "session_dir": None if session_dir is None else str(session_dir),
            },
            discovery_timeout=timeout,
            remote=False,
        )

    def request(self, plugin: str, op: str, data: Any = None) -> Any:  # noqa: ANN401
        """Send a request to a plugin of the session and return its answer.

        Raises
        ------
        bpod_core.ipc.RemoteError
            If the session has no such plugin, or the plugin raises.
        """
        return self._client.request({"plugin": plugin, "op": op, "data": data})

    def close(self) -> None:
        """Disconnect from the session."""
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()
