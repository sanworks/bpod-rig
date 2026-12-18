import datetime
from pathlib import Path
from typing import TypedDict

import pytest
from pydantic import ValidationError

import bpod_rig
from bpod_rig.config.base import ModelWithMetadata, SettingsMetadata
from bpod_rig.config.bpod_paths import BpodPaths
from bpod_rig.config.system_settings import SystemSettings


class TestMetadataModel:
    def test_default(self):
        """Tests the default values of the SettingsMetadata model."""
        bm = SettingsMetadata()
        assert bm.creation_date == datetime.date.today()
        assert bm.modified_datetime is None
        assert bm.username == "BpodUser"

    def test_good_manual_vals(self):
        """Tests creating a SettingsMetadata model with valid manual values."""
        past_creation_date = datetime.date(2025, 1, 1)
        past_save_datetime = datetime.datetime(2025, 2, 1)
        new_user = "TestUser"

        bm = SettingsMetadata(
            creation_date=past_creation_date,
            modified_datetime=past_save_datetime,
            username=new_user,
        )

        assert bm.creation_date == past_creation_date
        assert bm.modified_datetime == past_save_datetime
        assert bm.username == new_user

    def test_validator_failure(self):
        """Tests that pydantic validators raise ValidationErrors for bad data."""
        with pytest.raises(ValidationError):
            future_creation_date = datetime.date(3000, 1, 1)
            SettingsMetadata(creation_date=future_creation_date)

        with pytest.raises(ValidationError):
            future_save_datetime = datetime.datetime.now() + datetime.timedelta(hours=1)
            SettingsMetadata(modified_datetime=future_save_datetime)

        with pytest.raises(ValidationError):
            too_long_username = "a" * 200
            SettingsMetadata(username=too_long_username)

        with pytest.raises(ValidationError):
            too_short_username = ""
            SettingsMetadata(username=too_short_username)


class _SampleModel(ModelWithMetadata):
    value: int = 1


class TestModelWithMetadata:
    def test_forward_username(self):
        model = _SampleModel(username="Alice")  # type: ignore[call-arg]
        assert model.metadata.username == "Alice"

    def test_explicit_metadata_takes_precedence(self):
        model = _SampleModel(
            metadata=SettingsMetadata(username="Explicit"),
            username="Ignored",  # type: ignore[call-arg]
        )
        assert model.metadata.username == "Explicit"

    def test_update_modification_time(self):
        model = _SampleModel(metadata=SettingsMetadata())
        assert model.metadata.modified_datetime is None

        model.update_modification_time()

        assert isinstance(model.metadata.modified_datetime, datetime.datetime)


class BpodPathsDict(TypedDict):
    base_dir: Path
    protocol_dir: Path
    data_dir: Path
    log_dir: Path
    calibration_dir: Path


class TestBpodPathsModel:
    @pytest.fixture
    def paths(self, tmp_path: Path) -> BpodPathsDict:
        """Fixture to provide a common set of Bpod-specific path objects."""
        working_dir = tmp_path
        base_dir = working_dir.joinpath("Bpod")
        return {
            "base_dir": base_dir,
            "protocol_dir": base_dir.joinpath("Protocols"),
            "data_dir": base_dir.joinpath("Data"),
            "log_dir": base_dir.joinpath("Logs"),
            "calibration_dir": base_dir.joinpath("Calibration"),
        }

    def test_pass_username(self, paths: BpodPathsDict):
        sp = BpodPaths.create(base_dir=paths["base_dir"], username="valid_username")
        # Does username get forwarded properly to the SettingsMetadata object
        assert sp.metadata.username == "valid_username"

        # Does the SettingsMetadata object get properly forwarded
        md = SettingsMetadata()
        sp2 = BpodPaths.create(
            base_dir=paths["base_dir"], metadata=md, username="beepbop"
        )
        assert sp2.metadata.username != "beepbop"

    def test_validation(self, paths: BpodPathsDict):
        """Tests validation for the bpod_id field."""
        # No path, fails validation
        with pytest.raises(TypeError):
            BpodPaths.create()  # type: ignore

        # path is wrong type
        with pytest.raises(TypeError):
            BpodPaths.create(base_dir=1234)  # type: ignore

        bp = BpodPaths.create(base_dir=paths["base_dir"])
        assert bp.base_dir == paths["base_dir"]

    def test_default_factory(self, paths: BpodPathsDict):
        """Tests that the Bpod-specific paths are constructed correctly."""
        bp = BpodPaths.create(base_dir=paths["base_dir"])
        assert bp.base_dir == paths["base_dir"]
        assert bp.protocol_dir == paths["protocol_dir"]
        assert bp.data_dir == paths["data_dir"]
        assert bp.log_dir == paths["log_dir"]
        assert bp.calibration_dir == paths["calibration_dir"]

    def test_create_from_str_base_dir(self, tmp_path: Path):
        base_dir = tmp_path / "Bpod"
        bp = BpodPaths.create(base_dir=str(base_dir))

        assert bp.base_dir == base_dir
        assert bp.protocol_dir == base_dir / "Protocols"
        assert bp.data_dir == base_dir / "Data"
        assert bp.log_dir == base_dir / "Logs"
        assert bp.calibration_dir == base_dir / "Calibration"

    def test_create_with_custom_subdirs(self, tmp_path: Path):
        base_dir = tmp_path / "Bpod"
        bp = BpodPaths.create(
            base_dir=base_dir,
            protocol_dir=tmp_path / "CustomProtocols",
            data_dir=tmp_path / "CustomData",
            log_dir=tmp_path / "CustomLogs",
            calibration_dir=tmp_path / "CustomCalibration",
        )

        assert bp.protocol_dir == tmp_path / "CustomProtocols"
        assert bp.data_dir == tmp_path / "CustomData"
        assert bp.log_dir == tmp_path / "CustomLogs"
        assert bp.calibration_dir == tmp_path / "CustomCalibration"

    def test_get_dirs(self, paths: BpodPathsDict):
        bp = BpodPaths.create(base_dir=paths["base_dir"])

        assert bp.get_dirs() == {
            "Protocols": paths["protocol_dir"],
            "Data": paths["data_dir"],
            "Logs": paths["log_dir"],
            "Calibration": paths["calibration_dir"],
        }

    def test_verify_all_exist(self, paths: BpodPathsDict):
        bp = BpodPaths.create(base_dir=paths["base_dir"])
        for subdir in bp.get_dirs().values():
            subdir.mkdir(parents=True, exist_ok=True)

        assert bp.verify() is True

    def test_verify_missing_subdir(self, paths: BpodPathsDict):
        bp = BpodPaths.create(base_dir=paths["base_dir"])
        for name, subdir in bp.get_dirs().items():
            if name != "Logs":
                subdir.mkdir(parents=True, exist_ok=True)

        assert bp.verify() is False

    def test_verify_file_instead_of_dir(self, paths: BpodPathsDict):
        bp = BpodPaths.create(base_dir=paths["base_dir"])
        for name, subdir in bp.get_dirs().items():
            if name != "Logs":
                subdir.mkdir(parents=True, exist_ok=True)
        bp.log_dir.parent.mkdir(parents=True, exist_ok=True)
        bp.log_dir.write_text("not a directory")

        assert bp.verify() is False


class TestSystemSettingsModel:
    @pytest.fixture
    def paths(self, tmp_path: Path) -> dict[str, BpodPaths]:
        """Fixture to provide a common set of path objects for tests."""
        working_dir = tmp_path
        bpod_dir = working_dir.joinpath("Bpod")
        system_paths = BpodPaths.create(base_dir=bpod_dir)
        return {"system_paths": system_paths}

    def test_not_paths(self):
        with pytest.raises(ValidationError):
            SystemSettings.create(paths=12345)  # type: ignore

    def test_default(self, paths: dict[str, BpodPaths]):
        """Tests that the default system settings are constructed correctly."""
        settings = SystemSettings.create(paths=paths["system_paths"])

        assert settings.current_version == bpod_rig.__version__
        assert settings.last_update_check is None
        assert settings.phone_home_id is None
        assert not settings.phone_home_opt_in
        assert not settings.debug
        assert settings.paths == paths["system_paths"]

    def test_update_modification_time(self, paths: dict[str, BpodPaths]):
        settings = SystemSettings.create(paths=paths["system_paths"])
        assert settings.metadata.modified_datetime is None
        assert settings.paths.metadata.modified_datetime is None

        settings.update_modification_time()

        assert isinstance(settings.metadata.modified_datetime, datetime.datetime)
        assert isinstance(settings.paths.metadata.modified_datetime, datetime.datetime)
