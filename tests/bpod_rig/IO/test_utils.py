from pathlib import Path

from bpod_rig.IO.utils import dirs_match


def _populate_tree(root: Path, files: dict[str, bytes]) -> None:
    for rel_path, content in files.items():
        target = root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


class TestDirsMatch:
    def test_matching_nested_trees(self, tmp_path: Path) -> None:
        expected = tmp_path / "expected"
        actual = tmp_path / "actual"
        tree = {
            "top.txt": b"hello",
            "nested/sub.txt": b"world",
        }
        _populate_tree(expected, tree)
        _populate_tree(actual, tree)

        assert dirs_match(expected, actual) is True

    def test_missing_file_returns_false(self, tmp_path: Path) -> None:
        expected = tmp_path / "expected"
        actual = tmp_path / "actual"
        _populate_tree(expected, {"a.txt": b"1", "b.txt": b"2"})
        _populate_tree(actual, {"a.txt": b"1"})

        assert dirs_match(expected, actual) is False

    def test_extra_file_rules(self, tmp_path: Path) -> None:
        expected = tmp_path / "expected"
        actual = tmp_path / "actual"
        _populate_tree(expected, {"a.txt": b"1", "sub/inner.txt": b"2"})
        _populate_tree(
            actual,
            {
                "a.txt": b"1",
                "extra.txt": b"x",
                "sub/inner.txt": b"2",
            },
        )

        assert dirs_match(expected, actual) is False
        assert dirs_match(expected, actual, allowed_extra={"extra.txt"}) is True
        assert dirs_match(expected, actual, allow_extra=True) is True

        (actual / "sub" / "nested_extra.txt").write_bytes(b"y")
        assert dirs_match(expected, actual, allowed_extra={"extra.txt"}) is False
        assert dirs_match(expected, actual, allow_extra=True) is True

    def test_differing_file_contents_same_length(self, tmp_path: Path) -> None:
        expected = tmp_path / "expected"
        actual = tmp_path / "actual"
        _populate_tree(expected, {"data.bin": b"aaaa"})
        _populate_tree(actual, {"data.bin": b"bbbb"})

        assert dirs_match(expected, actual) is False

    def test_ignored_names_skipped(self, tmp_path: Path) -> None:
        expected = tmp_path / "expected"
        actual = tmp_path / "actual"
        _populate_tree(
            expected,
            {
                "keep.txt": b"ok",
                ".gitkeep": b"",
                "__pycache__/mod.pyc": b"123",
            },
        )
        _populate_tree(actual, {"keep.txt": b"ok"})

        assert dirs_match(expected, actual) is True

    def test_file_vs_dir_type_mismatch(self, tmp_path: Path) -> None:
        expected = tmp_path / "expected"
        actual = tmp_path / "actual"
        _populate_tree(expected, {"item/child.txt": b"hi"})
        _populate_tree(actual, {"item": b"not a dir"})

        assert dirs_match(expected, actual) is False
