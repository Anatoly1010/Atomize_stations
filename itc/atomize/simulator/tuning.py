#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comparison of the tuning of a finished experiment with the best one.

The simulated Insys_FPGA starts this file as a separate process and sends the
packs of the first points through the standard input. The echo of the same pulse
sequence is calculated again without noise. The best source frequency and field
give the largest echo; the best amplitudes turn the spins by exactly 90 or 180
degrees, whichever of the two gives the echo of this sequence. Every setting is
rated by the signal that is left when only this one is not the best. Pulse
lengths and distances are not changed. For DEER the signal is the echo multiplied
by the share of spins that the pump pulse flips.
"""
import itertools
import pickle
import subprocess
import sys

import numpy as np

SIGNS = {'+x': 1, '+': 1, '-x': -1, '-': -1, '+y': 1j, '+i': 1j, '-y': -1j, '-i': -1j}
MAX_RATE = 10e3              # Hz
RINGING_LIMIT = 100.0        # mV


def start(data):
    """Compare in a separate process, so that saving the data does not wait."""
    process = subprocess.Popen([sys.executable, '-m', 'atomize.simulator.tuning'], stdin=subprocess.PIPE,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    with process.stdin as pipe:
        pickle.dump(data, pipe)


def _peak(x, y):
    """Position of the maximum, refined by a parabola."""
    k = int(np.argmax(y))
    if 0 < k < len(x) - 1:
        a, b, c = y[k - 1:k + 2]
        if a + c - 2 * b < 0:
            return x[k] + 0.5 * (x[k + 1] - x[k]) * (a - c) / (a + c - 2 * b)
    return x[k]


class Tuning:

    def __init__(self, data):
        from atomize.simulator import card, spins
        self.card, self.spins = card, spins
        self.device = card.Card(data['sample'])
        self.device.channels = data['channels']
        self.sample = spins.Sample(data['sample'])
        self.sample.pair = False
        self.gyromagnetic = spins.BOHR * np.mean(self.sample.g)
        self.signs = [SIGNS[s] for s in data['signs']]
        packs, count = data['packs'], len(self.signs)
        self.packs = [packs[n] for n in range(count)]
        following = packs.get(count, self.packs[0])
        self.parts = [self.device._parts(p) for p in self.packs]
        self.window = data['window']
        first = self.packs[0]
        self.vane = first['bridge']['vane']
        self.frequency, self.field = first['bridge']['frequency'], first['field']
        self.field_swept = abs(following['field'] - first['field']) > 1e-3
        self.period = first['ticks'].sum() * card.TICK
        self.points = first['window'] * 8
        gates = self.device._gates(first, 'DETECTION')
        self.start = gates[0, 0] * card.TICK - card.RECEIVER_DELAY
        self.times = card.spins.ADC_STEP * np.arange(self.points)
        closed = self.device._gates(first, 'LNA_PROTECT') * card.TICK - self.start
        closed = closed[closed[:, 0] < self.times[-1]]
        self.opening = max(0.0, closed[-1, 1]) if len(closed) else 0.0

        self.names = [p[2] for p in self.parts[0]]
        shape = [(p[1].size, abs(p[1]).max()) for p in self.parts[0]]
        after = [(p[1].size, abs(p[1]).max()) for p in self.device._parts(following)]
        self.swept = [len(shape) != len(after) or a[0] != b[0] or abs(a[1] - b[1]) > 0.02 * a[1]
                      for a, b in zip(shape, after)]
        self.b1 = np.array([s[1] for s in shape]) / card.B1_FULL
        turn = [np.angle(np.sum(p[1][1:] * np.conj(p[1][:-1]))) / (2e-3 * np.pi * spins.DAC_STEP)
                for p in self.parts[0]]
        self.detected = turn[-1]
        self.turn = turn
        self.pump = [abs(f - self.detected) > 10 and data['sample'].endswith('(DEER)') for f in turn]

    def trace(self, frequency, field, b1, period=None):
        """Demodulated echo without noise, in mV."""
        self.sample.polarization = None
        period = period or 10 * self.sample.t1
        total = 0
        for sign, parts in zip(self.signs, self.parts):
            waves = [(p[0], p[1] * (new / old)) for p, new, old, swept in zip(parts, b1, self.b1, self.swept)
                     if not swept]
            pulses = [(t, self.spins.fill_resonator(w, frequency)) for t, w in self.device._merge(waves)]
            total = total + sign * self.sample.response(pulses, self.start, self.points, period, 5, field, frequency)
        return total / len(self.signs) * self.sample.par['signal'] \
            * np.exp(-2j * np.pi * 1e-3 * self.detected * self.times)

    def quality(self, *settings, **options):
        """Signal to noise of the echo with a matched filter; the receiver has to be open for 40 ns."""
        trace = self.trace(*settings, **options)[self.times > self.opening + 40]
        result = np.sqrt(np.sum(abs(trace) ** 2))
        for k, pump in enumerate(self.pump):
            if pump:
                frequency, field, b1 = settings[:3]
                wave = self.spins.fill_resonator(self.parts[0][k][1] * (b1[k] / self.b1[k]), frequency)
                active, weight, _ = self.sample.line(field, frequency)
                flip = abs(self.sample.rotation(wave)[1][:, active]) ** 2
                result *= float(np.sum(self.spins.B1_WEIGHT[:, None] * flip * weight))
        return result

    def amplitudes(self, frequency, angles):
        """Amplitudes that turn the spins at the frequency of each pulse by these angles in degrees."""
        result = []
        for (_, wave, _), old, turn, angle in zip(self.parts[0], self.b1, self.turn, angles):
            wave = self.spins.fill_resonator(wave / old, frequency)
            time = self.spins.DAC_STEP * np.arange(wave.size)
            full = 0.36 * self.spins.DAC_STEP * abs(np.sum(wave * np.exp(-2j * np.pi * 1e-3 * turn * time)))
            result.append(min(1.0, angle / full))
        return np.array(result)

    def best_field(self, frequency, b1, center=None):
        step, count = (1.5, 4) if center else (3.0, 15)
        center = center or (frequency + self.detected) / self.gyromagnetic
        fields = center + step * np.arange(-count, count + 1)
        return _peak(fields, [self.quality(frequency, x, b1) for x in fields])

    def optimise(self):
        frequency = self.spins.RESONATOR - self.detected
        middle = [180 if pump else 90 for pump in self.pump]
        field = self.best_field(frequency, self.amplitudes(frequency, middle))
        free = [k for k, pump in enumerate(self.pump) if not pump and not self.swept[k]]
        choices = []
        for chosen in itertools.product((90, 180), repeat=len(free)):
            angles = list(middle)
            for k, angle in zip(free, chosen):
                angles[k] = angle
            choices.append((self.quality(frequency, field, self.amplitudes(frequency, angles)), angles))
        self.angles = max(choices)[1]
        tried = frequency + np.arange(-40, 41, 10.0)
        if any(self.pump):
            tried = tried + (self.detected - self.turn[self.pump.index(True)]) / 2
        fields = field + (tried - frequency) / self.gyromagnetic
        new = _peak(tried, [self.quality(f, x, self.amplitudes(f, self.angles)) for f, x in zip(tried, fields)])
        b1 = self.amplitudes(new, self.angles)
        return new, self.best_field(new, b1, field + (new - frequency) / self.gyromagnetic), b1

    def best_window(self, trace):
        """Integration window with the best signal to noise."""
        step = 10
        edges = np.arange(np.searchsorted(self.times, self.opening + 40), trace.size + 1, step)
        total = np.append(0, np.cumsum(trace))[edges]
        length = np.maximum(edges[None, :] - edges[:, None], 1)
        score = np.where(edges[None, :] > edges[:, None], abs(total[None, :] - total[:, None]) / np.sqrt(length), 0)
        left, right = np.unravel_index(score.argmax(), score.shape)
        own = slice(*np.searchsorted(self.times, self.window))
        rate = abs(trace[own].sum()) / np.sqrt(max(1, trace[own].size)) / max(score.max(), 1e-12)
        return edges[left] * 0.4, edges[right] * 0.4, min(1.0, rate)

    def report(self):
        """Lines of the report and the two echoes."""
        offset = self.card.FIELD_OFFSET
        frequency, field, b1 = self.optimise()
        best = self.quality(frequency, field, b1)
        own_b1 = self.amplitudes(self.frequency, self.angles)
        own_field = self.best_field(self.frequency, own_b1, field + (self.frequency - frequency) / self.gyromagnetic)
        used_field = own_field if self.field_swept else self.field
        lines = ['Your tuning and the best one for these pulses. The percentage is the',
                 'signal that is left if only this setting is not the best:']

        def line(name, own, ideal, unit, share):
            lines.append(f'{name}: {own} {unit.split(" ")[0]}, best {ideal} {unit}: {100 * min(1, share):.0f} %')

        line('Source frequency', f'{self.frequency:.0f}', f'{frequency:.0f}', f'MHz (field {field - offset:.1f} G)',
             self.quality(self.frequency, own_field, own_b1) / best)
        if self.field_swept:
            lines.append('Field: swept')
        else:
            line('Field at your frequency', f'{self.field - offset:.1f}', f'{own_field - offset:.1f}', 'G',
                 self.quality(self.frequency, self.field, own_b1) / self.quality(self.frequency, own_field, own_b1))

        level = 10 ** (-self.vane / 20)
        needed = max(b for b, swept in zip(b1, self.swept) if not swept)
        vane = self.vane
        if needed > level or level > 10 * needed:
            vane = max(0.0, np.floor(-20 * np.log10(needed)))
            lines.append(f'Rotary vane: {self.vane:.1f} dB, best {vane:.1f} dB with the amplitudes below')
        for k, name in enumerate(self.names):
            if self.swept[k]:
                lines.append(f'{name}: swept')
                continue
            share = self.quality(frequency, field, np.where(np.arange(len(b1)) == k, self.b1, b1)) / best
            line(f'{name}, {self.angles[k]}°' + (' pump' if self.pump[k] else ''), f'{100 * self.b1[k] / level:.0f}',
                 f'{100 * b1[k] * 10 ** (vane / 20):.0f}', '%', share)

        rate = 1e9 / self.period
        slow, fast = (min(MAX_RATE, 1e9 / (n * self.sample.t1)) for n in (5, 3))
        if rate > fast:
            share = self.quality(frequency, field, b1, period=self.period) / best
        else:
            share = np.sqrt(rate / slow)
        line('Repetition rate, for the same time', f'{rate:.0f}', f'{slow:.0f}-{fast:.0f}', 'Hz', share)

        own = self.trace(self.frequency, used_field, self.b1, period=self.period)
        ideal_echo = self.trace(frequency, field, b1)
        left, right, share = self.best_window(ideal_echo)
        line('Integration window', '{:.0f}-{:.0f}'.format(*self.window), f'{left:.0f}-{right:.0f}', 'ns', share)
        echo = self.quality(self.frequency, used_field, self.b1, period=self.period) / best
        lines.append(f'All together: {100 * min(1, echo):.0f} % of the best signal')

        shot = max((abs(p['signal']) for p in self.packs if 'signal' in p), key=np.max, default=np.zeros(self.points))
        ringing = max(p.get('ringing', 0) for p in self.packs)
        if ringing > RINGING_LIMIT:
            lines.append(f'Ringing of {ringing:.0f} mV when the receiver opens: too much power for this resonator')
        if shot.max() > 0.95 * self.card.ADC_LIMIT * self.card.ADC_UNIT:
            lines.append('The digitizer is overloaded: add video attenuation')
        return lines, own, ideal_echo


def main():
    tuning = Tuning(pickle.load(sys.stdin.buffer))
    lines, own, best = tuning.report()
    print('\n'.join(lines), flush=True)
    import atomize.general_modules.general_functions as general
    for label, trace in (('yours', own), ('best', best)):
        general.plot_1d('Tuning', tuning.times * 1e-9, abs(trace), label=label, xname='Time', xscale='s',
                        yname='Echo', yscale='mV')


if __name__ == '__main__':
    main()
