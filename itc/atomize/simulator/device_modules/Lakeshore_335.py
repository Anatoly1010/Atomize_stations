#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simulated temperature controller; the set point is kept in temp.param."""
from types import SimpleNamespace

import atomize.control_center.temp_param as temp_param
from atomize.simulator import hardware_module

_real = hardware_module('Lakeshore_335')


class Lakeshore_335(_real.Lakeshore_335):
    heater_range = 2

    def _connect(self):
        self.status_flag = 1
        self.config['interface'] = 'rs232'
        self.device = SimpleNamespace(write=self._write, query=self._query)

    def _write(self, command):
        if command.startswith('SETP'):
            temp_param.write_status(setpoint=float(command.split(',')[1]))
        elif command.startswith('RANGE'):
            self.heater_range = int(command.split(',')[1])

    def _query(self, command):
        if command.startswith(('KRDG', 'SETP')):
            return str(temp_param.current_setpoint() or 80.0)
        if command.startswith('RANGE'):
            return str(self.heater_range)
        if command.startswith('HTR'):
            return '10.0'
        if command.startswith('OUTMODE'):
            return '1,2,0'
        return '0'
