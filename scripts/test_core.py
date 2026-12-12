"""Run the test suite against a different version of bpod-core.

Uses a environment .venv-core-test so .venv is left untouched.
Normally run through just test-core.
"""

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Annotated

import typer
from rich import print  # noqa: A004

REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_DIR = REPO_ROOT / ".venv-core-test"
GIT_URL = "https://github.com/int-brain-lab/bpod-core"


def user_version_to_requirement(core_version: str) -> str:
    """Translate a user-supplied version or git ref into a pip requirement."""
    if core_version == "latest":
        return "bpod-core"
    # Version numbers only: a commit hash can also start with a digit.
    if re.fullmatch(r"\d+(\.\d+)*(\.?(a|b|rc|post|dev)\d+)*", core_version):
        return f"bpod-core=={core_version}"
    return f"bpod-core @ git+{GIT_URL}@{core_version}"


def run(*cmd: str, env: dict[str, str], check: bool = True) -> int:
    """Run a command in the repo root and return its exit code.

    With ``check``, a non-zero exit code ends the script with that code.
    """
    result = subprocess.run(cmd, cwd=REPO_ROOT, env=env, check=False)  # noqa: S603
    if check and result.returncode:
        raise typer.Exit(result.returncode)
    return result.returncode


def describe_installed(env: dict[str, str]) -> str:
    """Describe the installed bpod-core: its version and where it came from."""
    snippet = (
        "import importlib.metadata as m, json; d = m.distribution('bpod-core');"
        " print(json.dumps({'version': d.version,"
        " 'direct_url': d.read_text('direct_url.json')}))"
    )
    out = subprocess.run(  # noqa: S603
        ["uv", "run", "--no-sync", "python", "-c", snippet],  # noqa: S607
        cwd=REPO_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    info = json.loads(out)
    # PEP 610: only packages installed from a URL (e.g. git) have direct_url.json.
    if not info["direct_url"]:
        return f"{info['version']} (from PyPI)"
    direct_url = json.loads(info["direct_url"])
    vcs = direct_url.get("vcs_info")
    if not vcs:
        return f"{info['version']} (from {direct_url['url']})"
    ref = vcs.get("requested_revision", "default branch")
    return (
        f"{info['version']} (from git: {direct_url['url']} @ {ref}, "
        f"commit {vcs['commit_id'][:7]})"
    )


app = typer.Typer(add_completion=False)


# Typer's rich help joins single newlines, so each example is its own paragraph.
EXAMPLES = "\n\n".join(
    [
        "[bold]Examples[/bold]",
        "just test-core                    latest PyPI release (incl. pre-releases)",
        "just test-core 0.1.0a14           a specific PyPI version",
        "just test-core develop            a branch of int-brain-lab/bpod-core",
        "just test-core 69ab795            a commit hash",
        "just test-core develop -x -k foo  extra arguments are passed to pytest",
    ]
)


@app.command(
    epilog=EXAMPLES,
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def main(
    ctx: typer.Context,  # to pass extra args to pytest
    core_version: Annotated[
        str,
        typer.Argument(
            help='"latest", a PyPI version (0.1.0a16), or a git ref (develop)',
        ),
    ] = "latest",
) -> None:
    """Run tests against a different bpod-core. Extra arguments go to pytest."""
    env = os.environ.copy()
    env["UV_PROJECT_ENVIRONMENT"] = str(ENV_DIR)
    # An activated venv would otherwise take precedence for `uv pip`.
    env.pop("VIRTUAL_ENV", None)

    # Create the environment if it doesn't exist yet.
    run("uv", "sync", "--locked", "--all-extras", env=env)
    # Install bpod-core to the requested version.
    run(
        "uv",
        "pip",
        "install",
        "--python",
        str(ENV_DIR),
        "--prerelease=allow",
        "--reinstall-package",  # force reinstall
        "bpod-core",
        user_version_to_requirement(core_version),
        env=env,
    )
    source = describe_installed(env)
    print(f"\n[bold]Testing against bpod-core {source}[/bold]")
    returncode = run(
        "uv",
        "run",
        "--no-sync",  # prevent uv from reverting bpod-core to the locked version
        "pytest",
        *ctx.args,
        env=env,
        check=False,
    )
    # Repeat at the end so it doesn't get lost above the pytest output.
    print(f"\n[bold]Tested against bpod-core {source}[/bold]")
    raise typer.Exit(returncode)


if __name__ == "__main__":
    app()
