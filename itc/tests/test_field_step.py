"""Field window: a setting step below 1 G must move the field."""

import os
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PyQt6.QtWidgets import QApplication

from atomize.control_center import field_control, field_param


@pytest.mark.parametrize('step, expected', [(0.5, [3400.5, 3401]), (10, [3410])])
def test_ramp_with_a_small_step(monkeypatch, tmp_path, step, expected):
    app = QApplication.instance() or QApplication([])
    fields = []

    def magnet_field(field):
        fields.append(round(field, 3))
        assert len(fields) < 10, 'The ramp does not move'
        return field

    magnet = SimpleNamespace(status_flag=1, magnet_field=magnet_field)
    monkeypatch.setattr(field_control.itc, 'BH_15', lambda: magnet)
    monkeypatch.setattr(field_param, 'path', lambda: str(tmp_path / 'field.param'))
    field_param.write_field(3400)
    window = field_control.MainWindow()
    window.status_timer.stop()
    window.box_ini.setValue(step)
    window.field_locked = False
    window.Set_point.setValue(3401)
    assert fields == expected + [3401]
    window.hide()
