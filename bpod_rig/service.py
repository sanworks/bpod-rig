"""Serve the plugins of a running session to other processes, such as a GUI.

Built on bpod-core's ZeroMQ services: one request/reply channel, discovered on this
machine. Other processes attach with :class:`bpod_rig.client.SessionClient`.
"""

import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from bpod_core.ipc import ServiceHost

from bpod_rig import defaults
from bpod_rig.plugins import Plugin


class SessionService:
    """Serves a session's plugins to other processes.

    Parameters
    ----------
    session_dir
        The session folder; clients can find the session by it.
    name
        Name the service is advertised under.
    properties
        More properties clients can find the session by. The names of the plugins are
        advertised as ``plugins``, comma-separated.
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
            service_type=defaults.SESSION_SERVICE_TYPE,
            request_handler=self._handle,
            properties={
                **properties,
                "session_dir": str(session_dir),
                "plugins": ",".join(self._plugins),
            },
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
