"""Pause, resume and stop a running protocol."""

import threading
from typing import Any

from bpod_core.bpod import Bpod

from bpod_rig.client import SessionClient
from bpod_rig.plugins.base import Plugin


class Control(Plugin):
    """Lets another process pause, resume and stop the protocol.

    The protocol decides when it can be interrupted: call :meth:`checkpoint` at the
    start of each trial. A pause or stop takes effect there.
    The Bpod runs one trial ahead, so the running trial and
    the one queued behind it still finish.
    call ``bpod.wait()`` before the checkpoint to leave only the running one.
    A forced stop also aborts the running trial.

    Every session has one built in, as ``session.control``.

    Examples
    --------
    ::

        session = start_bpod_session(bpod)
        for trial in range(100):
            if session.control.checkpoint():  # waits while paused
                break  # told to stop
            ...
    """

    name = "control"

    def __init__(self) -> None:
        self._bpod: Bpod | None = None
        self._paused = False
        self._stop_requested = False
        self._changed = threading.Condition()

    def attach(self, bpod: Bpod) -> None:
        self._bpod = bpod

    @property
    def stop_requested(self) -> bool:
        """Whether a stop has been asked for."""
        return self._stop_requested

    def checkpoint(self) -> bool:
        """Wait while paused. Return whether the protocol should stop."""
        with self._changed:
            while self._paused and not self._stop_requested:
                # Wake up now and then: on Windows an untimed wait ignores Ctrl+C.
                self._changed.wait(0.25)
            return self._stop_requested

    def handle(self, op: str, data: Any) -> dict[str, bool]:  # noqa: ANN401, ARG002
        """``pause``, ``resume``, ``stop`` or ``force_stop``."""
        if op not in ("pause", "resume", "stop", "force_stop"):
            raise ValueError(f"Unknown operation {op!r}")
        with self._changed:
            if op == "pause":
                self._paused = True
            elif op == "resume":
                self._paused = False
            else:
                self._stop_requested = True
            self._changed.notify_all()
        if op == "force_stop" and self._bpod is not None:
            self._bpod.stop_state_machine()
        return {"ok": True}


class ControlClient(SessionClient):
    """Pause, resume and stop a protocol from another process.

    Examples
    --------
    ::

        with ControlClient(serial_number="1234") as client:
            client.pause()
            client.resume()
            client.stop()
    """

    def pause(self) -> None:
        """Pause the protocol at its next checkpoint."""
        self.request(Control.name, "pause")

    def resume(self) -> None:
        """Resume a paused protocol."""
        self.request(Control.name, "resume")

    def stop(self, *, force: bool = False) -> None:
        """Stop the protocol. With ``force``, also abort the running trial."""
        self.request(Control.name, "force_stop" if force else "stop")
