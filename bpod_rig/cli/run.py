from typing import Annotated

import typer
from rich import print  # noqa: A004

from bpod_rig.config import get_settings
from bpod_rig.log import BpodLogger, get_logger
from bpod_rig.protocols.manager import resolve_protocol
from bpod_rig.protocols.runner import start_protocol
from bpod_rig.session import (
    SessionConfig,
    SessionError,
    create_session_folder,
    session_dir_for,
)

logger: BpodLogger = get_logger(__name__)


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
    """
    try:
        protocol_path = resolve_protocol(protocol, get_settings().paths.protocol_dir)
    except (FileNotFoundError, ValueError) as e:
        # expected user error: no traceback needed
        logger.error("Could not resolve protocol '%s': %s", protocol, e)  # noqa: TRY400
        print(f"[red]✖ {e}[/red]")
        raise typer.Exit(code=1) from e

    try:
        config = SessionConfig.new(
            protocol_path, subject, port=port, serial_number=serial_number
        )
        session_dir = session_dir_for(
            get_settings().paths.data_dir,
            config.protocol,
            config.subject,
            config.start_time,
        )
        create_session_folder(session_dir, config)
    except (SessionError, ValueError, OSError) as e:
        logger.error("Could not create session: %s", e)  # noqa: TRY400
        print(f"[red]✖ {e}[/red]")
        raise typer.Exit(code=1) from e

    logger.info("Running protocol %s, session folder %s", protocol_path, session_dir)
    returncode = start_protocol(
        protocol_path,
        port=port,
        serial_number=serial_number,
        session_dir=session_dir,
        protocol_args=protocol_args,
    )
    # TODO: so we need a way to actually stop a protocol...
    raise typer.Exit(code=returncode)
