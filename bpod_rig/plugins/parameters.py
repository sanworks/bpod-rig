"""Settings the user can change while the protocol runs."""

import threading
from collections.abc import Mapping
from typing import Any, Generic, TypeVar, cast

from pydantic import BaseModel, create_model

from bpod_rig.client import SessionClient
from bpod_rig.plugins.base import Plugin

Settings = TypeVar("Settings", bound="BaseModel | dict[str, Any]")

_PLAIN_TYPES = (bool, int, float, str)


def _model_from(values: Mapping[str, Any]) -> BaseModel:
    """Make a model whose fields have the types of ``values``."""
    fields: dict[str, Any] = {}
    for name, value in values.items():
        if type(value) not in _PLAIN_TYPES:
            raise TypeError(
                f"Setting {name!r} is a {type(value).__name__}. A plain dict can hold "
                "bool, int, float and str; use a pydantic model for anything else."
            )
        fields[name] = (type(value), value)
    return create_model("Settings", **fields)()


class Parameters(Plugin, Generic[Settings]):
    """Settings a GUI can edit while the protocol runs.

    Give it a dict of starting values. The type of each value decides the control the
    GUI shows. For menus or limits, give it a pydantic model instead.

    Examples
    --------
    ::

        parameters = Parameters({"reward_ms": 30.0, "punish_sound": True})
        session = start_bpod_session(bpod, plugins=[parameters])
        for trial in range(100):
            settings = parameters.sync()  # includes edits made since last trial
            ...
    """

    name = "parameters"

    def __init__(self, settings: Settings) -> None:
        self._plain = not isinstance(settings, BaseModel)
        self._current: BaseModel = (
            _model_from(cast("dict[str, Any]", settings))
            if self._plain
            else cast("BaseModel", settings)
        )
        self._edited: BaseModel | None = None
        self._lock = threading.Lock()

    def sync(self) -> Settings:
        """Return the settings to use now, including edits made since the last call.

        This is a dict if you gave a dict, and a model if you gave a model.
        """
        with self._lock:
            if self._edited is not None:
                self._current, self._edited = self._edited, None
            current = self._current
        return cast("Settings", current.model_dump() if self._plain else current)

    def handle(self, op: str, data: Any) -> Any:  # noqa: ANN401
        """``schema``, ``values`` or ``set``."""
        with self._lock:
            latest = self._current if self._edited is None else self._edited
            if op == "schema":
                return type(latest).model_json_schema()
            if op == "values":
                return latest.model_dump(mode="json")
            if op == "set":
                name = data["name"]
                if name not in type(latest).model_fields:
                    raise ValueError(f"No setting named {name!r}")
                values = {**latest.model_dump(mode="json"), name: data["value"]}
                # checks the whole model, so rules between fields are kept
                self._edited = type(latest).model_validate(values)
                return self._edited.model_dump(mode="json")
        raise ValueError(f"Unknown operation {op!r}")


class ParametersClient(SessionClient):
    """Read and change the settings of a running protocol from another process.

    Examples
    --------
    ::

        with ParametersClient(serial_number="1234") as client:
            schema = client.schema()  # JSON schema: build the form from this
            client.set("reward_ms", 25)
    """

    def schema(self) -> dict[str, Any]:
        """Describe the settings as a JSON schema."""
        return self.request(Parameters.name, "schema")

    def values(self) -> dict[str, Any]:
        """Return the current settings, including edits the protocol hasn't used yet."""
        return self.request(Parameters.name, "values")

    def set(self, name: str, value: Any) -> dict[str, Any]:  # noqa: ANN401
        """Change one setting and return all settings as they now are.

        Raises
        ------
        bpod_core.ipc.RemoteError
            If the name is unknown or the value is not allowed.
        """
        return self.request(Parameters.name, "set", {"name": name, "value": value})
