"""Insys FPGA sandbox: live ADC trace with adjustable DAC pulses, TTL pulses, ADC window and repetition rate.

Edit the settings below, then Start in Atomize. Stop releases the card; edit and Start again.
Repetition rate, decimation and the ADC window are fixed when the card opens, so each change needs a restart.
"""
import signal
import numpy as np
import atomize.general_modules.general_functions as general
import atomize.device_modules.Insys_FPGA as insys

# ------------------------------- settings -------------------------------
REP_RATE = '1000 Hz'
AVERAGES = 10                 # on-board averages per displayed trace
DECIMATION = 1                # 1, 2 or 4; ADC sample step = 0.4 ns * DECIMATION

# ADC window = the DETECTION pulse (3.2 ns grid)
DETECTION_START = '480 ns'
ADC_WINDOW = '832 ns'

# DAC (AWG) pulses on CH0; each one gets its TRIGGER_AWG pulse automatically.
# func: SINE, GAUSS, SINC, WURST, SECH/TANH; frequency -625 to 625 MHz; amplitude in %.
DAC_PULSES = [
    dict(func='SINE', frequency='50 MHz', length='960 ns', sigma='96 ns', start='160 ns', amplitude=50),
    
]
#dict(func='GAUSS', frequency='100 MHz', length='160 ns', sigma='40 ns', start='640 ns', amplitude=80),


# TTL pulses; channels from PB_Insys_pulser_config.ini:
# MW, AMP_ON, LNA_PROTECT, -X, +Y, AWG, LASER_1, SYNT2, LASER_2
TTL_PULSES = [
    dict(channel='MW', start='1120 ns', length='32 ns'),
]

# AWG frequency brought to 0 Hz by digitizer_demodulate before plotting
DEMOD_FREQ = '-50 MHz'
# the ADC sees DEMOD_FREQ at DEMOD_OFFSET + DEMOD_FREQ (MHz); 0 = demodulate at DEMOD_FREQ itself
DEMOD_OFFSET = 625
# ------------------------------------------------------------------------

pb = insys.Insys_FPGA()
pb.demod_offset_adc = DEMOD_OFFSET


def stop(*args):
    raise SystemExit(0)


signal.signal(signal.SIGTERM, stop)

pb.digitizer_decimation(DECIMATION)
pb.pulser_pulse(name='P0', channel='DETECTION', start=DETECTION_START, length=ADC_WINDOW, phase_list=['+x'])
for k, p in enumerate(DAC_PULSES):
    pb.awg_pulse(name=f'P{2 * k + 2}', channel='CH0', phase_list=['+x'], **p)
    pb.pulser_pulse(name=f'P{2 * k + 3}', channel='TRIGGER_AWG', start=p['start'], length=p['length'])
for k, p in enumerate(TTL_PULSES):
    pb.pulser_pulse(name=f'P{2 * len(DAC_PULSES) + 2 + k}', **p)
pb.pulser_repetition_rate(REP_RATE)
pb.digitizer_processing_thread(0)

pb.pulser_open()
try:
    pb.digitizer_number_of_averages(AVERAGES)
    general.message(pb.pulser_pulse_list())
    general.message(pb.awg_pulse_list())
    time_axis = np.arange(pb.digitizer_window_points()) * 0.4e-9 * DECIMATION
    text = f'{REP_RATE}, {AVERAGES} averages, window {ADC_WINDOW}'
    for j in general.to_infinity():
        pb.awg_next_phase()
        pb.pulser_update()
        data_i, data_q = pb.digitizer_get_curve(1, 1, live_mode=1)
        if data_i is not None:
            data_i, data_q = pb.digitizer_demodulate(data_i, data_q, -float(DEMOD_FREQ.split()[0]))
            general.plot_1d('Insys sandbox', time_axis, (np.ravel(data_i), np.ravel(data_q)), xname='Time',
                            xscale='s', yname='ADC', yscale='mV', label='I / Q', text=text)
finally:
    pb.pulser_close()
