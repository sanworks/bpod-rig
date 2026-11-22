"""Module to create the default Bpod user directory and associated subdirs."""

import logging
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from bpod_rig.cli.prompts import prompt_for_path, yes_no_prompt
from bpod_rig.config import system_settings, utils
from bpod_rig.config.bpod_paths import BpodPaths_2
from bpod_rig.config.system_settings import SystemSettings
from bpod_rig.defaults import (
    _BPOD_RIG_PYTHON,
    _SYSTEM_PYTHON,
    DEFAULT_SUBDIRS,
    SYSTEM_CONFIG_FILE,
)
from bpod_rig.examples.copy import copy_examples
from bpod_rig.log import BpodLogger

logger = logging.getLogger(__name__)


class InitState(Enum):
    """Possible states during initialization process."""

    COMPLETED = auto()
    """Process completed successfully, Bpod directory initialized or reinitialized."""
    SKIPPED = auto()
    """Process was skipped because the system was already initialized and valid."""
    ABORTED = auto()
    """Process was aborted by the user."""
    FAILED = auto()
    """Process failed or user declined reinitialization."""


@dataclass
class InitResult:
    """Representation of initialization process outcome."""

    state: InitState
    """The final state of the initialization process."""
    message: list[str] | str
    """
    An optional message providing additional information about the
    initialization result (to be displayed to the user).
    """
    details: dict | None = None
    """Any additional details about the initialization result."""
    bpod_path: Path | None = None
    """The path to the Bpod directory that was initialized or verified."""
    copied_defaults: bool = False
    """Whether default files were copied to the Bpod directory."""
    config_path: Path | None = None
    """The path to the saved configuration file, if applicable."""


class StartupChoiceProtocol(Protocol):
    """Each of the possible decisions during system initialization."""

    def choose_override_path(self, default_path: Path) -> Path | None:
        """
        When the system is not initialized or is being reinitialized, ask the user if
        they want to override the default path and if so, prompt them to enter a path.
        Return the chosen path or None if the user aborts.
        """
        ...

    def choose_reinitialize_invalid_system_config(
        self, invalid_path: Path
    ) -> bool | None:
        """
        When the system configuration file is found but fails to load, ask the user if
        they want to reinitialize.
        Return True if they want to reinitialize, False if they want to keep the
        existing config, or None if they abort.
        """
        ...

    def choose_reinitialize_invalid_dir(self, invalid_path: Path) -> bool | None:
        """
        When the system is initialized but the Bpod directory fails verification, ask
        the user if they want to reinitialize.
        Return True if they want to reinitialize, False if they want to keep the
        invalid directory, or None if they abort.
        """
        ...

    def choose_copy_defaults(self, bpod_path: Path) -> bool | None:
        """
        Ask the user if they want to copy default files to the given Bpod path.
        Return True if they want to copy defaults, False if not, or None if they abort.
        """
        ...


class CLIStartupChoiceAdapter(StartupChoiceProtocol):
    def choose_override_path(self, default_path: Path) -> Path | None:
        override = yes_no_prompt(
            f"Override default path {default_path}?"
        )
        if override is None:
            return None
        if not override:
            return default_path
        return prompt_for_path(
            "Please enter the path to create the Bpod directory", must_exist=False
        )

    def choose_reinitialize_invalid_dir(self, invalid_path: Path) -> bool | None:
        return yes_no_prompt(
            f"The Bpod directory at {invalid_path} failed verification. Reinitialize?"
        )

    def choose_reinitialize_invalid_system_config(
        self, invalid_path: Path
    ) -> bool | None:
        return yes_no_prompt(
            f"The system configuration file at {invalid_path} is invalid. Reinitialize?"
        )

    def choose_copy_defaults(self, bpod_path: Path) -> bool | None:
        return yes_no_prompt(
            f"Copy default protocols and calibration files to {bpod_path}?"
        )


def initialize_bpod_system(  # noqa: PLR0911
    choices: StartupChoiceProtocol, default_bpod_path: Path, logger: BpodLogger
) -> InitResult:
    """Initialize the Bpod system on this machine.

    Parameters
    ----------
    choices : StartupChoiceProtocol
        An object that implements the StartupChoiceProtocol to handle
        user choices during initialization.
    default_bpod_path : pathlib.Path
        The default path to the Bpod directory to suggest during initialization.
    logger : BpodLogger
        A logger instance to use for logging during initialization.

    Returns
    -------
    InitResult
        An object representing the outcome of the initialization process, including
        the final state and any messages.
    """
    logger.info("Initializing bpod-rig")

    try:
        environment_allowed = check_supported_environment()
        if not environment_allowed:
            return InitResult(
                state=InitState.FAILED,
                message=[
                    "bpod-rig is NOT running inside a virtual environment!\n"
                    "bpod-rig must be run from inside a virtual environment!\n"
                    "Please visit the bpod-rig wiki at"
                    " https://bpod-rig.sanworks.io/installation for installation"
                    " instructions. Exiting..."
                ],
            )

        logger.debug("Virtual environment verified!")

        initialized = check_system_is_initialized()
        if not initialized:
            logger.info("Initializing a new bpod-rig install!")
            # System was never initialized, or we have no reference to paths
            # Either way this is a fresh install
            # TODO: accept bpod_dir via CLI or ENV.
            # pseudocode: if external_bpod_dir_path -> create system_paths
            return _execute_shared_setup(
                choices=choices,
                default_bpod_path=default_bpod_path,
                logger=logger,
            )

        # We found the system config file, can we read it?
        logger.debug("Attempting to read system configuration from disk")
        try:
            # No reason to load this twice if it exists
            sys_settings = system_settings.load_system_configuration(
                SYSTEM_CONFIG_FILE
            )
            system_paths = sys_settings.paths
            assert isinstance(system_paths, BpodPaths_2)
            bpod_path = system_paths.base_dir
        except (ValidationError, ValueError, TypeError, OSError) as exc:
            # Uh oh, we cannot load the system settings
            logger.warning("Unable to load system configuration from disk: %s", exc)
            reinit = choices.choose_reinitialize_invalid_system_config(
                SYSTEM_CONFIG_FILE
            )
            if reinit is None:
                return InitResult(
                    state=InitState.ABORTED,
                    message="User aborted reinitialize decision for invalid system config.",
                    config_path=SYSTEM_CONFIG_FILE,
                )
            if not reinit:
                return InitResult(
                    state=InitState.FAILED,
                    message="System configuration file is invalid and user declined reinitialization.",
                    config_path=SYSTEM_CONFIG_FILE,
                )

            # We couldn't read the system config, but the user wants to reinitialize
            logger.info("Reinitializing Bpod system after invalid system configuration.")
            return _execute_shared_setup(
                choices=choices,
                default_bpod_path=default_bpod_path,
                logger=logger,
            )

        # Time to verify our directory structure
        if not system_paths.verify():
            logger.info("Bpod directory at %s failed verification.", bpod_path)
            reinit = choices.choose_reinitialize_invalid_dir(bpod_path)
            if reinit is None:
                return InitResult(
                    state=InitState.ABORTED,
                    message="User aborted reinitialize decision.",
                    bpod_path=bpod_path,
                )
            if not reinit:
                return InitResult(
                    state=InitState.FAILED,
                    message="Directory invalid and reinitialize declined.",
                    bpod_path=bpod_path,
                )

            # Directory failed verification, but the user chose to reinitialize!
            logger.info("Reinitializing Bpod directory after failed verification.")
            return _execute_shared_setup(
                choices=choices,
                default_bpod_path=default_bpod_path,
                logger=logger,
            )

        # Update logging path and return verified system
        logger.swap_stream(system_paths.log_dir)
        return InitResult(
            state=InitState.SKIPPED,
            message="Bpod is already initialized and valid.",
            bpod_path=bpod_path,
            config_path=SYSTEM_CONFIG_FILE,
        )

    except Exception as exc:
        logger.exception("Unexpected error during initialization")
        return InitResult(
            state=InitState.FAILED,
            message="Unexpected error occurred: " + str(exc),
        )


def _execute_shared_setup(
    choices: StartupChoiceProtocol,
    default_bpod_path: Path,
    logger: BpodLogger,
) -> InitResult:
    """Execute the shared setup sequence for fresh installation or reinitialization."""
    # Does the user want to override the paths?
    chosen_path = choices.choose_override_path(default_bpod_path)
    if chosen_path is None:
        return InitResult(
            state=InitState.ABORTED,
            message="User aborted path selection.",
        )

    # Ask if they want default calibration and protocols copied over
    copy_defaults = choices.choose_copy_defaults(chosen_path)
    if copy_defaults is None:
        return InitResult(
            state=InitState.ABORTED,
            message="User aborted default files selection.",
            bpod_path=chosen_path,
        )

    # Create the directory structure on disk
    system_paths = BpodPaths_2.create(base_dir=chosen_path)
    bpod_path = system_paths.base_dir
    create_default_directories(bpod_path)

    # Populate default files if requested (overwrite stale/partial installs)
    copied_defaults = False
    if copy_defaults:
        logger.info("Copying default files to %s (override=True)", bpod_path)
        copy_default_files(bpod_path, override=True)
        copied_defaults = True
    else:
        logger.info("Skipped copying default files to %s", bpod_path)

    # Point logging to the user's Bpod logs directory
    logger.swap_stream(system_paths.log_dir)

    # Save the system configuration to disk
    initial_system_config = SystemSettings.create(system_paths)
    config_path = initial_system_config.save_system_configuration()

    return InitResult(
        state=InitState.COMPLETED,
        message="Initialization successful.",
        bpod_path=bpod_path,
        copied_defaults=copied_defaults,
        config_path=config_path,
    )


def _initialize_system_config_dir(
    choices: StartupChoiceProtocol, bpod_path: Path, *, override: bool = True
) -> bool:
    """Fill the directory with default files and folders, if the user chooses to."""
    create_default_directories(bpod_path)
    copy_default = choices.choose_copy_defaults(bpod_path)
    if copy_default:
        logger.info("Chose to copy default files to %s", bpod_path)
        copy_default_files(bpod_path, override=override)
        return True
    logger.info("Chose not to copy default files to %s", bpod_path)
    return False


def create_default_directories(bpod_directory_path: Path) -> None:
    """Create the default Bpod folder structure.

    The Bpod directory will be created inside the given path with the following
    top-level subdirectories:

        Bpod/
            Config/
            Calibration/
            Protocols/
            Data/
            Logs/

    This function only creates the directory structure — it does NOT populate
    default calibration or settings files. To copy default files, call
    `copy_default_files()` separately.

    Parameters
    ----------
    bpod_directory_path : pathlib.Path
        The path to initialize the Bpod folder location

    """
    #TODO: Dynamically choose/create these files
    if not bpod_directory_path.exists():
        logger.debug("Creating default Bpod user directory in %s", bpod_directory_path)
        bpod_directory_path.mkdir(parents=True, exist_ok=True)
    else:
        logger.debug("Bpod user directory found: %s", bpod_directory_path)

    # Create top-level subdirectories
    for subdir in DEFAULT_SUBDIRS:
        new_path = bpod_directory_path.joinpath(subdir)
        if not new_path.exists():
            logger.debug(
                "Creating default subdirectory [%s] in %s", subdir, bpod_directory_path
            )
            new_path.mkdir(parents=True, exist_ok=True)
        else:
            logger.debug("Subdirectory [%s] already exists", subdir)


def copy_default_files(bpod_folder_path: Path, *, override: bool = False) -> None:
    """Function to copy default files into their respective folders.

    Copies the default calibration and configuration files from the examples module
    to their respective directories.

    Parameters
    ----------
    bpod_folder_path : pathlib.Path
        Path to the Bpod directory
    override : bool, optional
        Overwrite any existing files

    Returns
    -------
    None

    """
    # Locate target Calibration and Settings directories for this machine
    calibration_dir = bpod_folder_path.joinpath("Calibration")
    settings_dir = bpod_folder_path.joinpath("Config")

    copy_examples("calibration", calibration_dir, override_contents=override)
    copy_examples("settings", settings_dir, override_contents=override)


def check_system_is_initialized() -> bool:
    """Checks whether Bpod has been initialized on this system before.

    If the system configuration file does not exist, the system has
    not been initialized.

    Returns
    -------
    bool
        True if system is initialized, False otherwise
    """
    if SYSTEM_CONFIG_FILE.exists():
        logger.debug("System configuration file found: %s", SYSTEM_CONFIG_FILE)
        return True
    return False


def check_supported_environment() -> bool:
    """Checks whether bpod-rig is running from a supported environment.

    bpod-rig is only supported when running inside a virtual environment. Using the
    system python installation is not supported!

    Returns
    -------
    bool
        True if bpod-rig is running inside a virtual environment, False otherwise
    """
    if _SYSTEM_PYTHON == _BPOD_RIG_PYTHON:
        logger.debug(
            "bpod-rig interpreter: %s \nsystem interpreter: %s \n",
            _BPOD_RIG_PYTHON,
            _SYSTEM_PYTHON,
        )
        return False
    return True
