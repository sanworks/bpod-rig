"""Module implementing the Pydantic models for any Bpod-specific settings."""

from pathlib import Path
from typing import Annotated

from pydantic import Field

from bpod_rig.config.base import ModelWithMetadata, SettingsMetadata
from bpod_rig.defaults import (
    DEFAULT_CALIBRATION_DIR_NAME,
    DEFAULT_DATA_DIR_NAME,
    DEFAULT_LOG_DIR_NAME,
    DEFAULT_PROTOCOL_DIR_NAME,
)
from bpod_rig.log import get_logger

logger = get_logger(__name__)


class BpodPaths(ModelWithMetadata):
    """Path configuration for a unique bpod-rig install.

    Use the `create()` class method to construct instances with automatic
    subdirectory path generation from the parent directory.
    """

    base_dir: Annotated[
        Path,
        Field(
            ...,
            title="Local Bpod Directory",
            description="Local Bpod base directory where other folders are stored.",
            examples=[
                r"C:\Users\BpodUser\Documents\Bpod",
                "/home/BpodUser/Documents/Bpod",
            ],
        ),
    ]

    protocol_dir: Annotated[
        Path,
        Field(
            title="Bpod Protocol Directory",
            description="Local directory where Bpod protocols are stored."
            " The Protocol explorer will list all valid protocols found"
            " in this directory.",
        ),
    ]

    data_dir: Annotated[
        Path,
        Field(
            title="Bpod Data Directory",
            description="Local directory where data from protocol runs are stored.",
        ),
    ]

    log_dir: Annotated[
        Path,
        Field(
            title="Bpod Log Directory",
            description="Local directory where Bpod logs are stored.",
        ),
    ]

    calibration_dir: Annotated[
        Path,
        Field(
            title="Bpod Calibration Directory",
            description="Local directory where Bpod calibration files are stored.",
        ),
    ]

    @classmethod
    def create(
        cls,
        base_dir: Path | str,
        *,
        protocol_dir: Path | str | None = None,
        data_dir: Path | str | None = None,
        log_dir: Path | str | None = None,
        calibration_dir: Path | str | None = None,
        username: str | None = None,
        metadata: "SettingsMetadata | None" = None,
    ) -> "BpodPaths":
        """Factory method to create BpodPaths with automatic subdirectory paths.

        This is the recommended way to create BpodPaths instances. It automatically
        generates subdirectory paths based on the parent_dir if not explicitly provided.

        Parameters
        ----------
        base_dir : Path | str
            Parent directory for bpod-rig specific folders and data
        protocol_dir : Path | str | None, optional
            Override for protocol directory (default: base_dir/Protocols)
        data_dir : Path | str | None, optional
            Override for data directory (default: base_dir/Data)
        log_dir : Path | str | None, optional
            Override for log directory (default: base_dir/Logs)
        calibration_dir : Path | str | None, optional
            Override for calibration directory (default: base_dir/Calibration)
        username : str | None, optional
            Username for metadata
        metadata : SettingsMetadata | None, optional
            Pre-constructed metadata object

        Returns
        -------
        BpodPaths
            Fully initialized BpodPaths instance with all subdirectory paths populated

        Examples
        --------
        >>> paths = BpodPaths.create(base_dir="/home/user/Bpod")
        """
        if not isinstance(base_dir, Path):
            base_dir = Path(base_dir)

        protocol_dir = Path(protocol_dir or base_dir / DEFAULT_PROTOCOL_DIR_NAME)
        data_dir = Path(data_dir or base_dir / DEFAULT_DATA_DIR_NAME)
        log_dir = Path(log_dir or base_dir / DEFAULT_LOG_DIR_NAME)
        calibration_dir = Path(
            calibration_dir or base_dir / DEFAULT_CALIBRATION_DIR_NAME
        )
        metadata = metadata or SettingsMetadata(username=username or None)

        return cls(
            base_dir=base_dir,
            protocol_dir=protocol_dir,
            data_dir=data_dir,
            log_dir=log_dir,
            calibration_dir=calibration_dir,
            metadata=metadata,
        )

    def verify(self) -> bool:
        dir_verified = True
        for _path in self.get_dirs().values():
            if not _path.exists():
                logger.error("Bpod subdirectory %s does not exist", _path)
                dir_verified = False
            elif not _path.is_dir():
                logger.error(
                    "Path %s exists but is not a directory",
                    _path,
                )
                dir_verified = False

        return dir_verified

    def get_dirs(self) -> dict[str, Path]:
        fields_to_skip = {"metadata", "base_dir"}
        sp_as_dict = self.model_dump()
        return {
            val.name: val
            for field in BpodPaths.model_fields
            if field not in fields_to_skip
            and isinstance((val := sp_as_dict[field]), Path)
        }
