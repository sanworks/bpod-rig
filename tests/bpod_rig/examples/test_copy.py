import filecmp
import pathlib

import pytest

from bpod_rig import defaults, examples
from bpod_rig.config import startup
from bpod_rig.config.bpod_paths import BpodPaths
from bpod_rig.examples import copy


@pytest.fixture
def bpod_paths(tmp_path: pathlib.Path) -> BpodPaths:
    paths = BpodPaths.create(tmp_path / "Bpod")
    startup.create_default_directories(paths)
    return paths


class TestCopyExamples:
    def test_examples_available(self) -> None:
        assert examples.__all__

    @pytest.mark.parametrize("example_name", examples.__all__)
    def test_copy(self, example_name: str, tmp_path: pathlib.Path) -> None:
        dest_dir = tmp_path / example_name
        dest_dir.mkdir()

        copy.copy_examples(example_name, dest_dir)

        source_dir = pathlib.Path(examples.__path__[0]) / example_name
        expected_items = get_relative_paths(source_dir)
        copied_items = get_relative_paths(dest_dir)

        assert copied_items == expected_items

    def test_invalid_key(self) -> None:
        with pytest.raises(ValueError):
            copy.copy_examples("invalid_key", pathlib.Path())

    @pytest.mark.parametrize("example_name", examples.__all__)
    def test_invalid_path(self, example_name: str, tmp_path: pathlib.Path) -> None:
        with pytest.raises(FileNotFoundError):
            copy.copy_examples(example_name, tmp_path.joinpath("~~(__^·>"))
            # The directory ~~(__^·> (mouse) does not exist!


class TestCopyDefaultFiles:
    @pytest.mark.parametrize("example_name", examples.__all__)
    def test_copies_examples_into_empty_dirs(
        self, example_name: str, bpod_paths: BpodPaths
    ) -> None:
        startup.copy_default_files(bpod_paths)

        source_dir = pathlib.Path(examples.__path__[0]) / example_name
        dest_dir = _get_example_dest_dir(bpod_paths, example_name)
        assert _dirs_match(source_dir, dest_dir)

    @pytest.mark.parametrize("example_name", examples.__all__)
    def test_override_false_preserves_existing_files(
        self, example_name: str, bpod_paths: BpodPaths
    ) -> None:
        dest_dir = _get_example_dest_dir(bpod_paths, example_name)
        sentinel = dest_dir / "existing_sentinel.txt"
        sentinel.write_text("keep existing")

        startup.copy_default_files(bpod_paths, override=False)

        assert sentinel.read_text() == "keep existing"
        assert [item.name for item in dest_dir.iterdir()] == ["existing_sentinel.txt"]

    @pytest.mark.parametrize("example_name", examples.__all__)
    def test_override_true_overwrites_existing_files(
        self, example_name: str, bpod_paths: BpodPaths
    ) -> None:
        startup.copy_default_files(bpod_paths)

        source_dir = pathlib.Path(examples.__path__[0]) / example_name
        dest_dir = _get_example_dest_dir(bpod_paths, example_name)
        for item in dest_dir.rglob("*"):
            if item.is_file():
                item.write_bytes(b"modified")

        startup.copy_default_files(bpod_paths, override=True)

        assert _dirs_match(source_dir, dest_dir)

    @pytest.mark.parametrize("example_name", examples.__all__)
    def test_override_mixed_overwrites_defaults_and_preserves_custom_files(
        self, example_name: str, bpod_paths: BpodPaths
    ) -> None:
        startup.copy_default_files(bpod_paths)

        source_dir = pathlib.Path(examples.__path__[0]) / example_name
        dest_dir = _get_example_dest_dir(bpod_paths, example_name)
        for item in dest_dir.rglob("*"):
            if item.is_file():
                item.write_bytes(b"modified")

        custom_file = dest_dir / "custom_user_file.txt"
        custom_file.write_text("user content")

        startup.copy_default_files(bpod_paths, override=True)

        assert custom_file.read_text() == "user content"
        assert _dirs_match(source_dir, dest_dir, allowed_extra={"custom_user_file.txt"})


def get_relative_paths(root: pathlib.Path) -> set[pathlib.Path]:
    return {
        item.relative_to(root)
        for item in root.rglob("*")
        if "__pycache__" not in item.parts
        and item.suffix != ".pyc"
        and item.name not in defaults.IGNORED_NAMES
    }


def _dirs_match(
    expected_dir: pathlib.Path,
    actual_dir: pathlib.Path,
    *,
    allowed_extra: set[str] | None = None,
) -> bool:
    dcmp = filecmp.dircmp(
        expected_dir,
        actual_dir,
        ignore=list(defaults.IGNORED_NAMES),
    )
    if (
        dcmp.left_only
        or set(dcmp.right_only) != (allowed_extra or set())
        or dcmp.funny_files
    ):
        return False

    _, mismatch, errors = filecmp.cmpfiles(
        dcmp.left, dcmp.right, dcmp.common_files, shallow=False
    )
    if mismatch or errors:
        return False

    return all(
        _dirs_match(pathlib.Path(sub.left), pathlib.Path(sub.right))
        for sub in dcmp.subdirs.values()
    )


def _get_example_dest_dir(bpod_paths: BpodPaths, example_name: str) -> pathlib.Path:
    dirs_by_name = {name.lower(): path for name, path in bpod_paths.get_dirs().items()}
    assert example_name in dirs_by_name, (
        f"No BpodPaths subdirectory matches example {example_name!r}"
    )
    return dirs_by_name[example_name]
