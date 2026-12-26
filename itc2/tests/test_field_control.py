"""Field window on the ITC field controller; the serial port is simulated."""

import os
import sys
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
import pyvisa
from PyQt6.QtWidgets import QApplication

import atomize.main.local_config as lconf
from atomize.control_center import field_control, field_param


@pytest.fixture
def port(monkeypatch, tmp_path):
    """Fields sent to the controller."""
    config = os.path.join(os.path.dirname(field_control.__file__), '..', 'device_modules', 'config')
    monkeypatch.setattr(lconf, 'load_config_device', lambda: config)
    monkeypatch.setattr(field_param, 'path', lambda: str(tmp_path / 'field.param'))
    monkeypatch.setattr(sys, 'argv', [''])
    port = SimpleNamespace(fields=[], missing=False)

    def write(command):
        assert command.startswith('CF ') and command.endswith(' #13 #10')
        port.fields.append(float(command.split(' ')[1]))

    def open_resource(*args, **kwargs):
        if port.missing:
            raise OSError('No such port')
        return SimpleNamespace(write=write)

    monkeypatch.setattr(pyvisa, 'ResourceManager', lambda *args: SimpleNamespace(open_resource=open_resource))
    return port


@pytest.fixture
def open_window(port):
    app = QApplication.instance() or QApplication([])
    windows = []

    def open_window(field=0):
        field_param.write_field(field)
        windows.append(field_control.MainWindow())
        return windows[-1]

    yield open_window
    for window in windows:
        window.status_timer.stop()
        window.hide()


def test_field_is_ramped_and_saved(port, open_window):
    window = open_window(3400)
    assert window.device_ok and window.Set_point.value() == 3400 and port.fields == []
    window.Set_point.setValue(3425)
    assert port.fields == [3410, 3420, 3425, 3425]
    assert window.Set_point.value() == field_param.current_field() == 3425


@pytest.mark.parametrize('start, target, step', [(8995, 9000, 10), (40, 0, 100), (3500, 3500.5, 0.1)])
def test_ramp_never_passes_the_target(port, open_window, start, target, step):
    window = open_window(start)
    window.box_ini.setValue(step)
    window.Set_point.setValue(target)
    assert port.fields[-1] == target
    assert all(min(start, target) <= field <= max(start, target) for field in port.fields)


def test_limit_of_the_controller(port, open_window):
    window = open_window()
    assert window.Set_point.maximum() == window.itc_fc.max_field


def test_window_follows_a_measurement(port, open_window):
    window = open_window(3400)
    field_param.set_lock('cw_control')
    field_control.itc.ITC_FC().magnet_field(3466.733)
    window.refresh_field_status()
    assert window.Set_point.value() == 3466.73 and window.Set_point.isReadOnly()
    field_param.clear_lock()
    window.refresh_field_status()
    port.fields.clear()
    window.Set_point.setValue(3470)
    assert port.fields[0] == 3466.733 and port.fields[-1] == 3470


def test_exit_ramps_to_zero(port, open_window):
    window = open_window(35)
    with pytest.raises(SystemExit):
        window.quit()
    assert port.fields == [25, 15, 5, 0, 0]
    assert field_param.current_field() == 0


def test_missing_port_and_reconnect(port, open_window):
    port.missing = True
    window = open_window(3400)
    assert not window.device_ok and window.label_lock.text() == 'Device offline'
    port.missing = False
    window.reconnect()
    assert window.device_ok and window.Set_point.isEnabled()


def test_check_run_does_not_change_the_saved_field(port, monkeypatch):
    field_param.write_field(3400)
    monkeypatch.setattr(sys, 'argv', ['', 'test'])
    field_control.itc.ITC_FC().magnet_field(100)
    assert field_param.current_field() == 3400 and port.fields == []
