"""Example protocol.

This example is incomplete while the focus is to actually get a protocol running.
"""

from bpod_core.bpod import Bpod

from bpod_rig.session import start_bpod_session


def main() -> None:
    bpod = Bpod()
    session = start_bpod_session(bpod)  # noqa: F841
    bpod.reset_session_clock()


if __name__ == "__main__":
    main()
