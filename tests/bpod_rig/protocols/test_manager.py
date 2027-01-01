"""Test loading and finding protocol."""

import re
from collections.abc import Generator
from pathlib import Path

import pytest

from bpod_rig.protocols.manager import ProtocolManager, resolve_protocol


def create_test_protocols_folder(root_path: Path) -> Path:
    """Initialize test environment with protocol directory structure.

    Creates the following structure:
    protocol_folder/
        Protocol_unique1/
            Protocol_unique1.py
        Protocol_unique2/
            Protocol_unique2.py
        Protocol_invalid1_x/
            Protocol_invalid1.py
        subfolderA/
            Protocol_matching1/
                Protocol_matching1.py
            Protocol_matching2/
                Protocol_matching2.py
        subfolderB/
            Protocol_matching1/
                Protocol_matching1.py
            Protocol_matching2/
                Protocol_matching2.py
            Protocol_unique3/
                Protocol_unique3.py
    """
    protocol_folder = root_path / "protocols"
    protocol_folder.mkdir(parents=True, exist_ok=True)

    def create_protocol_file(*path: str) -> Path:
        protocol_name = path[-1]
        dir_path = protocol_folder.joinpath(*path[:-1])
        dir_path.mkdir(parents=True, exist_ok=True)

        protocol_file = dir_path / f"{protocol_name}.py"
        protocol_file.write_text("def protocol(bpod_session):\n    pass\n")
        return protocol_file

    # Create Protocol_unique1
    create_protocol_file("Protocol_unique1", "Protocol_unique1")
    create_protocol_file("Protocol_unique2", "Protocol_unique2")
    create_protocol_file("Protocol_invalid1_x", "Protocol_invalid1")

    # Create subfolderA protocols
    create_protocol_file("subfolderA", "Protocol_matching1", "Protocol_matching1")
    create_protocol_file("subfolderA", "Protocol_matching2", "Protocol_matching2")

    # Create subfolderB protocols
    create_protocol_file("subfolderB", "Protocol_matching1", "Protocol_matching1")
    create_protocol_file("subfolderB", "Protocol_matching2", "Protocol_matching2")
    create_protocol_file("subfolderB", "Protocol_unique3", "Protocol_unique3")

    return protocol_folder


@pytest.fixture(scope="function")
def protocol_folder(
    tmp_path_factory: pytest.TempPathFactory,
) -> Generator[Path, None, None]:
    """Setup test environment once for all tests."""
    root_path = tmp_path_factory.mktemp("protocol_manager_tests")
    protocol_folder = create_test_protocols_folder(root_path)
    yield protocol_folder
    # Cleanup happens automatically with tmp_path_factory


class TestFindProtocolFile:
    """Test suite for finding protocol files."""

    def test_basic_find(self, protocol_folder: Path) -> None:
        """Test finding a unique protocol at the root level."""
        expected_path = protocol_folder / "Protocol_unique1" / "Protocol_unique1.py"

        manager = ProtocolManager(protocol_folder)
        result_path = manager.find_protocol_file("Protocol_unique1")

        assert result_path == expected_path

    def test_no_match_fail(self, protocol_folder: Path) -> None:
        """Test that an error is raised when no match is found."""
        manager = ProtocolManager(protocol_folder)
        with pytest.raises(
            FileNotFoundError, match="Protocol 'Protocol_noMatch' not found"
        ):
            manager.find_protocol_file("Protocol_noMatch")

    def test_invalid_match_fail(self, protocol_folder: Path) -> None:
        """Test that an error is raised when a file matches but is invalid."""
        manager = ProtocolManager(protocol_folder)
        with pytest.raises(
            FileNotFoundError, match="Protocol 'Protocol_invalid1' not found"
        ):
            manager.find_protocol_file("Protocol_invalid1")

    def test_subfolder_find(self, protocol_folder: Path) -> None:
        """Test finding a protocol in a subfolder."""
        expected_path = (
            protocol_folder / "subfolderB" / "Protocol_unique3" / "Protocol_unique3.py"
        )

        manager = ProtocolManager(protocol_folder)
        result_path = manager.find_protocol_file("Protocol_unique3")

        assert result_path == expected_path

    def test_ambiguous_match_unix(self, protocol_folder: Path) -> None:
        """Test with a UNIX-style path to resolve ambiguity."""
        expected_path = (
            protocol_folder
            / "subfolderA"
            / "Protocol_matching1"
            / "Protocol_matching1.py"
        )

        manager = ProtocolManager(protocol_folder)
        result_path = manager.find_protocol_file("subfolderA/Protocol_matching1")

        assert result_path == expected_path

    def test_ambiguous_match_win(self, protocol_folder: Path) -> None:
        """Test with a Windows-style path to resolve ambiguity."""
        expected_path = (
            protocol_folder
            / "subfolderA"
            / "Protocol_matching1"
            / "Protocol_matching1.py"
        )

        manager = ProtocolManager(protocol_folder)
        result_path = manager.find_protocol_file(r"subfolderA\Protocol_matching1")

        assert result_path == expected_path

    def test_ambiguous_match_subfolder(self, protocol_folder: Path) -> None:
        """Test with a subfolder path that has multiple matches."""
        expected_path = (
            protocol_folder
            / "subfolderA"
            / "Protocol_matching2"
            / "Protocol_matching2.py"
        )

        manager = ProtocolManager(protocol_folder)
        result_path = manager.find_protocol_file("subfolderA/Protocol_matching2")

        assert result_path == expected_path

    def test_ambiguous_match_fail(self, protocol_folder: Path) -> None:
        """Test that an error is raised when there are multiple matches."""
        manager = ProtocolManager(protocol_folder)
        with pytest.raises(
            ValueError, match=r"Multiple protocols found.*Protocol_matching1"
        ):
            manager.find_protocol_file("Protocol_matching1")

    def test_subfolder_ambiguous_match_fail(self, protocol_folder: Path) -> None:
        """Test that an error is raised for multiple matches across subfolders."""
        manager = ProtocolManager(protocol_folder)
        with pytest.raises(
            ValueError, match=r"Multiple protocols found.*Protocol_matching2"
        ):
            manager.find_protocol_file("Protocol_matching2")


class TestProtocolManager:
    def test_initialization(self, protocol_folder: Path) -> None:
        """Test that the ProtocolManager initializes without error."""
        manager = ProtocolManager(protocol_folder)
        assert manager.protocol_dir == protocol_folder

    def test_nonexistent_directory(self) -> None:
        """Test that initializing with a nonexistent directory raises an error."""
        non_existent_path = Path("/path/does/not/exist")
        with pytest.raises(
            FileNotFoundError, match=r"Protocol directory .* does not exist."
        ):
            ProtocolManager(non_existent_path)

    def test_load_protocols(self, protocol_folder: Path) -> None:
        manager = ProtocolManager(protocol_folder)
        assert len(manager.protocols) == 7


class TestResolveProtocol:
    def test_existing_path_skips_search(self, tmp_path: Path) -> None:
        script = tmp_path / "x.py"
        script.write_text("")

        # The protocol directory doesn't exist, so searching it would raise.
        assert resolve_protocol(str(script), tmp_path / "missing") == script

    def test_missing_path_raises(self, tmp_path: Path) -> None:
        # Names the path, not the protocol directory, which isn't searched (and here
        # doesn't exist).
        missing = tmp_path / "gone.py"
        with pytest.raises(
            FileNotFoundError,
            match=re.escape(f"Protocol file {missing} does not exist"),
        ):
            resolve_protocol(str(missing), tmp_path / "missing")

    def test_finds_by_name(self, protocol_folder: Path) -> None:
        path = resolve_protocol("Protocol_unique1", protocol_folder)
        assert (
            path
            == (protocol_folder / "Protocol_unique1" / "Protocol_unique1.py").absolute()
        )
