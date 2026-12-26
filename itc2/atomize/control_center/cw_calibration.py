#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import re
import sys
import time
import importlib
import numpy as np
from multiprocessing import Process, Pipe
from PyQt6.QtWidgets import QMainWindow, QWidget, QLabel, QDoubleSpinBox, QSpinBox, QComboBox, QPushButton, QLineEdit, QGridLayout, QFrame, QProgressBar, QMessageBox
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QTimer
from atomize.general_modules.gui_style import REFINED_STYLES
import atomize.main.local_config as lconf
import atomize.control_center.field_param as field_param
import atomize.control_center.temp_param as temp_param
import atomize.control_center.cw_control as cw_control

LOCK_IN, MAGNET = 'SR_830', 'ITC_FC'
# modulation voltage range of the lock-in
MIN_AMPLITUDE, MAX_AMPLITUDE = 0.004, 5.0
# the line must not be distorted by the lock-in, so the wait is never shorter
TC_WAIT = max(cw_control.TC_WAIT, 5)
# phase error of the check spectrum that is still good, deg
MAX_CHECK_ANGLE = 2
UNITS = {'V': 1, 'mV': 1e-3, 'uV': 1e-6}


class Stopped(Exception):
    pass


class CalibrationWindow(QMainWindow):
    """
    Calibration of a new resonator with one narrow line: lock-in phase and
    modulation in G per V. Opened from the menu of the CW EPR window
    """
    def __init__(self, cw):
        super().__init__()
        self.cw = cw
        self.result = None
        self.process = None
        self.stopping = False
        self.testing = False
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_messages)
        self.design()

    def design(self):
        self.setWindowTitle("Resonator Calibration")
        self.setStyleSheet(REFINED_STYLES['WINDOW_STYLE'])
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gui/icon_cw.ico')))
        central = QWidget(self)
        self.setCentralWidget(central)
        self.grid = QGridLayout(central)
        self.grid.setContentsMargins(15, 10, 10, 10)
        self.grid.setVerticalSpacing(4)
        self.grid.setHorizontalSpacing(20)
        self.row = 0

        center = (self.cw.cur_start_field + self.cw.cur_end_field) / 2
        self.name = self.add_text("Resonator Name", "")
        self.sample = self.add_text("Sample", "BDPA")
        self.add_line()
        self.center = self.add_box("Center Field", center, 0, 15000, 1, 1, " G")
        self.sweep = self.add_box("Sweep Width", 20, 1, 1000, 1, 1, " G")
        self.step = self.add_box("Field Step", 0.1, 0.01, 10, 0.01, 2, " G")
        self.add_line()
        self.low = self.add_box("Lowest Amplitude", MAX_AMPLITUDE / 10, MIN_AMPLITUDE, MAX_AMPLITUDE, 0.1, 3, " V")
        self.high = self.add_box("Highest Amplitude", MAX_AMPLITUDE, MIN_AMPLITUDE, MAX_AMPLITUDE, 0.1, 3, " V")
        self.number = self.add_box("Number of Amplitudes", 5, 3, 20)
        self.scans = self.add_box("Scans per Amplitude", 1, 1, 100)
        self.time_constant = self.add_combo("Lock In Time Constant", self.cw.combo_tc)
        self.sensitivity = self.add_combo("Lock In Sensitivity", self.cw.combo_sens)
        self.add_line()

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedSize(130, 15)
        self.progress.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.progress.setStyleSheet(REFINED_STYLES['PROGRESS_STYLE'])
        self.add_row("Progress", self.progress)
        self.values = { name: self.add_row(name, QLabel('')) for name in ("Modulation", "Lock In Phase", "Line Width", "Phase Check") }
        for label in self.values.values():
            label.setStyleSheet(REFINED_STYLES['LABEL_STYLE'])
        self.status = QLabel("Find the line in the CW EPR window first")
        self.status.setWordWrap(True)
        self.status.setFixedWidth(340)
        self.status.setStyleSheet(REFINED_STYLES['HINT_STYLE'])
        self.grid.addWidget(self.status, self.row, 0, 1, 2)
        self.row += 1
        self.add_line()

        self.button_start = self.add_button("Start", self.start)
        self.button_stop = self.add_button("Stop", self.stop)
        self.button_add = self.add_button("Add to CW EPR", self.add_resonator)
        self.button_add.setEnabled(False)
        self.grid.setRowStretch(self.row, 2)
        self.grid.setColumnStretch(2, 2)

    def add_row(self, text, widget):
        label = QLabel(text)
        label.setFixedSize(190, 26)
        label.setStyleSheet(REFINED_STYLES['LABEL_STYLE'])
        self.grid.addWidget(label, self.row, 0)
        self.grid.addWidget(widget, self.row, 1)
        self.row += 1
        return widget

    def add_line(self):
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        self.grid.addWidget(line, self.row, 0, 1, 2)
        self.row += 1

    def add_text(self, text, value):
        line = QLineEdit(value)
        line.setFixedSize(130, 26)
        line.setStyleSheet(REFINED_STYLES['LINEEDIT_STYLE'])
        return self.add_row(text, line)

    def add_box(self, text, value, low, high, step = 1, decimals = 0, suffix = ""):
        box = QDoubleSpinBox() if decimals else QSpinBox()
        if decimals:
            box.setDecimals(decimals)
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(value)
        box.setSuffix(suffix)
        box.setFixedSize(130, 26)
        box.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.PlusMinus)
        box.setStyleSheet(REFINED_STYLES['COMPACT_FIELD_STYLE'])
        return self.add_row(text, box)

    def add_combo(self, text, source):
        combo = QComboBox()
        combo.addItems([source.itemText(i) for i in range(source.count())])
        combo.setCurrentText(source.currentText())
        combo.setFixedSize(130, 26)
        combo.setStyleSheet(REFINED_STYLES['COMBO_STYLE'])
        return self.add_row(text, combo)

    def add_button(self, text, func):
        button = QPushButton(text)
        button.setFixedSize(140, 40)
        button.setStyleSheet(REFINED_STYLES['BUTTON_STYLE'])
        button.clicked.connect(func)
        self.grid.addWidget(button, self.row, 0)
        self.row += 1
        return button

    def say(self, text):
        self.status.setText(text)
        self.status.setMinimumHeight( self.status.heightForWidth( self.status.width() ) )

    def running(self):
        return self.process is not None

    def closeEvent(self, event):
        if self.running():
            event.ignore()
            self.stop()
            self.say('The calibration is stopping, then the window can be closed')

    def settings(self):
        half = self.sweep.value() / 2
        points = int( round( 2 * half / self.step.value() ) ) + 1
        start = self.center.value() - half
        name = ' '.join( self.name.text().split() )
        # the raw spectra stay next to the settings of the station
        folder = os.path.join(os.path.dirname(lconf.load_config_device()), 'cw_calibrations')
        file = re.sub(r'[^\w-]+', '_', name or 'resonator') + time.strftime('_%Y-%m-%d_%H-%M-%S.csv')
        return { 'name': name, 'sample': ' '.join( self.sample.text().split() ),
                 'field': np.round( start + self.step.value() * np.arange(points), 3 ),
                 'amplitudes': np.round( np.linspace(self.low.value(), self.high.value(), self.number.value()), 3 ),
                 'scans': self.scans.value(), 'tc': self.time_constant.currentText(),
                 'sensitivity': self.sensitivity.currentText(), 'field_cal': self.cw.field_cal,
                 'file': os.path.join(folder, file) }

    def start(self):
        if self.running():
            return
        if self.cw.measuring():
            self.say('Stop the measurement in the CW EPR window first')
            return
        if self.high.value() < 2 * self.low.value():
            self.say('The highest amplitude must be at least twice the lowest one')
            return
        self.run_settings = self.settings()
        if self.run_settings['field'][0] < 0:
            self.say('The field range starts below 0 G')
            return
        self.result = None
        self.stopping = False
        self.button_add.setEnabled(False)
        for label in self.values.values():
            label.setText('')
        self.say('Checking the settings')
        self.button_start.setStyleSheet(REFINED_STYLES['PRIMARY_BUTTON_STYLE'])
        field_param.set_lock('cw_control')
        temp_param.set_lock('cw_control')
        self.launch(True)

    def launch(self, test):
        self.testing = test
        self.connection, child = Pipe()
        self.process = Process(target = measure, args = (child, self.run_settings, test))
        self.process.start()
        # a crashed process is noticed only if this end is closed here
        child.close()
        self.timer.start(200)

    def stop(self):
        if not self.running():
            return
        self.stopping = True
        try:
            self.connection.send('exit')
        except OSError:
            pass

    def check_messages(self):
        final = None
        try:
            while final is None and self.connection.poll():
                kind, value = self.connection.recv()
                if kind == 'Status':
                    self.progress.setValue(value)
                elif kind == 'Text':
                    self.say(value)
                else:
                    final = (kind, value)
        except (EOFError, OSError):
            final = ('Error', 'The calibration process ended unexpectedly')
        if final is None:
            return

        self.timer.stop()
        self.process.join()
        self.process = None
        kind, value = final
        if kind == 'Tested' and not self.stopping:
            self.launch(False)
            return
        field_param.clear_lock()
        temp_param.clear_lock()
        self.progress.setValue(0)
        self.button_start.setStyleSheet(REFINED_STYLES['BUTTON_STYLE'])
        if kind == 'Result':
            self.show_result(value)
        elif kind == 'Error':
            self.say(value)
        elif kind == 'Failure':
            self.say('The calibration failed, see the output of the main window')
            self.cw.message(value)
        else:
            self.say('Stopped')

    def show_result(self, result):
        self.result = result
        self.values["Modulation"].setText(f"{result['gain']:.4g} ± {result['gain_error']:.2g} G/V")
        self.values["Lock In Phase"].setText(f"{result['phase']:.1f} ± {result['angle_error']:.1f} deg")
        self.values["Line Width"].setText(f"{result['width']:.2f} G")
        self.values["Phase Check"].setText(f"{result['check']:.1f} deg left")
        notes = list(result['warnings'])
        good = abs(result['check']) <= MAX_CHECK_ANGLE + 3 * result['check_error']
        if not good:
            notes.insert(0, 'The check spectrum still has signal in Y: the phase is not correct. Repeat the calibration.')
        self.say('\n'.join(notes + [f"Spectra: {self.run_settings['file']}"]))
        self.button_add.setEnabled(good)

    def add_resonator(self):
        name = ' '.join( self.name.text().split() )
        if not cw_control.valid_name(name):
            self.say('Enter a resonator name without the signs [ ] ; #')
            return
        if name in self.cw.resonators and QMessageBox.question(self, 'Resonator Calibration',
                f'Replace the calibration of {name}?') != QMessageBox.StandardButton.Yes:
            return
        try:
            cw_control.save_resonator(name, self.result['gain'], self.result['phase'],
                f"{time.strftime('%Y-%m-%d')}, {self.run_settings['sample']}")
            self.cw.reload_resonators(name)
        except (OSError, RuntimeError, ValueError) as e:
            self.say(f'The resonator was not saved: {e}')
            return
        self.say(f'{name} is added and selected in the CW EPR window')


def measure(connection, settings, test):
    """
    Record the line at every amplitude, fit phase and modulation, and record it
    once more with the new phase. Runs in its own process; with test = True only
    the settings are checked, without the devices
    """
    import traceback

    try:
        sys.argv = ['', 'test'] if test else ['']
        import atomize.general_modules.general_functions as general
        general.test_flag = 'test' if test else 'None'
        import atomize.general_modules.csv_opener_saver as openfile
        from atomize.math_modules.modulation_calibration import calibrate, remaining_angle

        lock_in = getattr(importlib.import_module(f'atomize.device_modules.{LOCK_IN}'), LOCK_IN)()
        magnet = getattr(importlib.import_module(f'atomize.device_modules.{MAGNET}'), MAGNET)()

        field, amplitudes, scans = settings['field'], settings['amplitudes'], settings['scans']
        value, unit = settings['tc'].split(' ')
        point_wait = f'{TC_WAIT * int(value)} {unit}'
        number, unit = settings['sensitivity'].split(' ')
        full_scale = float(number) * UNITS[unit]
        total = (len(amplitudes) + 1) * scans * len(field)
        done = 0
        position = field[0]

        def set_field(b):
            nonlocal position
            position = b
            if settings['field_cal'] and cw_control.FIELD_NMR is not None:
                c2, c1, c0 = cw_control.FIELD_C2, cw_control.FIELD_C1, cw_control.FIELD_C0
                b = (-c1 + np.sqrt(c1**2 - 4 * c2 * (c0 - b))) / (2 * c2)
            magnet.magnet_field( round( float(b), 3 ) )

        def go_to_start():
            while position - 10 > field[0]:
                set_field(position - 10)
            set_field(field[0])

        def record(amplitude, phase, label):
            nonlocal done
            lock_in.lock_in_ref_amplitude( f'{amplitude} V' )
            lock_in.lock_in_phase( phase )
            data = np.zeros( (len(field), 2) )
            plot = 'None'
            for scan in range(1, scans + 1):
                go_to_start()
                general.wait('2000 ms')
                general.wait(point_wait)
                for i, b in enumerate(field):
                    set_field(b)
                    general.wait(point_wait)
                    data[i] = ( data[i] * (scan - 1) + np.array( lock_in.lock_in_get_data(1, 2) ) ) / scan
                    plot = general.plot_1d('Calibration', field, tuple(data.T), label = label, xname = 'Field',
                        xscale = 'G', yname = 'Intensity', yscale = 'V', pr = plot)
                    done += 1
                    if not test:
                        connection.send( ('Status', int(100 * done / total)) )
                    if connection.poll() and connection.recv() == 'exit':
                        raise Stopped
            if not test and np.abs(data).max() >= full_scale:
                raise ValueError(f"The signal at {amplitude} V exceeds the sensitivity {settings['sensitivity']}. "
                                 'Choose a larger value.')
            return data

        lock_in.lock_in_time_constant( settings['tc'] )
        lock_in.lock_in_ref_frequency( '100 kHz' )
        lock_in.lock_in_sensitivity( settings['sensitivity'] )
        try:
            spectra = []
            for amplitude in amplitudes:
                if not test:
                    connection.send( ('Text', f'Measuring at {amplitude} V') )
                spectra.append( record(amplitude, 0, f'{amplitude} V') )

            if test:
                result = {'angle': 0.0}
            else:
                header = '\n'.join( [f"Date: {time.strftime('%d-%m-%Y %H-%M-%S')}", 'Experiment: CW EPR resonator calibration',
                    f"Resonator: {settings['name']}", f"Sample: {settings['sample']}", f"Time Constant: {settings['tc']}",
                    f"Sensitivity: {settings['sensitivity']}", f'Number of Scans: {scans}', 'Lock In Phase: 0 deg',
                    f"Field Calibration: {'NMR' if settings['field_cal'] and cw_control.FIELD_NMR is not None else 'off'}", '-' * 50,
                    'Field (G), ' + ', '.join(f'X {a} V (V), Y {a} V (V)' for a in amplitudes)] )
                os.makedirs(os.path.dirname(settings['file']), exist_ok = True)
                openfile.Saver_Opener().save_data(settings['file'], np.column_stack( [field] + spectra ), header = header)

                connection.send( ('Text', 'Fitting the spectra') )
                signals = np.array( [ data[:, 0] + 1j * data[:, 1] for data in spectra ] )
                result = calibrate(field, amplitudes, signals)
                for amplitude, data, fit in zip(amplitudes, result.pop('data'), result.pop('fit')):
                    general.plot_1d('Calibration Fit', field, (data.real, fit), label = f'{amplitude} V', xname = 'Field',
                        xscale = 'G', yname = 'Intensity', yscale = 'V')
                connection.send( ('Text', 'Checking the new phase') )

            result['phase'] = round( result['angle'] % 360, 1 )
            check = record(amplitudes[-1], result['phase'], 'Check')
            if not test:
                result['check'] = remaining_angle(field, amplitudes[-1], check[:, 0] + 1j * check[:, 1], result)
                # one spectrum instead of all of them
                result['check_error'] = result['angle_error'] * len(amplitudes)**0.5
        finally:
            lock_in.lock_in_sensitivity( '1 V' )
            lock_in.lock_in_ref_amplitude( f'{amplitudes[0]} V' )
            go_to_start()

        connection.send( ('Tested', '') if test else ('Result', result) )
    except Stopped:
        connection.send( ('Stopped', '') )
    except ValueError as e:
        connection.send( ('Error', str(e)) )
    except BaseException as e:
        connection.send( ('Failure', f"{type(e)} \n{str(e)} \n{traceback.format_exc()}") )
    finally:
        connection.close()
