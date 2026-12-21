#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import configparser
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget, QLabel, QDoubleSpinBox, QSpinBox, QComboBox, QPushButton, QGridLayout, QFrame, QLineEdit
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QEvent, Qt, QTimer
from atomize.general_modules.gui_style import REFINED_STYLES
import atomize.general_modules.general_functions as general
import atomize.main.local_config as lconf
import atomize.device_modules.config.config_utils as cutil
import atomize.device_modules.Tesart_Q_band_MW_bridge as tesart
import atomize.control_center.bridge_param as bridge_param
import atomize.control_center.detection_if as detection_if

_LOCK_POLL_MS = 1000
_ATT = (0.0, 31.5, 0.5)
_SWITCH_MODES = {"TM": ((1, 1), (2, 1)), "RM": ((1, 2), (2, 2)), "DIODE": ((2, 3),)}
_IF_PAIRS = ((1, 2), (3, 4))
_IF_LABELS = ("IF-TM Attenuator", "IF-RM Attenuator")
_INIT_IF = (0.0, 18.0)
_INIT_SOURCE = 15000
_INIT_SWITCH = "RM"
_REFERENCES = ("External", "Internal", "Auto")
_INIT_REFERENCE = "Auto"
_FREQ_STEP = 50


class MainWindow(QMainWindow):
    """Tesart Q-band MW bridge control: heterodyne frequency, TM and IF attenuators, switch mode.

    Temporary: the box shows the heterodyne frequency 2 * source (MHz); bridge.param still gets 2 * source + NCO.
    The MW Frequency row shows heterodyne + the DETECTION intermediate frequency of the AWG window.
    Temporary: Reference Source box (External, Internal, Auto).
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        path_to_main = os.path.dirname(os.path.abspath(__file__))
        config = configparser.ConfigParser()
        config.read(os.path.join(path_to_main, 'mw_config.ini'))
        self.nco = int(config['DEFAULT']['NCO_MHz'])

        specific = cutil.read_specific_parameters(os.path.join(lconf.load_config_device(), tesart.Tesart_Q_band_MW_bridge.config_file))
        self.src_min = int(specific['synthesizer_min'])
        self.src_max = int(specific['synthesizer_max'])

        self.bridge = None
        self.design()

        self.lock_banner = False
        if bridge_param.is_locked():
            self._show_from_file()
            self.apply_lock_state(True)
        else:
            self.initialize()

        self.lock_timer = QTimer(self)
        self.lock_timer.timeout.connect(self.refresh_lock_state)
        self.lock_timer.start(_LOCK_POLL_MS)

        self.mw_timer = QTimer(self)
        self.mw_timer.timeout.connect(self.show_mw)
        self.mw_timer.start(_LOCK_POLL_MS)
        self.show_mw()

    def design(self):
        self.setObjectName("MainWindow")
        self.setWindowTitle("Pulsed Bridge Control")
        self.setStyleSheet(REFINED_STYLES['WINDOW_STYLE'])
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gui/icon_mw.ico')))

        centralwidget = QWidget(self)
        self.setCentralWidget(centralwidget)
        grid = QGridLayout()
        grid.setContentsMargins(15, 10, 10, 10)
        grid.setVerticalSpacing(4)
        grid.setHorizontalSpacing(20)
        centralwidget.setLayout(grid)

        def label(text):
            lbl = QLabel(text)
            lbl.setFixedSize(190, 26)
            lbl.setStyleSheet(REFINED_STYLES['LABEL_STYLE'])
            return lbl

        def spin(box, v_min, v_max, value, step, suffix, func):
            box.setRange(v_min, v_max)
            box.setSingleStep(step)
            box.setValue(value)
            box.setSuffix(suffix)
            box.setFixedSize(130, 26)
            box.setStyleSheet(REFINED_STYLES['COMPACT_FIELD_STYLE'])
            box.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.PlusMinus)
            box.setKeyboardTracking(False)
            box.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            box.valueChanged.connect(func)
            return box

        def hline():
            line = QFrame()
            line.setFrameShape(QFrame.Shape.HLine)
            line.setFrameShadow(QFrame.Shadow.Sunken)
            line.setLineWidth(2)
            return line

        def att_box(func):
            box = QDoubleSpinBox()
            box.setDecimals(1)
            return spin(box, _ATT[0], _ATT[1], _ATT[1], _ATT[2], " dB", func)

        self.Freq = spin(QSpinBox(), self.to_het(self.src_min), self.to_het(self.src_max),
                         self.to_het(_INIT_SOURCE), 2 * _FREQ_STEP, " MHz", self.set_frequency)
        self.Mw = QLineEdit("")
        self.Mw.setReadOnly(True)
        self.Mw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.Mw.setFixedSize(130, 26)
        self.Mw.setStyleSheet(REFINED_STYLES['LINEEDIT_STYLE'])
        self.Mw.setToolTip("Heterodyne + DETECTION Intermediate Frequency of the AWG window")
        self.Att_hpa = att_box(self.set_att_hpa)
        self.Att_if = [att_box(lambda value, pair=pair: self.set_att_if(pair)) for pair in range(len(_IF_PAIRS))]

        def combo(items, value, func):
            box = QComboBox()
            box.addItems(list(items))
            box.setCurrentText(value)
            box.setFixedSize(130, 26)
            box.setStyleSheet(REFINED_STYLES['COMBO_STYLE'])
            box.currentIndexChanged.connect(func)
            return box

        self.Reference = combo(_REFERENCES, _INIT_REFERENCE, self.set_reference)
        self.Switch = combo(_SWITCH_MODES, _INIT_SWITCH, self.set_switch)

        self.buttons = []
        for name, func in (("Connect", self.toggle_connection), ("Status", self.status), ("Exit", self.quit)):
            btn = QPushButton(name)
            btn.setFixedSize(140, 40)
            btn.setStyleSheet(REFINED_STYLES['BUTTON_STYLE'])
            btn.clicked.connect(func)
            self.buttons.append(btn)
        self.button_connection, self.button_status, self.button_exit = self.buttons

        rows = [(label("Heterodyne Frequency"), self.Freq), (label("MW Frequency"), self.Mw),
                (label("Reference Source"), self.Reference), None,
                (label("TM Attenuator"), self.Att_hpa), None]
        rows += [(label(text), box) for text, box in zip(_IF_LABELS, self.Att_if)]
        rows += [None, (label("Switch"), self.Switch), None]

        row = 0
        for item in rows:
            if item is None:
                grid.addWidget(hline(), row, 0, 1, 2)
            else:
                grid.addWidget(item[0], row, 0)
                grid.addWidget(item[1], row, 1)
            row += 1
        for btn in self.buttons:
            grid.addWidget(btn, row, 0)
            row += 1

        self.label_lock = QLabel("")
        self.label_lock.setMinimumWidth(320)
        self.label_lock.setWordWrap(True)
        self.label_lock.setStyleSheet(REFINED_STYLES['HINT_STYLE'])
        self.label_lock.setVisible(False)
        grid.addWidget(self.label_lock, row, 0, 1, 2)
        grid.setRowStretch(row + 1, 2)
        grid.setColumnStretch(2, 2)

    # ------------------------------------------------------------ frequency
    def to_mw(self, source):
        return 2 * source + self.nco

    def to_het(self, source):
        return 2 * source

    def to_source(self, het):
        steps = round(het / 2 / _FREQ_STEP)
        return min(max(steps * _FREQ_STEP, self.src_min), self.src_max)

    def _show_frequency(self, het):
        self.Freq.blockSignals(True)
        self.Freq.setValue(het)
        self.Freq.blockSignals(False)
        self.show_mw()

    def show_mw(self):
        """MW frequency = heterodyne + the DETECTION IF last set in the AWG window."""
        if_mhz = detection_if.read()
        text = "—" if if_mhz is None else f"{self.Freq.value() + if_mhz} MHz"
        if self.Mw.text() != text:
            self.Mw.setText(text)

    def _publish_frequency(self, mw):
        data = bridge_param.read()
        data['Frequency'] = str(mw)
        bridge_param.write(data)

    # ------------------------------------------------------------ bridge
    def _connect(self):
        if self.bridge is None:
            try:
                self.bridge = tesart.Tesart_Q_band_MW_bridge()
            except (SystemExit, Exception) as e:
                general.message(f'MW bridge is not responding (is it powered on and reachable?) {e}'.strip())
            self._show_connection()
        return self.bridge is not None

    def _disconnect(self):
        if self.bridge is not None:
            try:
                self.bridge.device.close()
            except Exception:
                pass
            self.bridge = None
            self._show_connection()

    def _show_connection(self):
        connected = self.bridge is not None
        self.button_connection.setText("Disconnect" if connected else "Connect")
        self.button_connection.setStyleSheet(REFINED_STYLES['PRIMARY_BUTTON_STYLE' if connected else 'BUTTON_STYLE'])

    def toggle_connection(self):
        if self.bridge is not None:
            self._disconnect()
        elif not bridge_param.is_locked():
            self._connect()

    def _send(self, func, *args):
        """Run one bridge call; returns (ok, answer). A failure is reported and drops the connection."""
        if bridge_param.is_locked() or not self._connect():
            return False, None
        try:
            return True, func(self.bridge, *args)
        except (SystemExit, Exception) as e:
            general.message(f'MW bridge: {e}')
            self._disconnect()
            return False, None

    def set_frequency(self):
        def set_and_read(bridge, source):
            bridge.mw_bridge_synthesizer(source)
            return int(bridge.mw_bridge_synthesizer().split()[1])

        source = self.to_source(self.Freq.value())
        self._show_frequency(self.to_het(source))
        ok, answer = self._send(set_and_read, source)
        if ok:
            self._show_frequency(self.to_het(answer))
            self._publish_frequency(self.to_mw(answer))

    def set_reference(self):
        self._send(tesart.Tesart_Q_band_MW_bridge.mw_bridge_reference, self.Reference.currentText())

    def _att_value(self, box):
        value = round(box.value() / _ATT[2]) * _ATT[2]
        box.blockSignals(True)
        box.setValue(value)
        box.blockSignals(False)
        return value

    def set_att_hpa(self):
        self._send(tesart.Tesart_Q_band_MW_bridge.mw_bridge_att, self._att_value(self.Att_hpa))

    def set_att_if(self, pair):
        value = self._att_value(self.Att_if[pair])
        for path in _IF_PAIRS[pair]:
            if not self._send(tesart.Tesart_Q_band_MW_bridge.mw_bridge_att_if, path, value)[0]:
                return

    def set_switch(self):
        for number, channel in _SWITCH_MODES[self.Switch.currentText()]:
            if not self._send(tesart.Tesart_Q_band_MW_bridge.mw_bridge_switch, number, channel)[0]:
                return

    def status(self):
        """Bridge temperature and error queue, printed in the main window."""
        ok, answer = self._send(tesart.Tesart_Q_band_MW_bridge.mw_bridge_telemetry)
        if ok:
            general.message(answer)

    def initialize(self):
        """Close the TM attenuator, IF-TM 0 dB, IF-RM 18 dB, switch RM, reference Auto, source 15000 MHz."""
        if bridge_param.is_locked() or not self._connect():
            return
        widgets = [self.Att_hpa] + self.Att_if + [self.Switch, self.Reference, self.Freq]
        for widget in widgets:
            widget.blockSignals(True)
        self.Att_hpa.setValue(_ATT[1])
        for box, value in zip(self.Att_if, _INIT_IF):
            box.setValue(value)
        self.Switch.setCurrentText(_INIT_SWITCH)
        self.Reference.setCurrentText(_INIT_REFERENCE)
        self.Freq.setValue(self.to_het(_INIT_SOURCE))
        for widget in widgets:
            widget.blockSignals(False)

        steps = [self.set_att_hpa] + [lambda pair=pair: self.set_att_if(pair) for pair in range(len(_IF_PAIRS))]
        for step in steps + [self.set_switch, self.set_reference, self.set_frequency]:
            step()
            if self.bridge is None:
                return

    # ------------------------------------------------------------ bridge lock
    def _setters(self):
        return [self.Freq, self.Att_hpa] + self.Att_if + [self.Switch, self.Reference, self.button_connection, self.button_status]

    def _show_from_file(self):
        het = bridge_param.current_frequency(0) - self.nco
        if self.Freq.minimum() <= het <= self.Freq.maximum():
            self._show_frequency(het)

    def refresh_lock_state(self):
        locked = bridge_param.is_locked()
        if locked:
            self._show_from_file()
        self.apply_lock_state(locked)

    def apply_lock_state(self, locked):
        if locked == self.lock_banner:
            return
        self.lock_banner = locked
        for widget in self._setters():
            widget.setEnabled(not locked)
        self.label_lock.setVisible(locked)
        if locked:
            source = bridge_param.lock_source() or 'experiment'
            self.label_lock.setText("Bridge control locked (%s running)" % source.replace('_', ' '))
        else:
            self.label_lock.setText("")

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._show_from_file()
        super().changeEvent(event)

    # ------------------------------------------------------------ exit
    def closeEvent(self, event):
        event.ignore()
        self.quit()

    def quit(self):
        self._disconnect()
        sys.exit()


def main():
    app = QApplication(sys.argv)
    from atomize.general_modules.gui_style import apply_app_style
    apply_app_style(app, app_id='Atomize.ITC.MWBridge', desktop='mw')
    main = MainWindow()
    main.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
