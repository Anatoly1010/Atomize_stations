# Atomize stations

Station folders for [Atomize](https://github.com/Anatoly1010/Atomize). Each folder holds one
spectrometer's own files and is installed on top of the core:

```bash
python3 -m pip install -e "path/to/Atomize[serial,modbus,math,bots]"
python3 -m pip install -e path/to/Atomize_treatment
python3 -m pip install -e path/to/Atomize_stations/itc
```

| Folder | Station | Command |
| --- | --- | --- |
| `itc/` | ITC EPR endstation | `atomize-itc`, `epr-auto` |
| `itc2/` | ITC2 CW/TR EPR spectrometer (PC `itc22`) | `atomize-itc2`, `epr-auto` |
| `itc_qband/` | Q-band EPR spectrometer (PC `qband`), a copy of `itc/` | `atomize-itc-qband`, `epr-auto` |
| `itc_qband2/` | Second Q-band EPR spectrometer, a copy of `itc_qband/` without the HPA attenuator control | `atomize-itc-qband2`, `epr-auto` |
