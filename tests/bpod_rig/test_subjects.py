"""Tests for subject identifiers and their folders."""

from pathlib import Path

import pytest

from bpod_rig.subjects import subject_dir, validate_subject


class TestSubjectDir:
    def test_layout(self, tmp_path: Path) -> None:
        assert (
            subject_dir(tmp_path, "stage1", "mouse7") == tmp_path / "stage1" / "mouse7"
        )

    @pytest.mark.parametrize(
        "subject", ["", "..", ".hidden", "a/b", "a\\b", "../x", "-flag", "a b"]
    )
    def test_rejects_unsafe_subject(self, tmp_path: Path, subject: str) -> None:
        with pytest.raises(ValueError, match="Invalid subject"):
            subject_dir(tmp_path, "stage1", subject)


class TestValidateSubject:
    def test_returns_value(self) -> None:
        assert validate_subject("mouse_7") == "mouse_7"

    @pytest.mark.parametrize("subject", ["M001", "subject-123", "mouse_7", "s1.2"])
    def test_accepts_safe_subject(self, subject: str) -> None:
        assert validate_subject(subject) == subject
