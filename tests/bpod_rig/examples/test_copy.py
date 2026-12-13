import pathlib

import pytest

from bpod_rig import examples
from bpod_rig.examples import copy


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


def get_relative_paths(root: pathlib.Path) -> set[pathlib.Path]:
    return {
        item.relative_to(root)
        for item in root.rglob("*")
        if "__pycache__" not in item.parts
        and item.suffix != ".pyc"
        and item.name not in copy._IGNORED_NAMES
    }
