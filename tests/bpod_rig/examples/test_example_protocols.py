"""Check that every example protocol runs to the end and builds valid state machines.

No hardware is involved: ``Bpod`` is a mock. This does not compile for a real Bpod, so
it cannot tell whether a channel name such as ``LED1`` exists on a given rig. It does
catch protocols that raise, and state machines that bpod-core rejects while they are
being built.
"""

import importlib.util
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
from bpod_core.bpod import Bpod
from bpod_core.fsm import StateMachine

from bpod_rig import defaults, examples
from bpod_rig.session import SessionConfig, create_session_folder

PROTOCOLS = sorted(
    path
    for path in (Path(examples.__file__).parent / "protocols").glob("*/*.py")
    if path.name != "__init__.py"
)


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(params=PROTOCOLS, ids=lambda path: path.stem)
def run_example(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Mock]:
    """Run an example protocol's ``main()`` against a mock Bpod.

    Returns the protocol file and the mock, which recorded the calls made on it.
    """
    path: Path = request.param
    bpod = Mock(spec=Bpod, port="/dev/ttyACM0", serial_number="1234")

    # what ``bpod run`` does before it starts the protocol
    session_dir = create_session_folder(
        tmp_path / "session", SessionConfig.new(path, "s1")
    )
    monkeypatch.setenv(defaults.ENV_SESSION_DIR, str(session_dir))

    # patched before loading, so that ``from bpod_core.bpod import Bpod`` finds the mock
    monkeypatch.setattr("bpod_core.bpod.Bpod", Mock(return_value=bpod))
    load(path).main()
    return path, bpod


def test_example_completes(run_example: tuple[Path, Mock]) -> None:
    """Reaching this point means ``main()`` returned without raising."""
    _, bpod = run_example
    assert bpod.run.called, "the protocol never ran a state machine"


def test_example_state_machines_are_valid(run_example: tuple[Path, Mock]) -> None:
    _, bpod = run_example
    machines = [call.args[0] for call in bpod.run.call_args_list if call.args]
    assert machines, "the protocol ran no state machine"
    for machine in machines:
        assert isinstance(machine, StateMachine)
        # what is sent is what bpod-core can load back
        assert StateMachine.model_validate(machine.to_dict()) == machine
        states = machine.to_dict()["states"]
        assert states, "a state machine without states"
        for name, state in states.items():
            for target in state.get("transitions", {}).values():
                # ">exit" and the like are operators, anything else must be a state
                assert target.startswith(">") or target in states, (
                    f"state {name!r} goes to unknown state {target!r}"
                )
