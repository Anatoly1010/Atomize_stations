import importlib
import os
import sys
import types
from types import SimpleNamespace
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest

import atomize.device_modules
from atomize.control_center import field_param

WINDOWS = ['cw_control', 'tr_control']


@pytest.fixture
def sent(monkeypatch):
    """Fields sent to a fake magnet; the field is 35.5 G and not locked."""
    fields = []
    magnet(monkeypatch, lambda: SimpleNamespace(magnet_field=fields.append))
    state(monkeypatch)
    return fields


def magnet(monkeypatch, driver):
    module = types.ModuleType('ITC_FC')
    module.ITC_FC = driver
    monkeypatch.setitem(sys.modules, 'atomize.device_modules.ITC_FC', module)
    monkeypatch.setattr(atomize.device_modules, 'ITC_FC', module, raising=False)


def state(monkeypatch, lock='Off', source=''):
    monkeypatch.setattr(field_param, 'read', lambda: {'Field': '35.5', 'Lock': lock, 'Source': source})


def close(name, how):
    """Close the window name: before any experiment, or after its process has ended."""
    window = importlib.import_module('atomize.control_center.' + name).MainWindow
    fake = Mock(scope_tabs=[], exit_clicked=1, pending_start=False)
    fake.calibrating.return_value = False
    fake.exp_process.is_alive.return_value = False
    if how == 'idle':
        fake.parent_conn.send.side_effect = AttributeError
    with pytest.raises(SystemExit):
        window.turn_off(fake) if how == 'idle' else window.check_process_status(fake)
    return [call.args[0] for call in fake.message.call_args_list]


@pytest.mark.parametrize('name', WINDOWS)
@pytest.mark.parametrize('how', ['idle', 'after'])
def test_closing_sets_zero_field(sent, monkeypatch, name, how):
    monkeypatch.setattr(field_param, 'write', lambda data: None)
    assert close(name, how) == []
    assert sent == [25.5, 15.5, 5.5, 0]


@pytest.mark.parametrize('name', WINDOWS)
def test_field_of_another_program_is_left(sent, monkeypatch, name):
    state(monkeypatch, 'On', name)
    close(name, 'idle')
    assert sent[-1] == 0
    sent.clear()
    state(monkeypatch, 'On', 'other')
    assert 'another program' in close(name, 'idle')[0]
    assert sent == []


@pytest.mark.parametrize('name', WINDOWS)
def test_window_closes_without_the_magnet(sent, monkeypatch, name):
    magnet(monkeypatch, sys.exit)
    assert 'not set to 0 G' in close(name, 'idle')[0]
