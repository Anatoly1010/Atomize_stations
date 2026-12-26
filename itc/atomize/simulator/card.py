#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simulated Insys FM214x3GDA card.

Has the functions of libNvsbLib.so that Insys_FPGA calls. It decodes the timing
words and the DAC samples it is given, plays every pack for its real duration and
returns the digitizer stream in the format of the card.
"""
import time
from collections import deque
from functools import partial

import numpy as np

import atomize.control_center.field_param as field_param
from atomize.simulator import bridge, spins

TICK = 3.2                   # ns
AWG_DELAY = 160.0            # ns, from TRIGGER_AWG to the pulse
RECT_ADVANCE = 51.2          # ns, the protection stays closed 32 ns after a RECT pulse, as after an AWG one
RECEIVER_DELAY = 290.0       # ns, from the resonator to the digitizer
B1_FULL = 1e3 / (4 * 12)     # MHz, pi/2 = 12 ns at 100 %, rotary vane 0 dB
ATTENUATION = 16.0           # dB, channel attenuator at which B1_FULL is reached
FIELD_OFFSET = 6.5           # G, real minus set field
RECEIVER_PHASE = np.exp(2.2j)
NOISE = 20.0                 # mV per sample and shot
PROTECTED_NOISE = 3.0        # mV, the same behind the closed protection
TRANSIENT = 40.0             # mV, end of the receiver protection
LEAKAGE = 40.0               # mV, full-power pulse through the protection
RINGING = 20e3               # mV, full-power pulse without the protection
ADC_UNIT = 1500 / 32768      # mV
ADC_LIMIT = 8191
HEADER = -1437269761
BUFFERS = 16

_ANSWERS = {'initBrd': 2, 'closeBrd': 2, 'getDAC_ChanNum': 2, 'getStreamBufNum': BUFFERS}
_FUNCTIONS = (
    'initBrd', 'closeBrd', 'getDAC_ChanNum', 'getStrmBufSizeb', 'rst_GIM', 'setZero_GIM', 'setSync_GIM',
    'getGIM_swComp_GIM_status', 'DAC_Start', 'AdcStreamStart', 'AdcStreamGetBufState', 'AdcStreamGetBuf_ptr',
    'getStreamBufNum', 'write_DAC_data', 'rstDACFIFO_GIM', 'setDACWriteEnable_GIM', 'rstFIFO_GIM',
    'setWriteEnable_GIM', 'setFIFOCnt_GIM', 'set1stChanImpLen_GIM', 'setId_GIM', 'setGIM_mode',
    'setDACEnable_GIM', 'setEnable_GIM', 'setSelect_GIM', 'setSwitchEn_GIM', 'writeIP', 'AdcStreamGetBuf_buf')


class Card:

    def __init__(self, sample):
        self.sample = spins.make_sample(sample)
        self.noise = np.random.default_rng()
        self.channels = {}
        self.buffer_bytes = 1024 * 1024
        self._clear()
        # partial objects accept the ctypes attributes restype and argtypes
        for name in _FUNCTIONS:
            method = getattr(self, '_' + name, None) or partial(self._answer, name)
            setattr(self, name, partial(method))

    def _clear(self):
        self.pack = {'dac': np.zeros((0, 4)), 'shots': 1, 'window': 0, 'nid': 0}
        self.running = self.following = None
        self.stream, self.stream_size = [], 0
        self.ready, self.ready_count = deque(), 0
        self.first_packs = {}

    @staticmethod
    def _answer(name, *args):
        return _ANSWERS.get(name, 1)

    def _initBrd(self):
        self._clear()
        return 2

    def _closeBrd(self):
        self.running = self.following = None
        return 2

    def _getStrmBufSizeb(self):
        return self.buffer_bytes

    def _write_DAC_data(self, data, size):
        size = getattr(size, 'value', size)
        self.pack['dac'] = np.array(data[:size], dtype=float).reshape(-1, 4)
        return 1

    def _writeIP(self, data, size):
        size = getattr(size, 'value', size)
        words = np.ctypeslib.as_array(data, (size,)).copy().view(np.uint32).astype(np.int64)
        self.pack['words'] = words[0::8] & 0x7FFF
        self.pack['ticks'] = (words[0::8] >> 16) | (words[1::8] << 16)
        return 1

    def _setFIFOCnt_GIM(self, bank, shots):
        self.pack['shots'] = max(1, int(shots))
        return 1

    def _set1stChanImpLen_GIM(self, bank, window):
        self.pack['window'] = int(getattr(window, 'value', window))
        return 1

    def _setId_GIM(self, bank, nid, _):
        self.pack['nid'] = int(nid)
        return 1

    def _setSwitchEn_GIM(self, state):
        if state and 'words' in self.pack:
            self._play()
            self.following = dict(self.pack)
        return 1

    def _AdcStreamStart(self):
        self._switch()
        return 1

    def _getGIM_swComp_GIM_status(self):
        self._play()
        return int(self.following is None)

    def _AdcStreamGetBufState(self):
        self._play()
        return self.ready_count

    def _AdcStreamGetBuf_buf(self, target):
        data = self.ready.popleft()
        np.frombuffer(target, dtype=np.int32)[:data.size] = data
        return 1

    def _switch(self):
        """Start the prepared pack; field and bridge settings are those of this moment."""
        self.running, self.following = self.following, None
        self.running['field'] = field_param.current_field() + FIELD_OFFSET
        self.running['bridge'] = bridge.read()
        self.running['duration'] = self.running['shots'] * self.running['ticks'].sum() * TICK * 1e-9
        self.running['end'] = time.monotonic() + self.running['duration']
        if self.running['nid'] < 512:
            self.first_packs.setdefault(self.running['nid'], self.running)

    def _play(self):
        """Finish the running pack if its time is over; the last pack is repeated."""
        now = time.monotonic()
        if self.running is None or now < self.running['end'] or len(self.ready) >= BUFFERS - 2:
            return
        self._send(self.running)
        if self.following is not None:
            self._switch()
        else:
            self.running['end'] = max(self.running['end'] + self.running['duration'], now)

    def _send(self, pack):
        if 'signal' not in pack:
            pack['signal'] = self._digitize(pack)
        signal, shots = pack['signal'], pack['shots']
        packet = np.zeros(8 + 2 * signal.size, dtype=np.int32)
        packet[0], packet[2] = HEADER, pack['nid']
        data = shots * signal.view(float) \
            + np.sqrt(shots) * pack['noise'] * self.noise.standard_normal(2 * signal.size, dtype=np.float32)
        packet[8:] = np.clip(np.round(data / ADC_UNIT), -ADC_LIMIT * shots, ADC_LIMIT * shots)
        self.stream.append(packet)
        self.stream_size += packet.size
        size = self.buffer_bytes // 4
        while self.stream_size >= size:
            data = np.concatenate(self.stream)
            self.ready.append(data[:size])
            self.ready_count += 1
            self.stream, self.stream_size = [data[size:]], data.size - size

    def _gates(self, pack, name):
        """Intervals in ticks when a TTL channel is on."""
        state = (pack['words'] >> self.channels[name]) & 1
        edges = np.append(0, np.cumsum(pack['ticks']))
        change = np.flatnonzero(np.diff(np.concatenate(([0], state, [0]))))
        return edges[change].reshape(-1, 2)

    def _drive(self, pack):
        """Drive of the resonator as a list of (start in ns, waveform in MHz at 0.8 ns)."""
        return self._merge([part[:2] for part in self._parts(pack)])

    def _parts(self, pack):
        """Separate pulses as (start in ns, waveform in MHz at 0.8 ns, name), in the order of time."""
        setting = pack['bridge']
        level = {n: B1_FULL * min(1.0, 10 ** ((ATTENUATION - setting[n]) / 20)) * 10 ** (-setting['vane'] / 20)
                 for n in ('att1_prd', 'att2_prd')}
        parts, used = [], 0
        # the bridge emits at LO - IF: the IF phase enters the microwave with the opposite sign
        for begin, end in self._gates(pack, 'TRIGGER_AWG'):
            size = 4 * int(end - begin)
            dac = pack['dac'][used:used + size]
            used += size
            wave = (dac[:, 2] + 1j * dac[:, 0]) / 32767
            parts.append((begin * TICK + AWG_DELAY, level['att2_prd'] * wave, 'Amplitude of the pulse'))
        phase = {n: self._gates(pack, n) for n in ('-X', '+Y')}
        for begin, end in self._gates(pack, 'MW'):
            on = {n: any(b < end and e > begin for b, e in g) for n, g in phase.items()}
            turn = {(0, 0): 1, (1, 0): -1, (0, 1): -1j, (1, 1): 1j}[(on['-X'], on['+Y'])]
            turn = turn * np.exp(-1j * np.deg2rad(setting['fv_ctrl']))
            parts.append((begin * TICK - RECT_ADVANCE, np.full(4 * int(end - begin), level['att1_prd'] * turn), 'Power of the RECT pulse'))
        parts = sorted((p for p in parts if p[1].size), key=lambda p: p[0])
        return [(t, wave, f'{name} at {t - parts[0][0]:.0f} ns') for t, wave, name in parts]

    @staticmethod
    def _merge(parts):
        """Join pulses that are closer than the ringing of the resonator."""
        merged = []
        for start, wave in parts:
            if merged:
                first, before = merged[-1]
                shift = int(round((start - first) / spins.DAC_STEP))
                if shift < before.size + spins.RING_SAMPLES:
                    joined = np.zeros(max(before.size, shift + wave.size), complex)
                    joined[:before.size] = before
                    joined[shift:shift + wave.size] += wave
                    merged[-1] = (first, joined)
                    continue
            merged.append((start, wave.astype(complex)))
        return merged

    def _digitize(self, pack):
        """Signal of one shot at the digitizer in mV."""
        setting = pack['bridge']
        synthesizer = setting['frequency']
        points = pack['window'] * 8
        gate = self._gates(pack, 'DETECTION')
        start = (gate[0, 0] * TICK if len(gate) else 0.0) - RECEIVER_DELAY
        pulses = [(t, spins.fill_resonator(w, synthesizer)) for t, w in self._drive(pack)]
        period = pack['ticks'].sum() * TICK
        signal = self.sample.par['signal'] * self.sample.response(
            pulses, start, points, period, pack['shots'], pack['field'], synthesizer)

        times = start + spins.ADC_STEP * np.arange(points)
        transient = np.zeros(points)
        leak = np.full(points, RINGING / B1_FULL)
        noise = np.full(points, NOISE)
        for begin, end in self._gates(pack, 'LNA_PROTECT') * TICK:
            closed = (times >= begin) & (times < end)
            signal[closed] = 0
            leak[closed] = LEAKAGE / B1_FULL
            noise[closed] = PROTECTED_NOISE
            after = times >= end
            transient[after] += TRANSIENT * np.exp(-(times[after] - end) / 12)
        passed = np.zeros(points, complex)
        for begin, wave in pulses:
            place = ((times - begin) / spins.DAC_STEP).astype(int)
            inside = (times >= begin) & (place < wave.size)
            passed[inside] += leak[inside] * wave[place[inside]]
        signal += passed
        pack['gain'] = 10 ** (-(setting['att1_prm'] + setting['att2_prm']) / 20)
        pack['noise'] = pack['gain'] * np.repeat(noise, 2)
        pack['ringing'] = pack['gain'] * abs(passed + transient)[noise == NOISE].max(initial=0)
        turn = RECEIVER_PHASE * np.exp(1j * np.deg2rad(setting['fv_prm']))
        return pack['gain'] * (signal * turn + transient)
