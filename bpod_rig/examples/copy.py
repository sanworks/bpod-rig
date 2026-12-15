import pathlib
import shutil

from bpod_rig import defaults, examples, log
from bpod_rig.IO.utils import dirs_match

logger = log.get_logger(__name__)
DEBUG = False


def copy_examples(
    source_key: str, destination: pathlib.Path, *, override_contents: bool = False
) -> None:
    """Copy example files and subdirectories to a destination directory.

    Parameters
    ----------
    source_key : str
        Name of the example package exposed in `bpod_rig.examples.__all__`.
    destination : pathlib.Path
        Existing destination directory to copy the example items into.
    override_contents : bool, optional
        If True, copy even when `destination` is non-empty and overwrite existing
        files and subdirectories (default: False).

    Raises
    ------
    ValueError
        If `source_key` is not in `bpod_rig.examples.__all__`.
    FileNotFoundError
        If `destination` does not exist.
    """
    source_modules = examples.__all__

    if source_key not in source_modules:
        raise ValueError(
            f"{source_key} is not a valid example source!\n"
            f"Valid example sources are: {', '.join(source_modules)}"
        )

    if not destination.exists():
        raise FileNotFoundError(f"{destination} does not exist!")

    logger.info("Copying %s files to %s", source_key, destination)

    destination_dir_contents = list(destination.iterdir())
    # Since we verified source_key is in __all__, this folder must exist
    source_file_dir = pathlib.Path(examples.__path__[0]) / source_key
    source_items = list(source_file_dir.iterdir())

    if len(destination_dir_contents) == 0 or override_contents:
        if len(source_items) == 0:
            logger.warning("No files to copy from %s", source_file_dir)
            return
        for item in source_items:
            if item.name in defaults.IGNORED_NAMES:
                continue
            try:
                logger.debug("Attempting to copy %s to %s...", item, destination)
                if item.is_dir():
                    shutil.copytree(
                        item,
                        destination / item.name,
                        dirs_exist_ok=override_contents,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                    )
                else:
                    shutil.copy2(item, destination)
            except Exception:
                logger.exception("Error copying %s!", item)
                raise

        if DEBUG and not dirs_match(
            source_file_dir,
            destination,
            allow_extra=bool(destination_dir_contents),
        ):
            msg = (
                f"Copied {source_key} examples in {destination}"
                f" did not match {source_file_dir}"
            )
            logger.error(msg)
            raise RuntimeError(msg)
