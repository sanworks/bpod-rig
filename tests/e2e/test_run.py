"""``bpod run``: from the command line to a protocol connected to the Bpod."""

import polars as pl

from tests.e2e.conftest import TestRig

SUBJECT = "mouse01"


def test_example_protocol_starts_session(rig: TestRig) -> None:
    protocol = rig.add_example_protocol("example_2afc_light")

    run = rig.run(protocol, SUBJECT)

    assert run.exit_code == 0, run.output
    assert run.session_dir is not None

    config = run.session_config
    assert config.protocol == protocol
    assert config.subject == SUBJECT
    assert config.port == rig.port
    assert config.serial_number == rig.serial_number

    # Written by the protocol's own process once it connected: the Bpod it reached
    # is the one bpod run was told to use, though the protocol calls a bare Bpod().
    machine = run.machine_info
    if rig.port is not None:
        assert machine.port == rig.port
    if rig.serial_number is not None:
        assert machine.serial_number == rig.serial_number


def test_state_machine_runs(rig: TestRig) -> None:
    protocol = rig.add_test_protocol("e2e_state_machine")

    run = rig.run(protocol, SUBJECT, protocol_args="2")

    assert run.exit_code == 0, run.output
    assert run.session_dir is not None
    trials = pl.read_parquet(run.session_dir / "trials.parquet")

    assert trials["Trial"].n_unique() == 2
    for _, trial in trials.group_by("Trial"):
        # each trial went through both states, in order
        states = trial.sort("Time")["State"].drop_nulls().unique(maintain_order=True)
        assert states.to_list() == ["First", "Second"]
