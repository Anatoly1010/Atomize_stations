#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simulated Micran X-band MW bridge; see atomize.simulator."""
from atomize.simulator import bridge, hardware_module

_real = hardware_module('Micran_X_band_MW_bridge_v2')


class Micran_X_band_MW_bridge_v2(_real.Micran_X_band_MW_bridge_v2):

    def device_query(self, command, bytes_to_recieve):
        return bridge.respond(command)[:bytes_to_recieve]
