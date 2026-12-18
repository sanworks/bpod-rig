import logging
import sys
from pathlib import Path

from qtpy import QtWidgets

from bpod_rig.gui.ui.console import ManualControl

logging.basicConfig()
main_logger = logging.getLogger()
main_logger.setLevel(logging.NOTSET)
main_logger.debug("Logging Started!")


def launch_gui() -> None:
    existing_app = QtWidgets.QApplication.instance()
    if existing_app is None:
        app = QtWidgets.QApplication(sys.argv)
    elif isinstance(existing_app, QtWidgets.QApplication):
        app = existing_app
    else:
        raise TypeError(
            f"Expected QApplication instance, got {type(existing_app).__name__}"
        )

    app.setStyle("Fusion")
    mc = ManualControl(main_logger)

    stylesheets = get_stylesheets(Path("./bpod_rig/gui/qss"))
    apply_stylesheet(app, stylesheets, "base")
    apply_stylesheet(mc, stylesheets, "manual_control_interface")

    # mc.show()
    app.exec()


def get_stylesheets(style_sheet_dir: Path) -> dict[str, Path]:
    stylesheets: dict[str, Path] = {}

    if style_sheet_dir.exists():
        all_stylesheets_glob = style_sheet_dir.glob("*.qss")
        for stylesheet_path in all_stylesheets_glob:
            stylesheets[stylesheet_path.stem] = stylesheet_path
    else:
        raise FileExistsError(f"Style sheet dir {style_sheet_dir} does not exist!")

    return stylesheets


def apply_stylesheet(
    widget: QtWidgets.QWidget | QtWidgets.QApplication,
    stylesheets: dict[str, Path],
    to_apply: str,
) -> None:
    if to_apply in stylesheets:
        with stylesheets[to_apply].open() as f:
            style = f.read()
            widget.setStyleSheet(style)
    else:
        main_logger.error("%s not found in stylesheets directory!", to_apply)
