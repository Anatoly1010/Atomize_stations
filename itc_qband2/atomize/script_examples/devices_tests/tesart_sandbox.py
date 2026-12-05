"""Tesart Q-band MW bridge sandbox: read the bridge state and, optionally, change it.

Each setting below is applied only when it is not None; then the whole state is read back.
Network settings are only read here, since mw_bridge_network() changes the bridge's address.
"""
import atomize.general_modules.general_functions as general
import atomize.device_modules.Tesart_Q_band_MW_bridge as tesart

# ----------------------- settings (None = leave as is) -----------------------
RESET = False                 # *RST before the settings below
FREQUENCY = None              # synthesizer, MHz: 13500 - 15500, step 50
REFERENCE = None              # 'Internal', 'External', 'Auto'
ATTENUATION = None            # main attenuator, dB: 0 - 31.5, step 0.5
IF_ATTENUATION = {1: None, 2: None, 3: None, 4: None}   # IF paths, dB: 0 - 31.5
SWITCH = {1: None, 2: None}   # switch 1: 1 or 2; switch 2: 1, 2 or 3
REF_DAC = None                # reference DAC, mV: 0 - 3000, step 10
# -----------------------------------------------------------------------------

bridge = tesart.Tesart_Q_band_MW_bridge()
try:
    if RESET:
        bridge.mw_bridge_reset()
    if FREQUENCY is not None:
        bridge.mw_bridge_synthesizer(FREQUENCY)
    if REFERENCE is not None:
        bridge.mw_bridge_reference(REFERENCE)
    if ATTENUATION is not None:
        bridge.mw_bridge_att(ATTENUATION)
    for path, value in IF_ATTENUATION.items():
        if value is not None:
            bridge.mw_bridge_att_if(path, value)
    for number, channel in SWITCH.items():
        if channel is not None:
            bridge.mw_bridge_switch(number, channel)
    if REF_DAC is not None:
        bridge.mw_bridge_ref_dac(REF_DAC)

    state = [bridge.mw_bridge_name(), bridge.mw_bridge_telemetry(), bridge.mw_bridge_synthesizer(),
             bridge.mw_bridge_reference(), bridge.mw_bridge_att()]
    state += [bridge.mw_bridge_att_if(path) for path in IF_ATTENUATION]
    state += [bridge.mw_bridge_switch(number) for number in SWITCH]
    state += [bridge.mw_bridge_ref_dac()]
    state += [bridge.mw_bridge_network(setting) for setting in ('IP', 'Mask', 'Gateway', 'MAC')]
    general.message('\n'.join(state))
finally:
    bridge.close_connection()
