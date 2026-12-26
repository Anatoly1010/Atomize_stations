#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Spin response of the simulated samples.

The line is a set of S = 1/2 packets on a regular grid of offsets from the
synthesizer frequency, each with several B1 values. Pulses are rotations by the
actual waveform after the resonator; between them the packets precess and relax
with T1 and Tm. In a pair sample every packet carries a randomly chosen partner:
its two states shift the packet by +-d/2 and are exchanged by a pulse with the
flip probability of the partner. Frequencies are in MHz, times in ns.

The grid step makes the packets rephase artificially after 13 us, so Tm has to
stay below about 2.5 us.
"""
import os
from collections import OrderedDict

import numpy as np

from atomize.simulator import RESONATOR_VARIABLE

BOHR = 1.39962449            # MHz / G
FFT_POINTS = 32768
ADC_STEP = 0.4               # ns
DAC_STEP = 0.8               # ns
GRID = 1e3 / ADC_STEP / FFT_POINTS
HALF = int(400 / GRID)
INDEX = np.arange(-HALF, HALF + 1)
OFFSETS = INDEX * GRID
B1_SCALE = np.array([0.88, 0.95, 1.0, 1.05, 1.10])
B1_WEIGHT = np.array([0.1, 0.2, 0.4, 0.2, 0.1])

RESONATOR = 9692.0           # MHz
RESONATORS = {'Overcoupled, Q 88': 88.0, 'Less overcoupled, Q 300': 300.0}
QUALITY = RESONATORS.get(os.environ.get(RESONATOR_VARIABLE), 88.0)
RING_TIME = 1e3 * QUALITY / (np.pi * RESONATOR)  # ns, decay of the field
RING_SAMPLES = int(12 * RING_TIME / DAC_STEP)

# signal: mV of the whole line fully turned to the transverse plane; T1, Tm in ns
SAMPLES = {
    'Coal': {
        'g': (2.0028, 2.0028, 2.0028), 'a': (0.0, 0.0, 0.0), 'width': 39.0,
        't1': 40e3, 'tm': 208.0, 'signal': 1500.0},
    'Nitroxide': {
        'g': (2.0088, 2.0061, 2.0024), 'a': (15.0, 15.0, 95.0), 'width': 8.0,
        't1': 300e3, 'tm': 2500.0, 'signal': 500.0},
    'Nitroxide pair (DEER)': {
        'g': (2.0088, 2.0061, 2.0024), 'a': (15.0, 15.0, 95.0), 'width': 8.0,
        't1': 300e3, 'tm': 2500.0, 'signal': 500.0,
        'distance': 3.5, 'spread': 0.15},
    'Coal with 13C (ESEEM)': {
        'g': (2.0028, 2.0028, 2.0028), 'a': (0.0, 0.0, 0.0), 'width': 39.0,
        't1': 40e3, 'tm': 208.0, 'signal': 1500.0,
        'gyromagnetic': 1.0708e-3, 'isotropic': 0.3, 'isotropic_spread': 0.2, 'dipolar': 0.8},
}


def make_sample(name):
    """Sample with the spin system it needs."""
    return (NuclearSample if 'gyromagnetic' in SAMPLES[name] else Sample)(name)


def resonator(offsets, synthesizer):
    """Transfer of the resonator at offsets from the synthesizer frequency."""
    return 1 / (1 + 2j * QUALITY * (offsets + synthesizer - RESONATOR) / RESONATOR)


def fill_resonator(waveform, synthesizer):
    """Field in the resonator for a drive sampled at DAC_STEP, with the ringing tail."""
    rate = np.pi * RESONATOR / QUALITY - 2j * np.pi * (RESONATOR - synthesizer)
    pole = np.exp(-rate * DAC_STEP * 1e-3)
    kernel = (1 - abs(pole)) * pole ** np.arange(RING_SAMPLES + 1)
    return np.convolve(waveform, kernel)


def _rotation(waveform, offsets):
    """Rotation (a, b) by a waveform in MHz, U = [[a, b], [-b*, a*]]."""
    a = np.ones(np.shape(offsets), complex)
    b = np.zeros_like(a)
    step = np.pi * DAC_STEP * 1e-3
    for w in waveform:
        size = np.sqrt(offsets ** 2 + abs(w) ** 2) + 1e-12
        s = -1j * np.sin(size * step) / size
        p, q = np.cos(size * step) + s * offsets, s * np.conj(w)
        a, b = p * a - q * np.conj(b), p * b + q * np.conj(a)
    return a, b


class Sample:

    def __init__(self, name):
        self.name = name
        self.par = SAMPLES[name]
        self.t1, self.tm = self.par['t1'], self.par['tm']
        cos = (np.arange(400) + 0.5) / 400
        phi = (np.arange(30) + 0.5) / 30 * np.pi / 2
        cos, phi = (x.ravel() for x in np.meshgrid(cos, phi))
        axes = np.array([(1 - cos ** 2) * np.cos(phi) ** 2, (1 - cos ** 2) * np.sin(phi) ** 2, cos ** 2])
        self.g = np.sqrt(np.square(self.par['g']) @ axes)
        self.a = np.sqrt(np.square(self.par['a']) @ axes)
        self.nuclear = (-1, 0, 1) if any(self.par['a']) else (0,)
        self.pair = 'distance' in self.par
        if self.pair:
            rng = np.random.default_rng(1)
            shape = (B1_SCALE.size, OFFSETS.size)
            distance = rng.normal(self.par['distance'], self.par['spread'], shape)
            self.dipolar = 52.04 / distance ** 3 * (1 - 3 * rng.random(shape) ** 2)
            self.partner_random = rng.random(shape)
            self.dipolar_index = np.round(self.dipolar / 2 / GRID).astype(int)
        self.polarization = None
        self._line = (None,)
        self._rotations = []
        self._responses = OrderedDict()

    def line(self, field, synthesizer):
        """Packets that carry the line, their share of it and their partners."""
        if self._line[0] != (field, synthesizer):
            center = BOHR * self.g * field - synthesizer
            edges = np.append(OFFSETS, OFFSETS[-1] + GRID) - GRID / 2
            weight = sum(np.histogram(center + m * self.a, edges)[0] for m in self.nuclear)
            weight = weight / (len(self.nuclear) * self.g.size)
            sigma = self.par['width'] / 2.3548
            x = np.fft.rfftfreq(4 * HALF, GRID)
            smooth = np.exp(-2 * (np.pi * sigma * x) ** 2)
            weight = np.fft.irfft(np.fft.rfft(weight, 4 * HALF) * smooth, 4 * HALF)[:OFFSETS.size]
            inside = np.flatnonzero(weight > 1e-4 * weight.max())
            active = slice(inside[0], inside[-1] + 1) if inside.size else slice(HALF, HALF + 1)
            partner = None
            if self.pair:
                total = np.cumsum(weight[active])
                partner = np.searchsorted(total, self.partner_random[:, active]).clip(0, total.size - 1)
            self._line = ((field, synthesizer), active, weight[active], partner)
        return self._line[1:]

    def rotation(self, waveform):
        """Rotation of all packets; a pulse phase only turns b, so phase steps share one entry."""
        phase = np.exp(1j * np.angle(waveform[np.argmax(abs(waveform))]))
        waveform = waveform / phase
        for entry in self._rotations:
            if entry[0].size == waveform.size and abs(entry[0] - waveform).max() < 5e-3:
                return entry[1], entry[2] * np.complex64(np.conj(phase))
        a, b = self._interpolated(waveform)
        self._rotations.append((waveform, a.astype(np.complex64), b.astype(np.complex64)))
        del self._rotations[:-48]
        return self._rotations[-1][1], self._rotations[-1][2] * np.complex64(np.conj(phase))

    @staticmethod
    def _interpolated(waveform):
        """Rotation calculated on a coarse grid of offsets and interpolated."""
        stride = max(1, int(1e3 / (waveform.size * DAC_STEP) / 12 / GRID))
        nodes = OFFSETS[0] + GRID * stride * np.arange(-1, OFFSETS.size // stride + 3)
        a, b = zip(*(_rotation(waveform * s, nodes) for s in B1_SCALE))
        a, b = np.array(a), np.array(b)
        if stride > 1:
            k, x = np.divmod(np.arange(OFFSETS.size), stride)
            x = x / stride
            c = (-x * (x - 1) * (x - 2) / 6, (x + 1) * (x - 1) * (x - 2) / 2,
                 -(x + 1) * x * (x - 2) / 2, (x + 1) * x * (x - 1) / 6)
            a, b = (sum(c[j] * v[:, k + j] for j in range(4)) for v in (a, b))
        else:
            a, b = a[:, 1:OFFSETS.size + 1], b[:, 1:OFFSETS.size + 1]
        size = np.sqrt(abs(a) ** 2 + abs(b) ** 2)
        return a / size, b / size

    def response(self, pulses, start, points, period, shots, field, synthesizer):
        """
        Transverse magnetization of the line on the ADC grid.

        pulses: list of (start, waveform after the resonator); start, points:
        first ADC sample and number of samples; period: repetition time.
        """
        recovery = np.exp(-period / self.t1)
        key = None
        if recovery < 1e-3:
            key = (field, synthesizer, start, points,
                   tuple((t, np.round(w, 4).tobytes()) for t, w in pulses))
            if key in self._responses:
                self._responses.move_to_end(key)
                return self._responses[key]
        repeats = 1 if recovery < 1e-3 else min(shots, 5, 1 + int(np.log(0.01) / np.log(recovery)))
        for _ in range(repeats):
            signal = self._shot(pulses, start, points, period, field, synthesizer)
        if key is not None:
            self._responses[key] = signal
            if len(self._responses) > 256:
                self._responses.popitem(last=False)
        return signal

    def _shot(self, pulses, start, points, period, field, synthesizer):
        active, weight, partner = self.line(field, synthesizer)
        offsets, index = OFFSETS[active], INDEX[active]
        states = 2 if self.pair else 1
        if self.polarization is None:
            self.polarization = np.ones((states, B1_SCALE.size, OFFSETS.size), np.float32)
        z = self.polarization[:, :, active]
        m = np.zeros(z.shape, np.complex64)
        share = weight * resonator(offsets, synthesizer) * B1_WEIGHT[:, None] / states
        signal = np.zeros(points, complex)
        times = start + ADC_STEP * np.arange(points)
        now = pulses[0][0] if pulses else start
        if self.pair:
            dipolar = self.dipolar[:, active]
            shifted = index + self.dipolar_index[:, active]
            position = (np.stack((shifted, 2 * index - shifted)) % FFT_POINTS).ravel()

        def free(m, duration):
            m = m * (np.exp((2j * np.pi * 1e-3 * duration) * offsets - duration / self.tm)).astype(np.complex64)
            if self.pair:
                shift = np.exp((1j * np.pi * 1e-3 * duration) * dipolar).astype(np.complex64)
                m[0] *= shift
                m[1] *= shift.conj()
            return m

        def detect(begin, end):
            inside = np.flatnonzero((times >= begin) & (times < end))
            if inside.size == 0:
                return
            first = times[inside[0]]
            packets = free(m, first - begin) * share
            if self.pair:
                packets = packets.ravel()
                full = np.bincount(position, packets.real, FFT_POINTS) \
                    + 1j * np.bincount(position, packets.imag, FFT_POINTS)
            else:
                full = np.zeros(FFT_POINTS, complex)
                full[index] = packets.sum(axis=(0, 1))
            signal[inside] = np.fft.ifft(full)[:inside.size] * FFT_POINTS \
                * np.exp(-(times[inside] - first) / self.tm)

        for t, waveform in pulses:
            detect(now, t)
            m, z = free(m, t - now), 1 - (1 - z) * np.float32(np.exp(-(t - now) / self.t1))
            a, b = (np.conj(x[:, active]) for x in self.rotation(waveform))
            product = a * b
            m, z = (a * a * m - b * b * np.conj(m) - 2 * product * z,
                    (abs(a) ** 2 - abs(b) ** 2) * z + 2 * np.real(a * np.conj(b) * m))
            if self.pair:
                flip = np.take_along_axis(abs(b) ** 2, partner, axis=1)
                m, z = m + flip * (m[::-1] - m), z + flip * (z[::-1] - z)
            now = t + waveform.size * DAC_STEP
        detect(now, np.inf)
        rest = max(0.0, period - (now - (pulses[0][0] if pulses else now)))
        self.polarization[:, :, active] = 1 - (1 - z) * np.float32(np.exp(-rest / self.t1))
        return signal


class NuclearSample(Sample):
    """
    Electron with one nucleus I = 1/2, for ESEEM and HYSCORE.

    Every packet has a random orientation of the hyperfine tensor and a 4 x 4
    density matrix in the nuclear eigenstates of the two electron states. The
    nucleus evolves during the pulses too, so soft pulses give less modulation.
    Tm has to stay below about 0.5 us, as the grid is 4 times coarser.
    """
    STRIDE = 4

    def __init__(self, name):
        super().__init__(name)
        half = int(200 / GRID / self.STRIDE)
        self.grid = self.STRIDE * np.arange(-half, half + 1)
        rng = np.random.default_rng(1)
        shape = (B1_SCALE.size, self.grid.size)
        cos = rng.random(shape)
        isotropic = rng.normal(self.par['isotropic'], self.par['isotropic_spread'], shape)
        self.secular = isotropic + self.par['dipolar'] * (3 * cos ** 2 - 1)
        self.pseudosecular = 3 * self.par['dipolar'] * cos * np.sqrt(1 - cos ** 2)
        self.nuclear_field = None

    def _set_field(self, field):
        """Nuclear levels of all packets; kept for field changes below 10 G."""
        field = round(field, -1)
        if field == self.nuclear_field:
            return
        self.nuclear_field = field
        self._rotations = []
        larmor = self.par['gyromagnetic'] * field
        up, down, side = larmor + self.secular / 2, larmor - self.secular / 2, self.pseudosecular / 2
        level = np.stack((np.hypot(up, side), -np.hypot(up, side),
                          np.hypot(down, side), -np.hypot(down, side)), -1) / 2
        level += OFFSETS[HALF + self.grid][:, None] * np.array([1, 1, -1, -1]) / 2
        self.level = level
        frequency = level[..., :2, None] - level[..., None, 2:]
        self.position = np.round(frequency / GRID).astype(int) % FFT_POINTS
        turn = (np.arctan2(-side, down) - np.arctan2(side, up)) / 2
        self.overlap = np.stack((np.cos(turn), -np.sin(turn), np.sin(turn), np.cos(turn)),
                                -1).reshape(*turn.shape, 2, 2).astype(np.float32)

    def propagator(self, waveform):
        """4 x 4 rotation of all packets; phase steps of a pulse share one entry."""
        phase = np.exp(1j * np.angle(waveform[np.argmax(abs(waveform))]))
        waveform = waveform / phase
        for entry in self._rotations:
            if entry[0].size == waveform.size and abs(entry[0] - waveform).max() < 5e-3:
                break
        else:
            entry = (waveform, self._propagate(waveform))
            self._rotations.append(entry)
            del self._rotations[:-16]
        turn = np.ones((4, 4), np.complex64)
        turn[:2, 2:], turn[2:, :2] = phase, np.conj(phase)
        return entry[1] * turn

    def _propagate(self, waveform):
        step = 1e-3 * DAC_STEP * np.pi
        half = np.exp(1j * step * self.level)[..., None].astype(np.complex64)
        total = np.zeros(self.level.shape + (4,), np.complex64)
        total[...] = np.eye(4)
        raised, lowered = np.zeros_like(total), np.zeros_like(total)
        raised[..., :2, 2:] = self.overlap
        lowered[..., 2:, :2] = np.swapaxes(self.overlap, -1, -2)
        for w in waveform:
            angle = (step * abs(w) * B1_SCALE)[:, None, None, None].astype(np.float32)
            unit = np.complex64(w / (abs(w) + 1e-12))
            total = half * total
            total = np.cos(angle) * total + 1j * np.sin(angle) * (
                (unit * raised + np.conj(unit) * lowered) @ total)
            total = half * total
        return total

    def _shot(self, pulses, start, points, period, field, synthesizer):
        self._set_field(field)
        active, line_weight, _ = self.line(field, synthesizer)
        weight = np.zeros(OFFSETS.size)
        weight[active] = line_weight
        weight = self.STRIDE * weight[HALF + self.grid]
        signal = np.zeros(points, complex)
        inside = np.flatnonzero(weight > 1e-3 * weight.max())
        if inside.size == 0:
            return signal
        used = slice(inside[0], inside[-1] + 1)
        offsets = OFFSETS[HALF + self.grid[used]]
        level = self.level[:, used]
        if self.polarization is None:
            self.polarization = np.ones((B1_SCALE.size, self.grid.size), np.float32)
        order = np.diag([0.25, 0.25, -0.25, -0.25]).astype(np.complex64)
        rho = self.polarization[:, used, None, None] * order
        share = (2 * weight[used] * resonator(offsets, synthesizer) * B1_WEIGHT[:, None])[..., None, None] \
            * self.overlap[:, used]
        position = self.position[:, used].ravel()
        times = start + ADC_STEP * np.arange(points)
        now = pulses[0][0] if pulses else start
        same = np.kron(np.eye(2), np.ones((2, 2)))

        def free(rho, duration):
            keep = same * np.exp(-duration / self.t1) + (1 - same) * np.exp(-duration / self.tm)
            turn = np.exp((2j * np.pi * 1e-3 * duration) * level).astype(np.complex64)
            return rho * (turn[..., :, None] * keep.astype(np.float32)) * np.conj(turn[..., None, :]) \
                + np.float32(1 - np.exp(-duration / self.t1)) * order

        def detect(begin, end):
            inside = np.flatnonzero((times >= begin) & (times < end))
            if inside.size == 0:
                return
            first = times[inside[0]]
            packets = (free(rho, first - begin)[..., :2, 2:] * share).ravel()
            full = np.bincount(position, packets.real, FFT_POINTS) \
                + 1j * np.bincount(position, packets.imag, FFT_POINTS)
            signal[inside] = np.fft.ifft(full)[:inside.size] * FFT_POINTS \
                * np.exp(-(times[inside] - first) / self.tm)

        for t, waveform in pulses:
            detect(now, t)
            turn = self.propagator(waveform)[:, used]
            rho = turn @ free(rho, t - now) @ np.conj(np.swapaxes(turn, -1, -2))
            now = t + waveform.size * DAC_STEP
        detect(now, np.inf)
        rest = max(0.0, period - (now - (pulses[0][0] if pulses else now)))
        z = np.real(rho[..., 0, 0] + rho[..., 1, 1] - rho[..., 2, 2] - rho[..., 3, 3])
        self.polarization[:, used] = 1 - (1 - z) * np.float32(np.exp(-rest / self.t1))
        return signal
