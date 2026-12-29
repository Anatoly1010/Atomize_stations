import os
import sys
import types

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import numpy as np
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

import atomize.device_modules
import atomize.general_modules.general_functions as general
import atomize.general_modules.last_dir as ldir
from atomize.control_center import cw_control
from atomize.general_modules.csv_opener_saver import Saver_Opener

FIELD = np.arange(100., 106.)


@pytest.fixture(autouse=True)
def main_config(monkeypatch, tmp_path):
    core = os.path.join(os.path.dirname(cw_control.lconf.__file__), '..', 'config.ini')
    monkeypatch.setattr(cw_control.lconf, 'load_config', lambda: (core, str(tmp_path)))
    monkeypatch.setattr(cw_control.lconf, 'load_scripts', lambda path: str(tmp_path))


class Bench:
    """Magnet and lock-in: the output follows the field only after a wait. X is the field, Y is -field / 10."""

    def __init__(self):
        self.field = self.settled = 0
        self.phase = None
        self.one_channel = 0
        self.plots, self.images = [], []

    def magnet_field(self, field):
        self.field = field

    def lock_in_phase(self, phase):
        self.phase = phase

    def lock_in_get_data(self, *channels):
        if channels == (1, 2):
            return self.settled, -self.settled / 10
        self.one_channel += 1
        return self.settled

    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return lambda *args: 1


@pytest.fixture
def bench(monkeypatch):
    bench = Bench()
    for name in ('SR_830', 'SR_860', 'ITC_FC', 'BH_15', 'Lakeshore_335', 'Agilent_53131a'):
        module = types.ModuleType(name)
        setattr(module, name, lambda: bench)
        monkeypatch.setitem(sys.modules, f'atomize.device_modules.{name}', module)
        monkeypatch.setattr(atomize.device_modules, name, module, raising=False)
    monkeypatch.setattr(general, 'wait', lambda time: setattr(bench, 'settled', bench.field))
    monkeypatch.setattr(general, 'plot_1d', lambda name, x, y, **kwargs: bench.plots.append(np.array(y)))
    monkeypatch.setattr(general, 'plot_2d', lambda name, data, **kwargs: bench.images.append(np.array(data)))
    monkeypatch.setattr(sys, 'argv', [''])
    monkeypatch.setattr(general, 'test_flag', 'None', raising=False)
    return bench


class Connection:
    def __init__(self, file=''):
        self.file = str(file)
        self.sent = []

    def poll(self):
        return bool(self.sent) and self.sent[-1][0] == 'Open'

    def recv(self):
        return 'FL' + self.file

    def send(self, message):
        self.sent.append(message)

    def close(self):
        pass


def measure(file, y=1, two_side=0, scans=1, series=(0, 0, 0.0, 0, ''), resonator=('MD5', 0.5, 12.5), test=False):
    connection = Connection(file)
    worker = cw_control.Worker()
    settings = ('curve', 'CW', FIELD[-1], FIELD[0], 1.0, 2.0, scans, '10 ms', '50 mV', two_side)
    if test:
        worker.exp_test(connection, *settings, p12=0, p13=resonator, p14=y)
    else:
        worker.exp_on(connection, *settings, series, 0, resonator, y)
    assert not [text for kind, text in connection.sent if kind == 'Error']
    return connection


@pytest.mark.parametrize('two_side, scans', [(0, 1), (0, 3), (1, 1), (1, 3)])
def test_both_channels_belong_to_the_set_field(bench, tmp_path, two_side, scans):
    file = tmp_path / 'run.csv'
    measure(file, two_side=two_side, scans=scans)
    x, first, second = np.genfromtxt(file, delimiter=',').T
    np.testing.assert_allclose(x, FIELD)
    np.testing.assert_allclose(first, FIELD)
    np.testing.assert_allclose(second, -FIELD / 10)
    assert bench.plots[-1].shape == (2, len(FIELD)) and bench.one_channel == 0


def test_without_y_the_file_has_two_columns(bench, tmp_path):
    file = tmp_path / 'run.csv'
    measure(file, y=0, two_side=1)
    np.testing.assert_allclose(np.genfromtxt(file, delimiter=','), np.c_[FIELD, FIELD])
    assert bench.plots[-1].shape == (len(FIELD),)
    assert 'Y (V)' not in file.read_text()


def header_values(file):
    lines = [line[1:].split(':', 1) for line in file.read_text().splitlines() if line.startswith('#') and ':' in line]
    return {name.strip(): value.strip() for name, value in lines}


def test_resonator_goes_to_the_lock_in_and_the_header(bench, tmp_path):
    file = tmp_path / 'run.csv'
    measure(file)
    values = header_values(file)
    assert bench.phase == 12.5
    assert values['Resonator'] == 'MD5' and values['Lock In Phase'] == '12.5 deg'
    assert values['Modulation Ampl'] == '2.0 V (1.0 G)' and values['Modulation Calibration'] == '0.5 G/V'
    assert 'Field (G), X (V), Y (V)' in file.read_text()
    measure(file, resonator=('New', None, 3.0))
    values = header_values(file)
    assert values['Modulation Ampl'] == '2.0 V' and values['Modulation Calibration'] == 'not measured'


@pytest.mark.parametrize('fmt', ['csv', 'h5'])
@pytest.mark.parametrize('y', [0, 1])
def test_series_keeps_every_repetition_and_channel(bench, tmp_path, fmt, y):
    if fmt == 'h5':
        pytest.importorskip('h5py')
    file = tmp_path / f'series.{fmt}'
    file.touch()
    for k in range(6):
        measure('', y=y, series=(1, k, 60.0 * k, 60, str(file)))
    opener = Saver_Opener()
    data = opener.open_2d(str(file))[1]
    names = {file.name}
    if y and fmt == 'csv':
        names.add('series_1.csv')
        data = np.array([data, opener.open_2d(str(tmp_path / 'series_1.csv'))[1]])
    expected = np.tile(FIELD, (6, 1))
    np.testing.assert_allclose(data, [expected, -expected / 10] if y else expected, rtol=1e-6)
    assert {path.name for path in tmp_path.iterdir()} == names
    if fmt == 'h5':
        np.testing.assert_allclose(opener.open_h5_axes(str(file))['sweep'], 60.0 * np.arange(6))
    assert len(bench.images) == 2
    assert bench.images[-1].shape == ((2, len(FIELD), 6) if y else (len(FIELD), 6))


@pytest.mark.parametrize('y', [0, 1])
@pytest.mark.parametrize('two_side', [0, 1])
def test_check_before_the_run_passes(bench, y, two_side, monkeypatch):
    monkeypatch.setattr(general, 'scans', lambda number: range(1, number + 1))
    connection = measure('', y=y, two_side=two_side, test=True)
    assert connection.sent[-1][0] == 'test'


# ----- resonator file and window -----

def write(folder, text):
    (folder / cw_control.RESONATORS_FILE).write_text(text, encoding='utf-8')


@pytest.fixture
def config(monkeypatch, tmp_path):
    folder = tmp_path / 'device_config'
    folder.mkdir()
    monkeypatch.setattr(cw_control.lconf, 'load_config_device', lambda: str(folder))
    return folder


TWO = '[A]\nmodulation = 0,5   ; G per V\nphase = 10 ; deg\ncalibrated = 2026, BDPA\n[Б 2]\nmodulation =\nphase = -20.5\n'


def test_user_file_wins_and_the_shipped_one_is_the_reserve(config, capsys):
    shipped = cw_control.load_resonators()
    assert shipped
    write(config, TWO)
    assert cw_control.load_resonators() == {'A': (0.5, 10.0), 'Б 2': (None, -20.5)}
    write(config, TWO + '[C]\nmodulation = 1\nphase = ten\n[D]\nmodulation = 1\n')
    assert list(cw_control.load_resonators()) == ['A', 'Б 2']
    assert 'resonator C is skipped' in capsys.readouterr().out
    for broken in ('no sections', '', '[A]\nphase = 1\n[A]\nphase = 2\n'):
        write(config, broken)
        assert cw_control.load_resonators() == shipped


@pytest.fixture
def window(config, monkeypatch):
    monkeypatch.setattr(ldir, 'save', lambda *args: None)
    write(config, TWO)
    app = QApplication.instance() or QApplication([])
    window = cw_control.MainWindow()
    yield window
    window.deleteLater()
    app.processEvents()


def test_window_shows_the_amplitude_of_the_resonator(window):
    assert window.cur_resonator == 'A' and window.save_y == 1
    assert window.label_4.text() == 'Lock In Amplitude (1.00 G)'
    window.combo_resonator.setCurrentText('Б 2')
    assert window.label_4.text() == 'Lock In Amplitude'
    window.combo_resonator.setCurrentText('A')
    window.box_lock_ampl.setValue(1.0)
    assert window.label_4.text() == 'Lock In Amplitude (0.50 G)'


def test_preset_keeps_resonator_and_channel_and_old_presets_open(window, tmp_path, capsys):
    file = tmp_path / 'preset.cw'
    window.combo_resonator.setCurrentText('Б 2')
    window.checkbox_save_y.setCheckState(Qt.CheckState.Unchecked)
    window.save_file(str(file))
    window.combo_resonator.setCurrentText('A')
    window.checkbox_save_y.setCheckState(Qt.CheckState.Checked)
    window.open_file(str(file))
    assert window.cur_resonator == 'Б 2' and window.save_y == 0
    text = file.read_text()
    window.combo_resonator.setCurrentText('A')
    file.write_text(''.join(text.splitlines(keepends=True)[:11]))
    window.open_file(str(file))
    assert window.cur_resonator == 'A' and window.save_y == 0
    file.write_text(text.replace('Б 2', 'Lost'))
    window.open_file(str(file))
    assert window.cur_resonator == 'A'
    assert 'Lost' in capsys.readouterr().out


def test_series_keeps_the_settings_of_its_first_run(window, monkeypatch):
    started = []

    class Process:
        def __init__(self, target, args):
            started.append(args[-2:])

        def start(self):
            pass

        def is_alive(self):
            return False

    monkeypatch.setattr(cw_control, 'Process', Process)
    monkeypatch.setattr(cw_control.field_param, 'set_lock', lambda name: None)
    monkeypatch.setattr(cw_control.temp_param, 'set_lock', lambda name: None)
    monkeypatch.setattr(window, 'ask_series_file', lambda: 1)
    window.checkbox_repeat.setCheckState(Qt.CheckState.Checked)
    window.start()
    window.combo_resonator.setCurrentText('Б 2')
    window.checkbox_save_y.setCheckState(Qt.CheckState.Unchecked)
    window.rep_index, window.rep_continue = 1, 1
    window.start()
    window.run_main_experiment()
    window.start()
    window.timer.stop()
    assert started == [(('A', 0.5, 10.0), 1)] * 3 + [(('Б 2', None, -20.5), 0)]


def test_field_is_back_at_the_start_before_the_save_dialog(bench, tmp_path):
    fields = []

    class Dialog(Connection):
        def recv(self):
            fields.append(bench.field)
            return super().recv()

    connection = Dialog(tmp_path / 'run.csv')
    cw_control.Worker().exp_on(connection, 'curve', 'CW', FIELD[-1], FIELD[0], 1.0, 2.0, 1, '10 ms', '50 mV', 0, p12=0)
    assert not [text for kind, text in connection.sent if kind == 'Error']
    assert fields == [FIELD[0]]
