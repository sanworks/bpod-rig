"""main entry point for bpod-rig."""

import logging
from logging.config import dictConfig

import typer

from bpod_rig.cli.control import app as session_app
from bpod_rig.cli.init import init
from bpod_rig.cli.protocols import app as protocols_app
from bpod_rig.cli.run import run
from bpod_rig.cli.test import app as test_app
from bpod_rig.log import BpodLogger, get_log_config

DEBUG = True

# Set up logging here
logging_config = get_log_config(debug=DEBUG)
dictConfig(logging_config)
logging.setLoggerClass(BpodLogger)

app = typer.Typer(no_args_is_help=True)
app.add_typer(protocols_app, name="protocols")
app.add_typer(session_app, name="session")
app.add_typer(test_app, name="test")
app.command()(init)
app.command()(run)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
