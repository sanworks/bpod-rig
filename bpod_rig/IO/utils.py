"""Utility functions for filesystem and directory IO operations."""

import filecmp
from pathlib import Path

from bpod_rig import defaults


def dirs_match(
    expected_dir: Path,
    actual_dir: Path,
    *,
    allowed_extra: set[str] | None = None,
    allow_extra: bool = False,
) -> bool:
    """Recursively check whether two directories match in structure and file contents.

    Parameters
    ----------
    expected_dir : Path
        Reference directory whose contents must exist in `actual_dir`.
    actual_dir : Path
        Directory to compare against `expected_dir`.
    allowed_extra : set[str] | None, optional
        Top-level entry names allowed to exist only in `actual_dir` when
        `allow_extra` is False (default: None).
    allow_extra : bool, optional
        If True, allow any extra entries in `actual_dir` (and its subdirectories)
        while still verifying all entries from `expected_dir` are present and
        match byte-for-byte (default: False).

    Returns
    -------
    bool
        True if the directories match under the given rules, False otherwise.
    """
    dcmp = filecmp.dircmp(
        expected_dir,
        actual_dir,
        ignore=list(defaults.IGNORED_NAMES),
    )
    if dcmp.left_only or dcmp.funny_files or dcmp.common_funny:
        return False
    if not allow_extra and set(dcmp.right_only) != (allowed_extra or set()):
        return False

    _, mismatch, errors = filecmp.cmpfiles(
        dcmp.left, dcmp.right, dcmp.common_files, shallow=False
    )
    if mismatch or errors:
        return False

    return all(
        dirs_match(
            Path(sub.left),
            Path(sub.right),
            allow_extra=allow_extra,
        )
        for sub in dcmp.subdirs.values()
    )
