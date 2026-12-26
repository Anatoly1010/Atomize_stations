"""Simulated spectrometer: spin response and the devices behind the control windows."""
import importlib
import sys

import numpy as np
import pytest

import atomize.control_center.bridge_param as bridge_param
import atomize.control_center.temp_param as temp_param
import atomize.device_modules as devices
from atomize import simulator
from atomize.simulator import bridge, spins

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
