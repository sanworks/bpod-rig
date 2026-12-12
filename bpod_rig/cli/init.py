import typer
from rich import print  # noqa: A004

from bpod_rig.config import startup
from bpod_rig.config.startup import CLIStartupChoiceAdapter, initialize_bpod_system
from bpod_rig.defaults import DEFAULT_BPOD_PATH
from bpod_rig.log import BpodLogger, get_logger

logger: BpodLogger = get_logger(__name__)


def init() -> None:
    """Initialize the Bpod system."""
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
