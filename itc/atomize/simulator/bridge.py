#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simulated Micran X-band MW bridge.

Answers the byte commands of the bridge. Frequency and rotary vane stay in
bridge.param, as on the spectrometer; attenuators, phases and the cut-off are
kept in simulator.json of the user config folder, shared by all windows.
"""
import json
import os

import atomize.control_center.bridge_param as bridge_param
import atomize.main.local_config as lconf

# set command, get command, name, value of one step, initial value
_REGISTERS = (
    (0x15, 0x1f, 'att1_prd', 0.5, 16.0),
    (0x16, 0x20, 'att2_prd', 0.5, 16.0),
    (0x17, 0x21, 'fv_ctrl', 5.625, 0.0),
    (0x19, 0x23, 'fv_prm', 5.625, 0.0),
    (0x1c, 0x26, 'att1_prm', 2.0, 0.0),
    (0x1a, 0x24, 'att2_prm', 0.5, 0.0),
    (0x1b, 0x25, 'cut_off', 1.0, 2.0),
)
_SET = {r[0]: r for r in _REGISTERS}
_GET = {r[1]: r for r in _REGISTERS}


def _path():
    return os.path.join(lconf.get_user_config_dir(lconf.APP_NAME), 'simulator.json')


def read():
    """Attenuators in dB, phases in degrees, frequency in MHz and vane in dB."""
    state = {r[2]: r[4] for r in _REGISTERS}
    try:
        with open(_path(), encoding='utf-8') as stream:
            state.update(json.load(stream))
    except (OSError, ValueError):
        pass
    state['frequency'] = float(bridge_param.current_frequency(9700))
    state['vane'] = bridge_param.current_vane_db()
    return state


def _write(name, value):
    state = {r[2]: read()[r[2]] for r in _REGISTERS}
    state[name] = value
    temporary = f'{_path()}.{os.getpid()}'
    os.makedirs(os.path.dirname(temporary), exist_ok=True)
    with open(temporary, 'w', encoding='utf-8') as stream:
        json.dump(state, stream)
    os.replace(temporary, _path())


def respond(message):
    """Reply of the bridge to one command."""
    code = message[0]
    if code in _SET:
        _, _, name, step, _ = _SET[code]
        _write(name, message[2] * step)
    elif code in _GET:
        _, _, name, step, _ = _GET[code]
        return bytes((code, 1, int(round(read()[name] / step))))
    elif code == 0x04:
        data = bridge_param.read()
        data['Frequency'] = str(int(message[5:].decode()))
        bridge_param.write(data)
    elif code == 0x1e:
        return bytes((code, 8, 0, 0)) + b'1' + f'{int(read()["frequency"]):05d}'.encode()
    elif code == 0x0d:
        return bytes((code, 8, 0, 0, 2, 0, 0, 0, 28, 0))
    return bytes(message)


class BridgeSocket:
    """Stand-in for the UDP socket of the bridge window."""

    def __init__(self):
        self.reply = b''

    def settimeout(self, value):
        pass

    def sendto(self, message, address):
        self.reply = respond(message)

    def recvfrom(self, size):
        return self.reply[:size], None

    def close(self):
        pass
