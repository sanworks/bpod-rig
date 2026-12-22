"""Subject identifiers and where their data is stored."""

import re
from pathlib import Path

# The subject becomes a folder name: no separators, no leading dot.
_SUBJECT_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def validate_subject(subject: str) -> str:
    """Check that a subject identifier is usable as a folder name.

    Returns
    -------
        The subject, unchanged.

    Raises
    ------
    ValueError
        If the subject contains path separators, spaces or other unsafe characters,
        or starts with ``.`` or ``-``.
    """
    if not _SUBJECT_PATTERN.fullmatch(subject):
        raise ValueError(
            f"Invalid subject {subject!r}: use letters, digits, '_', '-' and '.', "
            "and don't start with '.' or '-'."
        )
    return subject


def subject_dir(data_dir: Path, protocol: str, subject: str) -> Path:
    """Return the folder holding all sessions of a subject on a protocol.

    Parameters
    ----------
    data_dir
        Directory holding all session data.
    protocol
        Name of the protocol.
    subject
        Subject identifier; validated with :func:`validate_subject`.

    Returns
    -------
        ``<data_dir>/<protocol>/<subject>``. The folder is not created.
    """
    return data_dir / protocol / validate_subject(subject)
