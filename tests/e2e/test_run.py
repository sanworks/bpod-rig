"""``bpod run``: from the command line to a protocol connected to the Bpod.

Each class runs its protocol once, in a class-scoped ``run`` fixture; its tests each
check one thing about that run.
"""

import polars as pl
import pytest

from tests.e2e.conftest import ProtocolRun, TestRig

SUBJECT = "mouse01"


class TestExampleProtocol:
    @pytest.fixture(scope="class")
    @classmethod
    def protocol(cls, rig: TestRig) -> str:
        return rig.add_example_protocol("example_2afc_light")

    @pytest.fixture(scope="class")
    @classmethod
    def run(cls, rig: TestRig, protocol: str) -> ProtocolRun:
        return rig.run(protocol, SUBJECT)

    def test_exits_cleanly(self, run: ProtocolRun) -> None:
        assert run.exit_code == 0, run.output
        assert run.session_dir is not None

    def test_session_config(self, rig: TestRig, protocol: str, run: ProtocolRun):
        config = run.session_config
        assert config.protocol == protocol
        assert config.subject == SUBJECT
        assert config.port == rig.port
        assert config.serial_number == rig.serial_number

    def test_connected_to_selected_bpod(self, rig: TestRig, run: ProtocolRun) -> None:
        # Written by the protocol's own process once it connected: the Bpod it reached
        # is the one bpod run was told to use, though the protocol calls a bare Bpod().
        machine = run.machine_info
        if rig.port is not None:
            assert machine.port == rig.port
        if rig.serial_number is not None:
            assert machine.serial_number == rig.serial_number


class TestStateMachine:
    N_TRIALS = 2

    @pytest.fixture(scope="class")
    @classmethod
    def run(cls, rig: TestRig) -> ProtocolRun:
        protocol = rig.add_test_protocol("e2e_state_machine")
        return rig.run(protocol, SUBJECT, protocol_args=str(cls.N_TRIALS))

    @pytest.fixture(scope="class")
    @classmethod
    def trials(cls, run: ProtocolRun) -> pl.DataFrame:
        assert run.exit_code == 0, run.output
        assert run.session_dir is not None
        return pl.read_parquet(run.session_dir / "trials.parquet")

    def test_exits_cleanly(self, run: ProtocolRun) -> None:
        assert run.exit_code == 0, run.output

    def test_runs_every_trial(self, trials: pl.DataFrame) -> None:
        assert trials["Trial"].n_unique() == self.N_TRIALS

    def test_trials_visit_states_in_order(self, trials: pl.DataFrame) -> None:
        for _, trial in trials.group_by("Trial"):
            states = (
                trial.sort("Time")["State"].drop_nulls().unique(maintain_order=True)
            )
            assert states.to_list() == ["First", "Second"]
