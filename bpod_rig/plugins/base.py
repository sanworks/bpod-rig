"""The base class of plugins."""

from abc import ABC, abstractmethod
from typing import Any, ClassVar

from bpod_core.bpod import Bpod


class Plugin(ABC):
    """Base class of plugins.

    A plugin is declared by passing an instance to ``start_bpod_session``. Other
    processes talk to it through the session's service, which hands their requests
    to :meth:`handle`.
    """

    name: ClassVar[str]
    """Name that requests are addressed to."""

    def attach(self, bpod: Bpod) -> None:  # noqa: B027  (optional hook)
        """Called when the session starts, with the Bpod the protocol runs on."""

    @abstractmethod
    def handle(self, op: str, data: Any) -> Any:  # noqa: ANN401
        """Answer a request from another process.

        Runs on the service's thread, not the protocol's. Whatever is returned must be
        encodable as MessagePack, e.g. dicts, lists, strings and numbers.
        """
