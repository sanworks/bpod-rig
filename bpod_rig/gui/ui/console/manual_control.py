import logging

from qtpy.QtCore import QSize, Qt
from qtpy.QtWidgets import (
    QDockWidget,
    QFrame,
    QGridLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bpod_rig import __version__ as VERSION  # NOQA: N812
from bpod_rig.gui.ui.console.module_widget import ModuleWidget
from bpod_rig.gui.ui.console.state_machine_widget import StateMachineWidget


class ManualControlContainer(QDockWidget):
    def __init__(self, logger: logging.Logger | None = None) -> None:
        super().__init__()
        self.mc_widget = ManualControl(logger)
        self.setWidget(self.mc_widget)
        self.setFloating(True)


class ManualControl(QWidget):
    """ManualControl widget containing the manual controls for the Bpod's IO."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        super().__init__()
        self.main_logger = logger or logging.getLogger(__name__)

        self.setWindowTitle("Manual Control")
        self.main_layout = QGridLayout()
        self.setLayout(self.main_layout)
        self.setFixedSize(QSize(725, 365))

        ## ===Row 1===
        self.title = QLabel()
        self.title.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        self.title.setText("Bpod Console ")
        self.title.setObjectName("manual_control_title")
        self.main_layout.addWidget(self.title, 0, 0, 1, 2)

        self.title_line = QFrame()
        self.title_line.setFrameShape(QFrame.Shape.HLine)
        self.title_line.setFrameShadow(QFrame.Shadow.Sunken)
        self.title_line.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Minimum
        )
        self.title_line.setLineWidth(5)
        self.title_line.setMidLineWidth(5)
        self.title_line.setMinimumWidth(200)

        self.main_layout.addWidget(self.title_line, 0, 2, 1, -1)

        ## ===Row 2===
        # Leftmost Column: Live Info Display
        self.live_info_layout = LiveInfoColumn()
        self.main_layout.addLayout(self.live_info_layout, 1, 0, -1, 1)

        # Middle Columns: Tabbed Controls
        self.central_tabbed_container = QTabWidget()
        self.central_tabbed_container.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.MinimumExpanding
        )
        self.state_machine_widget = StateMachineWidget()
        self.central_tabbed_container.addTab(self.state_machine_widget, "State Machine")

        # These are placeholders; will dynamically fill later
        self.central_tabbed_container.addTab(ModuleWidget(), "Module 1")
        self.central_tabbed_container.addTab(ModuleWidget(), "Module 2")
        self.central_tabbed_container.addTab(ModuleWidget(), "Module 3")
        self.main_layout.addWidget(self.central_tabbed_container, 1, 1, -1, 3)

        # Rightmost Column: Misc. Controls
        self.controls_layout = ControlsColumn()
        self.main_layout.addLayout(self.controls_layout, 1, 4, -1, 1)

    @staticmethod
    def apply_size_policy_to_layout(
        layout: QLayout,
        horizontal_policy: QSizePolicy.Policy,
        vertical_policy: QSizePolicy.Policy,
    ) -> None:
        """Apply a size policy to all widgets in a QLayout.

        Iterates over widgets in the provided QLayout and calls **setSizePolicy** on
        each widget using the horizontal_policy and vertical_policy parameters.

        :param layout: QLayout
        :param horizontal_policy: QSizePolicy.Policy
        :param vertical_policy: QSizePolicy.Policy
        """
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item is not None and (widget := item.widget()) is not None:
                widget.setSizePolicy(horizontal_policy, vertical_policy)

    @staticmethod
    def apply_max_width_to_layout(layout: QLayout, max_width: int) -> None:
        """Apply a maximum width to all widgets in a QLayout.

        Iterates over the widgets in the provided QLayout and calls
        **setMaximumWidth** on each widget using the max_width parameter.

        :param layout: QLayout
        :param max_width: int
        """
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item is not None and (widget := item.widget()) is not None:
                widget.setMaximumWidth(max_width)


class LiveInfoColumn(QVBoxLayout):
    """Live information display column for the ManualControl UI.

    Inherits from QVBoxLayout and holds the live information display components that
    populate the leftmost column in the ManualControl UI.
    """

    def __init__(self) -> None:
        super().__init__()
        # Header
        self.live_info_header = QLabel()
        self.live_info_header.setText("  Live Info  ")
        self.live_info_header.setProperty("type", "header")
        self.live_info_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self.live_info_header)

        # Current State Label and Display Field
        self.current_state_header = QLabel()
        self.current_state_header.setText("Current State")
        self.current_state_display = QLabel()
        self.current_state_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.current_state_display.setText("---")
        self.current_state_display.setProperty("type", "live-info")
        self.addWidget(self.current_state_header)
        self.addWidget(self.current_state_display)

        # Previous State Label and Display Field
        self.previous_state_header = QLabel()
        self.previous_state_header.setText("Previous State")
        self.previous_state_display = QLabel()
        self.previous_state_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.previous_state_display.setText("---")
        self.previous_state_display.setProperty("type", "live-info")
        self.addWidget(self.previous_state_header)
        self.addWidget(self.previous_state_display)

        # Last State Label and Display Field
        self.last_event_header = QLabel()
        self.last_event_header.setText("Last Event")
        self.last_event_display = QLabel()
        self.last_event_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.last_event_display.setText("---")
        self.last_event_display.setProperty("type", "live-info")
        self.addWidget(self.last_event_header)
        self.addWidget(self.last_event_display)

        # Session Time Label and Display Field
        self.session_time_header = QLabel()
        self.session_time_header.setText("Session Time")
        self.session_time_display = QLabel()
        self.session_time_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.session_time_display.setText("0:00:00")
        self.session_time_display.setProperty("type", "live-info")
        self.addWidget(self.session_time_header)
        self.addWidget(self.session_time_display)

        # COM Port Label and Display Field
        self.port_header = QLabel()
        self.port_header.setText("Port")
        self.port_display = QLabel()
        self.port_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.port_display.setText("PORT_HERE")
        self.port_display.setProperty("type", "live-info")
        self.addWidget(self.port_header)
        self.addWidget(self.port_display)

        # UI Version
        self.gui_version = QLabel()
        self.gui_version.setText(f"v{VERSION}")
        self.gui_version.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.gui_version.setObjectName("version")
        self.addWidget(self.gui_version)

        # Apply size policy to each element in the layout
        ManualControl.apply_size_policy_to_layout(
            self,
            QSizePolicy.Policy.Maximum,
            QSizePolicy.Policy.Maximum,
        )
        # Apply a max width to each element in the layout
        ManualControl.apply_max_width_to_layout(self, 150)


class ControlsColumn(QVBoxLayout):
    """Controls column for menu items and session start/stop.

    Inherits from QVBoxLayout and holds misc. QButtons and labels for menu items
    in addition to session start/stop.
    """

    def __init__(self) -> None:
        super().__init__()

        # Config Controls Header
        self.config_layout = QGridLayout()
        self.config_layout.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter
        )
        self.config_header = QLabel()
        self.config_header.setText("  Config  ")
        self.config_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.config_header.setProperty("type", "header")
        self.addWidget(self.config_header)

        # Settings/Configuration Buttons
        self.refresh_button = QPushButton()
        self.refresh_button.setText("R")
        self.refresh_button.setToolTip("Refresh Module Information")
        self.refresh_button.setMaximumSize(QSize(30, 30))
        self.settings_button = QPushButton()
        self.settings_button.setText("S")
        self.settings_button.setMaximumSize(QSize(30, 30))
        self.settings_button.setToolTip("Open settings menu")
        self.USB_button = QPushButton()
        self.USB_button.setText("U")
        self.USB_button.setMaximumSize(QSize(30, 30))
        self.USB_button.setToolTip("Configure module USB ports")
        self.sys_info_button = QPushButton()
        self.sys_info_button.setText("I")
        self.sys_info_button.setMaximumSize(QSize(30, 30))
        self.sys_info_button.setToolTip("Open system information")

        self.config_layout.addWidget(self.refresh_button, 1, 0, 1, 1)
        self.config_layout.addWidget(self.settings_button, 1, 1, 1, 1)
        self.config_layout.addWidget(self.USB_button, 2, 0, 1, 1)
        self.config_layout.addWidget(self.sys_info_button, 2, 1, 1, 1)

        self.addLayout(self.config_layout)

        # Session Controls
        self.session_controls_layout = QVBoxLayout()
        self.session_controls_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.session_controls_header = QLabel()
        self.session_controls_header.setText("  Session  ")
        self.session_controls_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.session_controls_header.setProperty("type", "header")
        self.session_controls_layout.addWidget(self.session_controls_header)

        self.session_play_pause_button = QPushButton()
        self.session_play_pause_button.setText("Play")
        self.session_play_pause_button.setMaximumSize(QSize(90, 90))
        self.session_play_pause_button.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.MinimumExpanding
        )
        self.session_controls_layout.addWidget(self.session_play_pause_button)

        self.session_stop_button = QPushButton()
        self.session_stop_button.setText("Stop")
        self.session_stop_button.setMaximumSize(QSize(90, 90))
        self.session_stop_button.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.MinimumExpanding
        )
        self.session_controls_layout.addWidget(self.session_stop_button)

        self.addLayout(self.session_controls_layout)
