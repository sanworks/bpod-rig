"""Run a short state machine for a few trials and save what the Bpod recorded.

bpod-rig doesn't save trial data yet, so this protocol writes it to
``trials.parquet`` in the session folder for the test to read.
"""

import sys

from bpod_core.bpod import Bpod
from bpod_core.fsm import StateMachine

from bpod_rig.session import start_bpod_session

TRIAL_DATA_FILE = "trials.parquet"


def build_state_machine() -> StateMachine:
    fsm = StateMachine()
    fsm.add_state(name="First", timer=0.01, transitions={"Tup": "Second"})
    fsm.add_state(name="Second", timer=0.01, transitions={"Tup": ">exit"})
    return fsm


def main(n_trials: int) -> None:
    with Bpod() as bpod:
        session = start_bpod_session(bpod)
        fsm = build_state_machine()
        for _ in range(n_trials):
            bpod.run(fsm)
            bpod.wait(timeout=5)
        bpod.get_data().write_parquet(session.session_dir / TRIAL_DATA_FILE)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
