"""Let other processes, such as a GUI, talk to the plugins of a running session.

Built on bpod-core's ZeroMQ services: one request/reply channel, discovered on this
machine.
"""

import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import TracebackType
from typing import Any

from bpod_core.ipc import ServiceClient, ServiceHost
from typing_extensions import Self

from bpod_rig.plugins import Plugin

# Not "bpod": that is bpod-core's Bpod service.
SERVICE_TYPE = "bpod-rig-session"


class SessionService:
    """Serves a session's plugins to other processes.

    Parameters
    ----------
    session_dir
        The session folder; clients can find the session by it.
    name
        Name the service is advertised under.
    properties
        More properties clients can find the session by.
    plugins
        The plugins the protocol declared. Requests are handed to the one they name.
    """

    def __init__(
        self,
        session_dir: Path,
        *,
        name: str,
        properties: Mapping[str, str | None],
        plugins: Sequence[Plugin],
    ) -> None:
        self._plugins = {plugin.name: plugin for plugin in plugins}
        if len(self._plugins) != len(plugins):
            raise ValueError("Two plugins have the same name.")
        # pyright rejects ServiceHost's own default for request_type
        self._host: ServiceHost[dict[str, Any], Any] = ServiceHost(  # pyright: ignore[reportArgumentType]
            service_name=name,
            service_type=SERVICE_TYPE,
            request_handler=self._handle,
            properties={**properties, "session_dir": str(session_dir)},
            uuid=uuid.uuid5(uuid.NAMESPACE_URL, session_dir.resolve().as_uri()),
            remote=False,  # panels run on this machine
        )

    def close(self) -> None:
        """Stop serving."""
        self._host.close()

    def _handle(self, request: dict[str, Any]) -> Any:  # noqa: ANN401
        return self._plugins[request["plugin"]].handle(
            request["op"], request.get("data")
        )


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
