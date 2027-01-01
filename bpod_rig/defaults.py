"""Module to hold a bunch of default values that are references in multiple places."""

import sys
from pathlib import Path

import platformdirs

# Default Names
DEFAULT_DIR_NAME = "Bpod"
DEFAULT_PROTOCOL_DIR_NAME = "Protocols"
DEFAULT_DATA_DIR_NAME = "Data"
DEFAULT_LOG_DIR_NAME = "Logs"
DEFAULT_CALIBRATION_DIR_NAME = "Calibration"

# Defaults or unchanging paths
SYSTEM_PYTHON = Path(sys.base_prefix)
BPOD_RIG_PYTHON = Path(sys.prefix)
SYSTEM_DIR = BPOD_RIG_PYTHON.parent
SYSTEM_CONFIG_FILE = SYSTEM_DIR / "config.json"
DEFAULT_BPOD_PATH = platformdirs.user_documents_path() / DEFAULT_DIR_NAME

# Logging
TIME_FORMAT = "%Y-%m-%d-%H-%M-%S"
LOGFILE_PREFIX = "bpod"

# Sessions
SESSION_TIME_FORMAT = "%Y%m%dT%H%M%S"
# Inside a session folder: config/session.json and config/machine.json
CONFIG_DIR_NAME = "config"
SESSION_FILE_NAME = "session.json"
MACHINE_FILE_NAME = "machine.json"

# Environment variable holding the path of the session folder of a protocol process.
ENV_SESSION_DIR = "BPOD_RIG_SESSION_DIR"

# Environment variables used by bpod-core for Bpod().
# We test that these exist within Bpod.__init__ to maintain compatibility.
ENV_PORT = "BPOD_OVERRIDE_PORT"
ENV_SERIAL_NUMBER = "BPOD_OVERRIDE_SERIAL_NUMBER"

# Service type that running sessions are advertised under, for other processes to find.
# Not "bpod": that is bpod-core's Bpod service.
SESSION_SERVICE_TYPE = "bpod-rig-session"

# Examples
IGNORED_NAMES = {"__pycache__", ".gitkeep"}

if __name__ == "__main__":
    print(f"System python path: {SYSTEM_PYTHON}")
    print(f"Bpod Rig python path: {BPOD_RIG_PYTHON}")
    print(f"System dir: {SYSTEM_DIR}")
    print(f"System config file: {SYSTEM_CONFIG_FILE}")
    print(f"Default Bpod path: {DEFAULT_BPOD_PATH}")
