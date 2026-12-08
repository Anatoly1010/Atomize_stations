"""Insys FPGA sandbox: live ADC trace with adjustable DAC pulses, TTL pulses, ADC window and repetition rate.

Edit the settings below, then Start in Atomize. Stop releases the card; edit and Start again.
Repetition rate, decimation and the ADC window are fixed when the card opens, so each change needs a restart.
"""
import signal
import time
import numpy as np
import atomize.general_modules.general_functions as general
import atomize.device_modules.Insys_FPGA_if as insys

# ------------------------------- settings -------------------------------
REP_RATE = '1000 Hz'
AVERAGES = 10                 # on-board averages per displayed trace
DECIMATION = 1                # 1, 2 or 4; ADC sample step = 0.4 ns * DECIMATION

# ADC window = the DETECTION pulse (3.2 ns grid)
DETECTION_START = '480 ns'
ADC_WINDOW = '832 ns'

# DAC (AWG) pulses on CH0; TRIGGER_AWG, AMP_ON and LNA_PROTECT follow them automatically (Insys_FPGA_if_config.ini).
# func: SINE, GAUSS, SINC, WURST, SECH/TANH; frequency -625 to 625 MHz; amplitude in %.
DAC_PULSES = [
    dict(func='SINE', frequency='50 MHz', length='960 ns', sigma='96 ns', start='160 ns', amplitude=50),
    
]
#dict(func='GAUSS', frequency='100 MHz', length='160 ns', sigma='40 ns', start='640 ns', amplitude=80),


# free TTL pulses: LASER_1 and LASER_2 only
TTL_PULSES = [
    #dict(channel='LASER_1', start='0 ns', length='1000 ns'),
]

# AWG frequency brought to 0 Hz by digitizer_demodulate before plotting
DEMOD_FREQ = '50 MHz'
# demodulated at -(625 + DEMOD_FREQ) for -625, at 625 + DEMOD_FREQ for 625; 0 = at DEMOD_FREQ itself
DEMOD_OFFSET = -625
# ------------------------------------------------------------------------

pb = insys.Insys_FPGA_if()
pb.demod_offset_adc = DEMOD_OFFSET


stop_requested = False


def stop(*args):
    # only a flag: an exception could cut pulser_open() / pulser_close() short and lock the card
    global stop_requested
    stop_requested = True


signal.signal(signal.SIGTERM, stop)

pb.digitizer_decimation(DECIMATION)
pb.pulser_pulse(name='P0', channel='DETECTION', start=DETECTION_START, length=ADC_WINDOW, phase_list=['+x'])
for k, p in enumerate(DAC_PULSES):
    pb.awg_pulse(name=f'P{k + 1}', channel='CH0', phase_list=['+x'], **p)
for k, p in enumerate(TTL_PULSES):
    pb.pulser_pulse(name=f'L{k + 1}', **p)
pb.pulser_repetition_rate(REP_RATE)
pb.digitizer_processing_thread(0)

try:
    pb.pulser_open()
    pb.digitizer_number_of_averages(AVERAGES)
    general.message(pb.pulser_pulse_list())
    general.message(pb.awg_pulse_list())
    time_axis = np.arange(pb.digitizer_window_points()) * 0.4e-9 * DECIMATION
    text = f'{REP_RATE}, {AVERAGES} averages, window {ADC_WINDOW}'
    for j in general.to_infinity():
        if stop_requested:
            break
        pb.awg_next_phase()
        pb.pulser_update()
        data_i, data_q = pb.digitizer_get_curve(1, 1, live_mode=1)
        if data_i is None:
            time.sleep(0.01)
            continue
        data_i, data_q = pb.digitizer_demodulate(data_i, data_q, -float(DEMOD_FREQ.split()[0]))
        general.plot_1d('Insys sandbox', time_axis, (np.ravel(data_i), np.ravel(data_q)), xname='Time',
                        xscale='s', yname='ADC', yscale='mV', label='I / Q', text=text)
finally:
    pb.pulser_close()
