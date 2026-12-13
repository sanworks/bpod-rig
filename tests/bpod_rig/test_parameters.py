"""Tests for the Parameters plugin."""

from typing import Literal

import pytest
from pydantic import BaseModel, Field, ValidationError, model_validator

from bpod_rig.plugins import Parameters


class Settings(BaseModel):
    reward_ms: float = Field(default=30, ge=0, le=100, description="Valve open time")
    level: Literal["BothCorrect", "2AFC"] = "2AFC"
    punish_sound: bool = True


class Window(BaseModel):
    start: int = 1
    stop: int = 5

    @model_validator(mode="after")
    def _ordered(self) -> "Window":
        if self.stop < self.start:
            raise ValueError("stop is before start")
        return self


def test_sync_returns_the_starting_settings() -> None:
    settings = Settings()
    assert Parameters(settings).sync() is settings


def test_schema_describes_the_fields() -> None:
    schema = Parameters(Settings()).handle("schema", None)
    assert set(schema["properties"]) == {"reward_ms", "level", "punish_sound"}
    assert schema["properties"]["reward_ms"]["maximum"] == 100
    assert schema["properties"]["level"]["enum"] == ["BothCorrect", "2AFC"]


def test_an_edit_reaches_the_protocol_at_the_next_sync() -> None:
    parameters = Parameters(Settings())
    parameters.handle("set", {"name": "reward_ms", "value": 25})
    assert parameters.handle("values", None)["reward_ms"] == 25  # the GUI sees it now
    settings = parameters.sync()  # the protocol takes it here
    assert settings.reward_ms == 25
    assert settings.level == "2AFC"


def test_the_protocol_keeps_its_settings_between_syncs() -> None:
    parameters = Parameters(Settings())
    first = parameters.sync()
    parameters.handle("set", {"name": "reward_ms", "value": 25})
    assert first.reward_ms == 30  # an edit never changes settings already handed out
    assert parameters.sync().reward_ms == 25
    assert parameters.sync().reward_ms == 25


def test_edits_add_up() -> None:
    parameters = Parameters(Settings())
    parameters.handle("set", {"name": "reward_ms", "value": 25})
    parameters.handle("set", {"name": "punish_sound", "value": False})
    settings = parameters.sync()
    assert (settings.reward_ms, settings.punish_sound) == (25, False)


@pytest.mark.parametrize(
    ("name", "value"),
    [("reward_ms", 500), ("reward_ms", "lots"), ("level", "easy")],
)
def test_bad_values_are_rejected_and_change_nothing(name: str, value: object) -> None:
    parameters = Parameters(Settings())
    with pytest.raises(ValidationError):
        parameters.handle("set", {"name": name, "value": value})
    assert parameters.sync() == Settings()


def test_unknown_setting_is_rejected() -> None:
    with pytest.raises(ValueError, match="nothing"):
        Parameters(Settings()).handle("set", {"name": "nothing", "value": 1})


def test_rules_between_fields_are_kept() -> None:
    parameters = Parameters(Window())
    with pytest.raises(ValidationError, match="before start"):
        parameters.handle("set", {"name": "stop", "value": 0})


def test_unknown_operation_raises() -> None:
    with pytest.raises(ValueError, match="Unknown operation"):
        Parameters(Settings()).handle("explode", None)


class TestPlainDict:
    def test_sync_returns_a_dict(self) -> None:
        parameters = Parameters({"reward_ms": 30.0, "punish_sound": True})
        assert parameters.sync() == {"reward_ms": 30.0, "punish_sound": True}

    def test_schema_follows_the_types_of_the_values(self) -> None:
        schema = Parameters({"a": 1.5, "b": 2, "c": True, "d": "x"}).handle(
            "schema", None
        )
        types = {name: field["type"] for name, field in schema["properties"].items()}
        assert types == {"a": "number", "b": "integer", "c": "boolean", "d": "string"}

    def test_an_edit_reaches_the_protocol_at_the_next_sync(self) -> None:
        parameters = Parameters({"reward_ms": 30.0, "punish_sound": True})
        parameters.handle("set", {"name": "reward_ms", "value": 25})
        assert parameters.sync() == {"reward_ms": 25.0, "punish_sound": True}

    def test_edits_do_not_change_a_dict_already_handed_out(self) -> None:
        parameters = Parameters({"reward_ms": 30.0})
        first = parameters.sync()
        parameters.handle("set", {"name": "reward_ms", "value": 25})
        assert first == {"reward_ms": 30.0}
        first["reward_ms"] = 99  # the protocol may do what it likes with its copy
        assert parameters.sync() == {"reward_ms": 25.0}

    @pytest.mark.parametrize(
        ("name", "value"), [("reward_ms", "lots"), ("count", 2.5), ("nothing", 1)]
    )
    def test_a_value_of_the_wrong_type_is_rejected(
        self, name: str, value: object
    ) -> None:
        parameters = Parameters({"reward_ms": 30.0, "count": 3})
        with pytest.raises(ValueError):
            parameters.handle("set", {"name": name, "value": value})
        assert parameters.sync() == {"reward_ms": 30.0, "count": 3}

    def test_other_types_need_a_model(self) -> None:
        with pytest.raises(TypeError, match="pydantic model"):
            Parameters({"rates": [1, 2]})
