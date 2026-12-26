#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simulated field controller; the set field is published in field.param."""
import sys

from atomize.simulator import hardware_module

_real = hardware_module('BH_15')


class BH_15(_real.BH_15):

    def __init__(self):
        argv = sys.argv
        sys.argv = [argv[0] if argv else '', 'test']
        try:
            super().__init__()
        finally:
            sys.argv = argv
        self.test_flag = argv[1] if len(argv) > 1 else 'None'

    def fc_test_leds(self, force=False):
        pass

    def device_write(self, command):
        pass

    def device_query(self, command):
        return ''
