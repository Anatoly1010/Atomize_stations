#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Temporary: the DETECTION intermediate frequency (MHz) of the AWG window, shown by the bridge window.

A file of its own, not bridge.param, so it never races with the bridge lock.
"""

import os


def path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'detection_if.param')


def write(mhz):
    temp_path = path() + '.tmp'
    with open(temp_path, 'w', encoding='utf-8') as param_file:
        param_file.write(f'Detection IF:  {int(mhz)}\n')
    os.replace(temp_path, path())


def read():
    """The last DETECTION IF (MHz), or None if the AWG window has never written it."""
    try:
        with open(path(), encoding='utf-8') as param_file:
            return int(param_file.read().split(':', 1)[1])
    except (OSError, ValueError, IndexError):
        return None
