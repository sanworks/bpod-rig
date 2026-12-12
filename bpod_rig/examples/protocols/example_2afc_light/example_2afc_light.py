"""Example protocol.

This example is incomplete while the focus is to actually get a protocol running.
"""

from bpod_core.bpod import Bpod


def main() -> None:
    bpod = Bpod()
    bpod.reset_session_clock()


if __name__ == "__main__":
    main()
