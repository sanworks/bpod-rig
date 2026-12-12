"""Example protocol.

This example is incomplete while the focus is to actually get a protocol running.
"""

from bpod_core.bpod import Bpod
from bpod_core.fsm import StateMachine

from bpod_rig.session import start_bpod_session


def main() -> None:
    bpod = Bpod()
    session = start_bpod_session(bpod)
    bpod.reset_session_clock()
    for trial in range(10):
        sm = StateMachine()
        sm.add_state("wait", 1.0, transitions={"tup": "reward"})
        sm.add_state(
            "reward",
            0.5,
            transitions={"tup": ">exit"},
        )
        if session.control.checkpoint():
            break
        bpod.run(sm, trial_number=trial)


if __name__ == "__main__":
    main()
