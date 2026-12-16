"""Test running for users to diagnose installation and hardware issues."""

import subprocess
import sys
from pathlib import Path

import bpod_core
import typer

import bpod_rig

app = typer.Typer(
    help="Run tests to verify installation and hardware functionality.",
    no_args_is_help=True,
)


@app.command()
def software() -> None:
    """Run software tests to verify installation."""
    tests_path = prepare_tests()
    exit_code = run_test(tests_path, hardware=False)
    report_test_result(exit_code)


@app.command()
def hardware() -> None:
    """Run hardware tests to verify hardware functionality."""
    tests_path = prepare_tests()
    exit_code = run_test(tests_path, hardware=True)
    report_test_result(exit_code)


def prepare_tests() -> Path:
    """Find the tests directory in the installed package."""
    try:
        import pytest  # noqa: F401, PLC0415
    except ImportError:
        typer.secho(
            "Error: pytest not installed. Install test dependencies with:",
            fg=typer.colors.RED,
        )
        typer.echo("  pip install bpod-rig[test]")
        typer.echo("  or uv pip install bpod-rig[test]")
        raise typer.Exit(1) from None

    # Find the tests directory in the installed package
    package_path = Path(bpod_rig.__file__).parent.parent
    tests_path = package_path / "tests"

    if not tests_path.exists():
        typer.secho(
            "Error: Tests directory not found in installation.",
            fg=typer.colors.RED,
        )
        typer.echo(f"Expected location: {tests_path}")
        raise typer.Exit(1)

    typer.echo(f"Tests found: {tests_path}")
    typer.echo(f"bpod_core version: {bpod_core.__version__}")
    typer.echo(f"bpod_rig version: {bpod_rig.__version__}")
    typer.echo("")

    return tests_path


def report_test_result(exit_code: int) -> None:
    """Print end-result message to console."""
    if exit_code == 0:
        typer.secho("\n✓ All tests passed!", fg=typer.colors.GREEN, bold=True)
    else:
        typer.secho("\n✗ Some tests failed.", fg=typer.colors.RED, bold=True)
        raise typer.Exit(exit_code)


def run_test(test_path: Path, *, hardware: bool = False) -> int:
    """Execute pytest on test path."""
    if hardware:
        raise NotImplementedError("Hardware tests not implemented yet.")
    # pytest.main doesn't work because of log capture issues
    # refactoring all cli to typer may allow us to use pytest.main in the future
    # Use the current interpreter so the tests run in bpod-rig's own environment
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "pytest", str(test_path), "-v"], check=False
    )
    return result.returncode
