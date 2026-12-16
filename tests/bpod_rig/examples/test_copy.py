import pathlib
import shutil
import tempfile
from collections.abc import Generator

import pytest

from bpod_rig.examples import calibration, copy, settings


@pytest.fixture()
def temp_dirs() -> Generator[pathlib.Path, None, None]:
    temp_dest_dir = pathlib.Path(tempfile.mkdtemp())

    yield temp_dest_dir

    shutil.rmtree(temp_dest_dir, ignore_errors=True)


class TestCopyExamples:
    def test_copy(self, temp_dirs: pathlib.Path) -> None:
        calibration_dir = temp_dirs.joinpath("calibration")
        settings_dir = temp_dirs.joinpath("settings")
        calibration_dir.mkdir()
        settings_dir.mkdir()

        copy.copy_examples("calibration", calibration_dir)
        copy.copy_examples("settings", settings_dir)

        # This will not be robust if we also start copying directories,
        # but for just files it will work for now
        expected_cal_files = get_names_in_path(calibration.__path__[0])
        expected_settings_files = get_names_in_path(settings.__path__[0])

        cal_contents = get_names_in_path(calibration_dir)
        settings_contents = get_names_in_path(settings_dir)

        for file in expected_cal_files:
            assert file in cal_contents

        for file in expected_settings_files:
            assert file in settings_contents

    def test_copy_mixed_content(
        self, temp_dirs: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Examples may contain .py files, other files and nested folders."""
        source_root = temp_dirs.joinpath("source")
        example = source_root.joinpath("protocols")
        nested = example.joinpath("my_protocol", "sub")
        nested.mkdir(parents=True)
        example.joinpath("script.py").write_text("print('hi')")
        example.joinpath("__init__.py").write_text("")
        example.joinpath("notes.txt").write_text("notes")
        example.joinpath("my_protocol", "my_protocol.py").write_text("x = 1")
        nested.joinpath("data.json").write_text("{}")
        pycache = example.joinpath("__pycache__")
        pycache.mkdir()
        pycache.joinpath("script.cpython-313.pyc").write_bytes(b"\x00")
        nested.joinpath("__pycache__").mkdir()
        nested.joinpath("__pycache__", "x.pyc").write_bytes(b"\x00")

        monkeypatch.setattr(copy.examples, "__path__", [str(source_root)])
        monkeypatch.setattr(copy.examples, "__all__", ["protocols"])

        destination = temp_dirs.joinpath("destination")
        destination.mkdir()
        copy.copy_examples("protocols", destination)

        copied = {
            str(p.relative_to(destination).as_posix())
            for p in destination.rglob("*")
            if p.is_file()
        }
        assert copied == {
            "script.py",
            "__init__.py",
            "notes.txt",
            "my_protocol/my_protocol.py",
            "my_protocol/sub/data.json",
        }

    def test_invalid_key(self) -> None:
        with pytest.raises(ValueError):
            copy.copy_examples("invalid_key", pathlib.Path())

    def test_invalid_path(self, temp_dirs: pathlib.Path) -> None:
        with pytest.raises(FileNotFoundError):
            copy.copy_examples("calibration", temp_dirs.joinpath("~~(__^·>"))
            # The directory ~~(__^·> (mouse) does not exist!


def get_names_in_path(path: pathlib.Path | str) -> list[str]:
    if isinstance(path, str):
        path = pathlib.Path(path)

    return [item.name for item in path.iterdir() if item.name != "__pycache__"]
