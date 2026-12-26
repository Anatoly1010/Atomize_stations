import os
import sys
import threading
import time

import numpy as np
import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

import atomize.general_modules.general_functions as general
from atomize.control_center import cw_calibration, cw_control
from atomize.math_modules.modulation_calibration import modulated_line
from test_cw_control import TWO, Bench, bench, config, main_config, window, write

pytest.importorskip('scipy')
GAIN, WIDTH, CENTER, PHASE = 0.675, 0.7, 3400.4, 323.5


class LineBench(Bench):
    """Lock-in with a line of known modulation and phase; the output follows the field after a wait."""

    def __init__(self):
        super().__init__()
        self.random = np.random.default_rng(1)
        self.voltage = 0
        self.signal = 0.004
        self.true_phase = PHASE
        self.fields = []

    def magnet_field(self, field):
        super().magnet_field(field)
        self.fields.append(field)

    def lock_in_ref_amplitude(self, text):
        self.voltage = float(text.split(' ')[0])

    def lock_in_get_data(self, *channels):
        assert channels == (1, 2)
        line = modulated_line([self.settled], CENTER, WIDTH, GAIN*self.voltage)[0]
        value = self.signal*(line*np.exp(1j*np.radians(self.true_phase - self.phase))
                             + 0.005*(self.random.standard_normal() + 1j*self.random.standard_normal()) + 0.1)
        return value.real, value.imag


@pytest.fixture
def line(bench, monkeypatch):
    line = LineBench()
    for name in (cw_calibration.LOCK_IN, cw_calibration.MAGNET):
        monkeypatch.setattr(f'atomize.device_modules.{name}.{name}', lambda: line)
    monkeypatch.setattr(general, 'wait', lambda time: setattr(line, 'settled', line.field))
    monkeypatch.setattr(general, 'test_flag', 'None')
    monkeypatch.setattr(sys, 'argv', [''])
    return line


class Connection:
    def __init__(self, stop_after=None):
        self.sent = []
        self.stop_after = stop_after

    def send(self, message):
        self.sent.append(message)

    def poll(self):
        return self.stop_after is not None and len(self.sent) > self.stop_after

    def recv(self):
        return 'exit'

    def close(self):
        pass


@pytest.fixture
def settings(tmp_path):
    top = cw_calibration.MAX_AMPLITUDE
    return {'name': 'New', 'sample': 'BDPA', 'field': np.round(3390 + 0.1*np.arange(201), 3),
            'amplitudes': np.linspace(0.1*top, top, 5), 'scans': 1, 'tc': '10 ms', 'sensitivity': '50 mV',
            'field_cal': 0, 'file': str(tmp_path / 'calibrations' / 'new.csv')}


def run(settings, test=False, **kwargs):
    connection = Connection(**kwargs)
    cw_calibration.measure(connection, settings, test)
    return connection.sent[-1]


@pytest.mark.parametrize('phase', [PHASE, 20., 170., 250.])
def test_gain_and_phase_are_found_and_checked(line, settings, phase):
    line.true_phase = phase
    kind, result = run(settings)
    assert kind == 'Result', result
    assert result['gain'] == pytest.approx(GAIN, rel=0.02)
    assert result['phase'] == pytest.approx(phase, abs=1)
    assert abs(result['check']) < 1
    assert not result['warnings']
    data = np.genfromtxt(settings['file'], delimiter=',')
    assert data.shape == (201, 11)
    assert line.field == settings['field'][0]


def test_scans_are_averaged(line, settings):
    settings['scans'] = 4
    first = run({**settings, 'scans': 1})[1]['gain_error']
    assert run(settings)[1]['gain_error'] < 0.75*first


def test_overload_no_line_and_stop(line, settings):
    line.signal = 0.1
    kind, text = run(settings)
    assert kind == 'Error' and 'exceeds the sensitivity' in text
    line.signal = 1e-9
    line.random = np.random.default_rng(3)
    settings['field'] = settings['field'] - 200
    kind, text = run(settings)
    assert kind == 'Error' and 'ine' in text
    assert os.path.exists(settings['file'])
    line.signal = 0.004
    assert run(settings, stop_after=40)[0] == 'Stopped'
    assert line.field == settings['field'][0]


def test_field_calibration_is_used(line, settings, monkeypatch):
    for name, value in (('FIELD_NMR', ()), ('FIELD_C2', 1e-9), ('FIELD_C1', 1.), ('FIELD_C0', -14.)):
        monkeypatch.setattr(cw_control, name, value, raising=False)
    settings['field_cal'] = 1
    run(settings, stop_after=5)
    assert line.field == pytest.approx(3390 + 14 - 0.0116, abs=0.01)


# ----- resonator file -----

def test_added_resonator_leaves_the_rest_of_the_file(config):
    write(config, '; first line\n' + TWO + '\n; about C\n[C]\nmodulation = 1\nphase = 2\n')
    cw_control.save_resonator('New 1', 0.67512, 323.46, '2026-12-26, BDPA')
    assert cw_control.load_resonators() == {
        'A': (0.5, 10.0), 'Б 2': (None, -20.5), 'C': (1.0, 2.0), 'New 1': (0.6751, 323.5)}
    before = (config / cw_control.RESONATORS_FILE).read_text()
    cw_control.save_resonator('Б 2', 2, 5, 'x')
    text = (config / cw_control.RESONATORS_FILE).read_text()
    assert cw_control.load_resonators()['Б 2'] == (2.0, 5.0)
    assert list(cw_control.load_resonators()) == ['A', 'Б 2', 'C', 'New 1']
    assert '; first line' in text and '\n\n; about C\n[C]' in text and text.count('[Б 2]') == 1
    assert (config / (cw_control.RESONATORS_FILE + '.bak')).read_text() == before


def test_added_resonator_without_a_user_file_keeps_the_shipped_ones(config):
    shipped = cw_control.load_resonators()
    cw_control.save_resonator('New', 1, 2, 'x')
    assert cw_control.load_resonators() == {**shipped, 'New': (1.0, 2.0)}


@pytest.mark.parametrize('name, good', [('MD5-FEL', 1), ('Б 2', 1), ('', 0), ('a]', 0), ('a;b', 0), ('DEFAULT', 0)])
def test_names(name, good):
    assert cw_control.valid_name(name) == bool(good)


# ----- window -----

class Thread(threading.Thread):
    """Instead of the process; like a process, it has its own copy of the connection."""

    def __init__(self, target, args):
        connection = type(args[0])(os.dup(args[0].fileno()))
        super().__init__(target=target, args=(connection, *args[1:]), daemon=True)


@pytest.fixture
def calibration(window, line, monkeypatch):
    monkeypatch.setattr(cw_calibration, 'Process', Thread)
    for module in (cw_calibration.field_param, cw_calibration.temp_param):
        monkeypatch.setattr(module, 'set_lock', lambda name: None)
        monkeypatch.setattr(module, 'clear_lock', lambda: None)
    window.box_st_field.setValue(3350)
    window.box_end_field.setValue(3450)
    window.checkbox_field_cal.setChecked(False)
    window.action_calibration.trigger()
    calibration = window.calibration
    calibration.name.setText('Fresh  one')
    yield calibration
    calibration.stop()
    wait_for(calibration)
    calibration.timer.stop()
    calibration.hide()


def wait_for(calibration):
    end = time.monotonic() + 20
    while calibration.running() and time.monotonic() < end:
        calibration.check_messages()
        time.sleep(0.005)
    assert not calibration.running()


def finish(calibration):
    calibration.start()
    wait_for(calibration)
    QApplication.processEvents()


def test_from_the_menu_to_the_list_of_the_cw_window(calibration, window, config, monkeypatch):
    assert calibration.isVisible() and calibration.center.value() == 3400
    window.action_calibration.trigger()
    assert window.calibration is calibration
    assert not calibration.button_add.isEnabled()
    finish(calibration)
    assert calibration.button_add.isEnabled(), calibration.status.text()
    assert list((config.parent / 'cw_calibrations').iterdir())
    calibration.button_add.click()
    assert window.cur_resonator == 'Fresh one'
    gain, phase = window.resonators['Fresh one']
    assert gain == pytest.approx(GAIN, rel=0.02) and phase == pytest.approx(PHASE, abs=1)
    assert window.label_4.text().endswith(f'({window.cur_lock_ampl*gain:.2f} G)')
    assert 'BDPA' in (config / cw_control.RESONATORS_FILE).read_text()

    asked = []
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: asked.append(args) or QMessageBox.StandardButton.No)
    calibration.name.setText('A')
    calibration.button_add.click()
    assert asked and window.resonators['A'] == (0.5, 10.0)
    calibration.name.setText('a]')
    calibration.button_add.click()
    assert 'a]' not in window.resonators


def test_wrong_phase_cannot_be_added(calibration, line):
    set_phase = line.lock_in_phase
    line.lock_in_phase = lambda phase: set_phase(-phase)
    finish(calibration)
    assert not calibration.button_add.isEnabled()
    assert 'phase is not correct' in calibration.status.text()


def test_cw_and_calibration_exclude_each_other(calibration, window, monkeypatch, capsys):
    monkeypatch.setattr(window, 'measuring', lambda: True)
    calibration.start()
    assert not calibration.running() and 'Stop the measurement' in calibration.status.text()
    monkeypatch.setattr(window, 'measuring', lambda: False)
    calibration.start()
    window.start()
    assert not hasattr(window, 'exp_process')
    window.turn_off()
    assert calibration.stopping
    assert 'calibration' in capsys.readouterr().out
    assert not calibration.close() and calibration.isVisible()
    wait_for(calibration)
    assert calibration.status.text() == 'Stopped'
    assert calibration.close()


def test_crashed_process_is_reported(calibration, monkeypatch):
    monkeypatch.setattr(cw_calibration, 'measure', lambda connection, settings, test: connection.close())
    finish(calibration)
    assert 'unexpectedly' in calibration.status.text()
