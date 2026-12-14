# TODO

## 1. Fix reinitialization path & prompt UX after failed directory verification (`bpod_rig/config/startup.py`)

- **Current behavior**: When `config.json` loads cleanly but `system_paths.verify()` fails, choosing to reinitialize routes into `_execute_shared_setup()`, which offers `defaults.DEFAULT_BPOD_PATH` instead of the failed `bpod_path`.
- **Expected behavior**: Under a reinitialization condition, refresh/repair the failed directory structure as it stands at `bpod_path` rather than resetting to `DEFAULT_BPOD_PATH`.
- **Prompt / UX redesign**: Instead of reusing `"Override default path {default_path}?"`, ask the user whether they want to *change* the Bpod directory (useful if a drive was unmounted or the folder moved) vs. refreshing the existing failed directory in place. This will require a new prompt/method on `StartupChoiceProtocol` and `CLIStartupChoiceAdapter`.
- **Side note to check**: Review whether `copy_default_files(..., override=True)` should overwrite existing user calibration/protocol files during an in-place refresh.

## 2. Avoid clobbering existing `SystemSettings` during directory reinitialization (`bpod_rig/config/startup.py`)

- **Current behavior**: Even when `config.json` loaded cleanly and only `system_paths.verify()` failed, `_execute_shared_setup()` constructs a brand-new `system_settings.SystemSettings.create(system_paths)` and overwrites `config.json`.
- **Impact**: Clobbers previously saved fields (`phone_home_opt_in`, `phone_home_id`, `debug`, `last_update_check`, `metadata.creation_date`, `metadata.username`) as well as any custom subdirectory overrides in `sys_settings.paths`.
- **Expected behavior**: Preserve the loaded `SystemSettings` instance when reinitializing an invalid directory (updating `paths` only if the user changes the directory, and updating modification time on save).

## 3. Add unit test log messages

- Review and add structured log messages / logging assertions across unit tests (e.g., verifying expected debug/info/warning logs and keeping `pytest.log` output clear and informative).

## 4. Port `_dirs_match` to `bpod_rig/IO/utils.py`

- Move the `_dirs_match` directory comparison helper out of `tests/bpod_rig/examples/test_copy.py` into `bpod_rig/IO/utils.py` so it can be reused for sanity checks during initialization if needed.
