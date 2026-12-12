"""main entry point for bpod-rig."""

import logging
from logging.config import dictConfig
from typing import Annotated

import typer
from rich import print  # noqa: A004

from bpod_rig.cli.protocols import app as protocols_app
from bpod_rig.cli.test import app as test_app
from bpod_rig.config import get_settings, startup
from bpod_rig.config.startup import CLIStartupChoiceAdapter, initialize_bpod_system
from bpod_rig.defaults import DEFAULT_BPOD_PATH
from bpod_rig.log import BpodLogger, get_log_config, get_logger
from bpod_rig.protocols.runner import resolve_protocol, run_protocol
from bpod_rig.session import SessionError, create_session_folder

DEBUG = True

# Set up logging here
logging_config = get_log_config(debug=DEBUG)
dictConfig(logging_config)
logging.setLoggerClass(BpodLogger)
logger: BpodLogger = get_logger(__name__)

app = typer.Typer(no_args_is_help=True)
app.add_typer(protocols_app, name="protocols")
app.add_typer(test_app, name="test")


@app.command()
def init() -> None:

    result = initialize_bpod_system(
        choices=CLIStartupChoiceAdapter(),
        default_bpod_path=DEFAULT_BPOD_PATH,
        logger=logger,
    )
    if result.state not in (startup.InitState.COMPLETED, startup.InitState.SKIPPED):
        logger.error(
            "Initialization failed: %s",
            result,
        )
        print(f"[red]✖ Initialization failed: {result.message}[/red]")
        raise typer.Exit(code=-1)

    print(f"[green]✔ {result.message}[/green]")
    print(f"  [dim]Bpod directory is: {result.bpod_path}[/dim]")


@app.command()
def run(
    protocol: Annotated[
        str,
        typer.Argument(
            ..., help="Name of the protocol file, or path to the protocol file"
        ),
    ],
    subject: Annotated[str, typer.Argument(..., help="Subject identifier")],
    port: Annotated[str | None, typer.Option(..., help="COM port for the Bpod")] = None,
    serial_number: Annotated[
        int | None, typer.Option(..., help="Serial number of the Bpod")
    ] = None,
    protocol_args: Annotated[
        str | None,
        typer.Option(..., help="Additional arguments for the protocol"),
    ] = None,
) -> None:
    """Run a protocol on the Bpod Rig.

    A protocol can be specified by its name if in protocol folder, or by a path to the
    protocol file.

    The protocol runs in its own process. ``--port`` and ``--serial-number`` are handed
    to it through the ``BPOD_OVERRIDE_*`` environment variables read by
    ``bpod_core.bpod.Bpod``, so the protocol can simply call ``Bpod()``. A timestamped
    session folder is created and its path is passed in ``BPOD_RIG_SESSION_DIR``;
    protocols read it with ``bpod_rig.session.load_bpod_session()``.
    """
    try:
        protocol_path = resolve_protocol(
            protocol, lambda: get_settings().paths.protocol_dir
        )
    except (FileNotFoundError, ValueError) as e:
        # expected user error: no traceback needed
        logger.error("Could not resolve protocol '%s': %s", protocol, e)  # noqa: TRY400
        print(f"[red]✖ {e}[/red]")
        raise typer.Exit(code=1) from e

    try:
        session_dir = create_session_folder(
            get_settings().paths.data_dir,
            protocol_path,
            subject,
            port=port,
            serial_number=serial_number,
        )
    except (SessionError, ValueError, OSError) as e:
        logger.error("Could not create session: %s", e)  # noqa: TRY400
        print(f"[red]✖ {e}[/red]")
        raise typer.Exit(code=1) from e

    logger.info("Running protocol %s, session folder %s", protocol_path, session_dir)
    returncode = run_protocol(
        protocol_path,
        port=port,
        serial_number=serial_number,
        session_dir=session_dir,
        protocol_args=protocol_args,
    )
    raise typer.Exit(code=returncode)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
