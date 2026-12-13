"""Commands that control a running protocol: ``bpod session pause/resume/stop``."""

from collections.abc import Callable
from typing import Annotated

import typer
from bpod_core.ipc import RemoteError
from rich import print  # noqa: A004

from bpod_rig.log import BpodLogger, get_logger
from bpod_rig.plugins import ControlClient

logger: BpodLogger = get_logger(__name__)

app = typer.Typer(
    help="Control a running protocol.",
    no_args_is_help=True,
)

SerialNumber = Annotated[
    str | None,
    typer.Option(
        ...,
        help="Serial number of the Bpod whose protocol to control. "
        "Without it, the first protocol found.",
    ),
]


def _send(
    action: Callable[[ControlClient], None], serial_number: str | None, done: str
) -> None:
    try:
        with ControlClient(serial_number=serial_number, timeout=3) as client:
            action(client)
    except TimeoutError as e:
        logger.error("No running protocol found")  # noqa: TRY400
        print("[red]✖ No running protocol found.[/red]")
        raise typer.Exit(code=1) from e
    except RemoteError as e:
        logger.error("Could not control the protocol: %s", e)  # noqa: TRY400
        print(f"[red]✖ The protocol could not be controlled: {e}[/red]")
        raise typer.Exit(code=1) from e
    print(f"[green]✔ {done}[/green]")


@app.command()
def pause(serial_number: SerialNumber = None) -> None:
    """Pause a running protocol at the start of its next trial.

    It only works on protocols that declared the Control plugin.
    """
    _send(ControlClient.pause, serial_number, "Asked the protocol to pause.")


@app.command()
def resume(serial_number: SerialNumber = None) -> None:
    """Resume a paused protocol."""
    _send(ControlClient.resume, serial_number, "Asked the protocol to resume.")


@app.command()
def stop(
    serial_number: SerialNumber = None,
    *,
    force: Annotated[
        bool,
        typer.Option(
            "--force", help="Abort the running trial instead of letting it finish"
        ),
    ] = False,
) -> None:
    """Stop a running protocol at its next checkpoint.

    The running trial and the one queued behind it finish first.
    With --force the running trial is aborted, and its data is incomplete.
    """
    if force:
        _send(
            lambda client: client.stop(force=True),
            serial_number,
            "Stopped the trial and asked the protocol to stop.",
        )
    else:
        _send(ControlClient.stop, serial_number, "Asked the protocol to stop.")
