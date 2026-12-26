"""Panel of the offline simulator in the EPR Endstation Control tab."""
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets

from atomize import simulator
from atomize.general_modules.gui_style import REFINED_STYLES
from atomize.simulator.spins import RESONATORS, SAMPLES


class SimulatorPanel(QtWidgets.QWidget):
    log = QtCore.pyqtSignal(str)
    environment_changed = QtCore.pyqtSignal(QtCore.QProcessEnvironment)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('launcherPanel')
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground, True)
        self.start_button = QtWidgets.QPushButton('Start simulator')
        self.stop_button = QtWidgets.QPushButton('Stop simulator')
        icon_dir = Path(__file__).resolve().parents[1] / 'control_center' / 'gui'
        alignment = 'QPushButton { text-align: left; padding-left: 12px; }'
        for button, icon, style in ((self.start_button, 'run', 'BUTTON_STYLE'),
                                    (self.stop_button, 'stop', 'STOP_BUTTON_STYLE')):
            button.setIcon(QtGui.QIcon(str(icon_dir / f'icon_protocol_{icon}.ico')))
            button.setIconSize(QtCore.QSize(22, 22))
            button.setMinimumSize(208, 42)
            button.setStyleSheet(REFINED_STYLES[style] + alignment)
        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setHorizontalSpacing(48)
        layout.setVerticalSpacing(12)
        for column in range(3):
            layout.setColumnStretch(column, 1)
            layout.setColumnMinimumWidth(column, 208)
        layout.addWidget(self.start_button, 0, 0)
        layout.addWidget(self.stop_button, 1, 0)
        self.sample_box, self.resonator_box = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        for row, (name, box, items) in enumerate((('Sample', self.sample_box, SAMPLES),
                                                  ('Resonator', self.resonator_box, RESONATORS))):
            label = QtWidgets.QLabel(name)
            label.setStyleSheet(REFINED_STYLES['LABEL_STYLE'])
            box.addItems(list(items))
            box.setMinimumSize(208, 42)
            box.setStyleSheet(REFINED_STYLES['COMBO_STYLE'])
            layout.addWidget(label, row, 1, QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignRight)
            layout.addWidget(box, row, 2)
        self.status = QtWidgets.QLabel()
        self.status.setStyleSheet(REFINED_STYLES['HINT_STYLE'])
        layout.addWidget(self.status, 2, 0, 1, 3)
        self.start_button.clicked.connect(lambda: self.switch(True))
        self.stop_button.clicked.connect(lambda: self.switch(False))
        self._show(False)
        if not simulator.allowed():
            self.start_button.setEnabled(False)
            self.status.setText('Not available on the computer of the spectrometer')

    def _show(self, on):
        self.start_button.setEnabled(not on)
        self.stop_button.setEnabled(on)
        self.sample_box.setEnabled(not on)
        self.resonator_box.setEnabled(not on)
        self.status.setText(f'Simulator is on: {self.sample_box.currentText()}; {self.resonator_box.currentText()}'
                            if on else 'Simulator is off')

    def switch(self, on):
        """Set which devices the control windows opened from now on will use."""
        environment = QtCore.QProcessEnvironment.systemEnvironment()
        if on:
            environment.insert(simulator.VARIABLE, self.sample_box.currentText())
            environment.insert(simulator.RESONATOR_VARIABLE, self.resonator_box.currentText())
        self._show(on)
        self.environment_changed.emit(environment)
        self.log.emit(self.status.text() + '. Reopen the RECT, AWG, bridge, temperature and field windows.')
