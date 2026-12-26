#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Offline simulator of the ITC spectrometer for teaching.

The control windows and the Insys_FPGA module run unchanged; only the devices
behind them are replaced. The mode is chosen by the environment variable
ATOMIZE_SIMULATOR, which holds the sample name and is set by the Simulator panel
of the main window. station.py calls install() in every process.
"""
import importlib.util
import os
import sys

VARIABLE = 'ATOMIZE_SIMULATOR'
RESONATOR_VARIABLE = 'ATOMIZE_SIMULATOR_RESONATOR'
_DEVICES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'device_modules')


def sample_name():
    """Sample of the simulated spectrometer; empty string on the real one."""
    return os.environ.get(VARIABLE, '')


def allowed():
    """The simulator never runs on a computer that holds the FPGA card."""
    from atomize.general_modules import insys_status
    return sys.platform != 'linux' or not insys_status.card_present()


def install():
    """Let the simulated device modules be found before the real ones."""
    import atomize.device_modules as devices
    if _DEVICES not in devices.__path__:
        devices.__path__.insert(0, _DEVICES)


def hardware_module(name):
    """Load the real device module that a simulated one is built on."""
    import atomize.device_modules as devices
    for folder in devices.__path__:
        path = os.path.join(folder, name + '.py')
        if folder != _DEVICES and os.path.isfile(path):
            spec = importlib.util.spec_from_file_location(f'atomize.device_modules._real_{name}', path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            return module
    raise ImportError(f'No device module {name}')
