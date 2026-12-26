#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Insys_FPGA with the simulated card: the real module runs unchanged, only the
vendor library, the board ownership file and the ini files are replaced.
"""
import ctypes
from types import SimpleNamespace

from atomize.simulator import hardware_module, sample_name, tuning
from atomize.simulator.card import Card

_real = hardware_module('Insys_FPGA')


class _Library:
    """ctypes that returns the simulated card instead of libNvsbLib.so."""

    def __init__(self):
        self.card = None
        self.cdll = SimpleNamespace(LoadLibrary=self._load)

    def _load(self, path):
        self.card = Card(sample_name())
        return self.card

    def __getattr__(self, name):
        return getattr(ctypes, name)


_real.ctypes = _Library()
_status = _real.insys_status
_real.insys_status = SimpleNamespace(
    status_path=_status.status_path, REBOOT_REQUIRED=_status.REBOOT_REQUIRED,
    CARD_NOT_FOUND=_status.CARD_NOT_FOUND, card_present=lambda: True, claim=lambda path=None: 'simulator',
    is_owner=lambda owner, path=None: True, ensure_available=lambda path=None: None,
    release=lambda owner, path=None: None, require_reboot=lambda owner, path=None: None)


class Insys_FPGA(_real.Insys_FPGA):

    def __init__(self):
        super().__init__()
        # the simulated bridge has no I/Q errors to correct
        self.iq_cal_on_awg = False
        self.rx_cal_on_adc = False
        if self.test_flag != 'test':
            self._card = _real.ctypes.card
            self._card.channels = self.channel_dict_pulser

    def digitizer_at_exit(self, *args, **kwargs):
        self._finished_experiment = True
        return super().digitizer_at_exit(*args, **kwargs)

    def pulser_close(self):
        super().pulser_close()
        if self.test_flag != 'test' and getattr(self, '_finished_experiment', False):
            self._finished_experiment = False
            step = 0.4 * self.dec_coef
            tuning.start({'sample': sample_name(), 'channels': self.channel_dict_pulser,
                          'signs': list(self.detection_phase_list), 'packs': self._card.first_packs,
                          'window': (self.win_left * step, self.win_right * step)})

    def _set_stream_buffer_kb(self, kb):
        if self.test_flag != 'test':
            self._card.buffer_bytes = int(kb) * 1024

    def _rewrite_ini(self, file_ini, transform):
        pass
