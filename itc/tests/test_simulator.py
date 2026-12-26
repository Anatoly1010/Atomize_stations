"""Simulated spectrometer: spin response and the devices behind the control windows."""
import importlib
import os
import subprocess
import sys

import numpy as np
import pytest

import atomize.control_center.bridge_param as bridge_param
import atomize.control_center.temp_param as temp_param
import atomize.device_modules as devices
from atomize import simulator
from atomize.simulator import bridge, card, spins, tuning

LO, IF = 9720.0, 50.0
FIELD = (LO - IF) / (spins.BOHR * 2.0028)


@pytest.fixture
def simulated(monkeypatch, tmp_path):
    """Import a simulated device module; settings go to a temporary folder."""
    monkeypatch.setattr(devices, '__path__', list(devices.__path__))
    monkeypatch.setattr(bridge_param, 'path', lambda: str(tmp_path / 'bridge.param'))
    monkeypatch.setattr(temp_param, 'path', lambda: str(tmp_path / 'temp.param'))
    monkeypatch.setattr(bridge, '_path', lambda: str(tmp_path / 'simulator.json'))
    monkeypatch.setattr(sys, 'argv', [''])
    simulator.install()

    def load(name):
        monkeypatch.delitem(sys.modules, f'atomize.device_modules.{name}', raising=False)
        module = importlib.import_module(f'atomize.device_modules.{name}')
        assert 'simulator' in module.__file__
        return getattr(module, name)

    yield load
    for name in ('Micran_X_band_MW_bridge_v2', 'Lakeshore_335'):
        sys.modules.pop(f'atomize.device_modules.{name}', None)


def echo(sample, tau, phase=0.0):
    def pulse(start, length, turn):
        time = spins.DAC_STEP * np.arange(round(length / spins.DAC_STEP))
        wave = 15.6 * np.exp(-1j * (2e-3 * np.pi * IF * time + turn))
        return start, spins.fill_resonator(wave, LO)
    signal = sample.response([pulse(0, 16, phase), pulse(tau, 32, 0)], 2 * tau - 50, 300, 1e6, 1, FIELD, LO)
    time = 2 * tau - 50 + spins.ADC_STEP * np.arange(300)
    return time, signal


def test_echo_position_and_decay():
    sample = spins.Sample('Coal')
    peaks = []
    for tau in (300, 500):
        time, signal = echo(sample, tau)
        _, inverted = echo(sample, tau, np.pi)
        cycled = abs(signal - inverted) / 2
        assert abs(time[cycled.argmax()] - (2 * tau + 24)) < 8
        peaks.append(cycled.max())
    assert -400 / np.log(peaks[1] / peaks[0]) == pytest.approx(sample.tm, rel=0.02)


def test_bridge_keeps_its_settings(simulated):
    mw = simulated('Micran_X_band_MW_bridge_v2')()
    mw.mw_bridge_synthesizer(9720)
    mw.mw_bridge_att2_prd(10.5)
    assert mw.mw_bridge_synthesizer() == 'Frequency: 9720 MHz'
    assert mw.mw_bridge_att2_prd() == 'Attenuator AWG: 10.5 dB'
    assert mw.mw_bridge_att1_prd() == 'Attenuator RECT: 16.0 dB'
    assert mw.mw_bridge_cut_off() == 'Cut-off Frequency: 300 MHz'
    assert 'WORK' in mw.mw_bridge_telemetry()


def test_temperature_follows_the_set_point(simulated):
    controller = simulated('Lakeshore_335')()
    controller.tc_setpoint(50)
    assert controller.tc_setpoint() == controller.tc_temperature('B') == 50
    controller.tc_heater_range('5 W')
    assert controller.tc_heater_range() == '5 W'


def test_ringing_follows_the_resonator():
    script = ('import numpy as np\nfrom atomize.simulator import spins\n'
              'tail = abs(spins.fill_resonator(np.ones(40), spins.RESONATOR))[40 + 34]\nprint(tail)')
    tails = []
    for name in spins.RESONATORS:
        environment = dict(os.environ, **{simulator.RESONATOR_VARIABLE: name})
        output = subprocess.run([sys.executable, '-c', script], env=environment, capture_output=True, text=True)
        tails.append(float(output.stdout.split()[-1]))
    assert tails[0] < 2e-4 and tails[1] > 50 * tails[0]


def test_nuclear_sample_without_coupling_is_the_plain_line():
    plain, nuclear = spins.make_sample('Coal'), spins.make_sample('Coal with 13C (ESEEM)')
    nuclear.secular, nuclear.pseudosecular = 0 * nuclear.secular, 0 * nuclear.pseudosecular
    signals = [echo(sample, 300)[1] - echo(sample, 300, np.pi)[1] for sample in (plain, nuclear)]
    assert abs(signals[0] - signals[1]).max() < 0.01 * abs(signals[0]).max()


def test_protection_lowers_the_noise_and_shows_the_pulse():
    simulated_card = card.Card('Coal')
    simulated_card.channels = {'TRIGGER_AWG': 0, 'MW': 1, '-X': 2, '+Y': 3, 'DETECTION': 4, 'LNA_PROTECT': 5}
    detection, protection, pulse = 1 << 4, 1 << 5, 1 << 1
    setting = {'frequency': spins.RESONATOR, 'vane': 0.0, 'att1_prd': 16.0, 'att2_prd': 16.0,
               'fv_ctrl': 0.0, 'fv_prm': 0.0, 'att1_prm': 0.0, 'att2_prm': 0.0}
    pack = {'words': np.array([0, protection, protection | pulse, protection, 0, detection, 0]),
            'ticks': np.array([200, 20, 10, 20, 41, 50, 10000]), 'dac': np.zeros((0, 4)),
            'window': 100, 'shots': 1, 'field': 100.0, 'bridge': setting}
    levels = []
    for vane in (0.0, 20.0):
        setting['vane'] = vane
        signal = simulated_card._digitize(pack)
        levels.append(abs(signal[pack['noise'][::2] == card.PROTECTED_NOISE]).max())
    assert levels[0] == pytest.approx(card.LEAKAGE, rel=0.05)
    assert levels[0] == pytest.approx(10 * levels[1], rel=0.01)
    assert set(pack['noise']) == {card.PROTECTED_NOISE, card.NOISE}


def test_tuning_finds_the_best_settings():
    mw, minus, detection, protection = 1 << 1, 1 << 2, 1 << 4, 1 << 5
    setting = {'frequency': spins.RESONATOR, 'vane': 0.0, 'att1_prd': 16.0, 'att2_prd': 16.0,
               'fv_ctrl': 0.0, 'fv_prm': 0.0, 'att1_prm': 0.0, 'att2_prm': 0.0}
    field = spins.RESONATOR / (spins.BOHR * 2.0028)

    def report(vane, shift):
        packs = {n: {'words': np.array([0, protection | mw | n * minus, protection, protection | mw, protection,
                                        0, detection, 0]),
                     'ticks': np.array([100, 5, 90, 10, 20, 40, 160, 100000]), 'dac': np.zeros((0, 4)),
                     'window': 160, 'shots': 1, 'nid': n, 'field': field + shift, 'bridge': dict(setting, vane=vane)}
                 for n in (0, 1)}
        tuned = tuning.Tuning({'sample': 'Coal', 'signs': ['+x', '-x'], 'packs': packs, 'window': (0, 500),
                               'channels': {'TRIGGER_AWG': 0, 'MW': 1, '-X': 2, '+Y': 3, 'DETECTION': 4,
                                            'LNA_PROTECT': 5}})
        lines, own, best = tuned.report()
        assert tuned.angles == [90, 180]
        return float(lines[-1].split(': ')[1].split(' %')[0]), abs(own).max() / abs(best).max()

    assert report(2.5, 0.0)[0] > 95
    assert report(2.5, 8.0)[0] < 70
    assert report(60.0, 0.0)[0] < 5
