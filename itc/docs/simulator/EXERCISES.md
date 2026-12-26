# Pulsed EPR exercises on the simulator

The windows are the same as on the spectrometer; only the devices and the sample are calculated. Do the exercises in order. The expected results are at the end.

## Start

1. Open `atomize-itc`, tab **EPR Endstation Control**. In the simulator panel choose the **Sample** named in the exercise and the **Resonator** `Overcoupled, Q 88`, and press **Start simulator**. To change them press **Stop simulator**, choose, start again and reopen the control windows.
2. Open **Pulsed MW Bridge**. Set **Source 1 Frequency** to 9720 MHz. The **Rotary Vane** starts at 60 dB, where no echo is visible. Open it to 0 dB only after exercise 0.
3. Open **AWG Channel**. Presets are in the **Experiment** menu. **Run Pulses** starts the preview, **Start Experiment** records the experiment, **Stop** ends the preview.

When an experiment ends or is stopped, the simulator compares your tuning with the best one for the same pulses. The report is in the output panel, and the plot **Tuning** shows your echo and the best one. Each percentage is the signal that is left if only this setting is not the best; the last line is for all settings together. The report comes a few seconds after the end. Pulse lengths and distances are not judged. The best amplitudes turn the spins by 90° or 180°; a good repetition rate leaves three to five T₁ between the shots.

In the pulse table P1 is the detection window and P2, P3, ... are the pulses. The spins are excited at Source 1 Frequency − pulse Frequency, here 9720 − 50 = 9670 MHz.

## 0. Ringing check (Coal)

Do this every time before opening the rotary vane. After a pulse the resonator still holds microwave power, which decays with the time Q / (π · ν). If the receiver opens too early, this ringing reaches it.

1. Load **Echo-Detected → Echo-Detected; 2S**. Set the field to 100 G, so that there is no echo.
2. Turn the phase cycling off: type `+x,+x` (no brackets) as the phase of P1, P2 and P3.
3. Press **Run Pulses** with the vane at 60 dB. Find the receiver protection: the noise is much lower while it is closed. When does the receiver open?
4. Open the vane step by step: 60, 40, 30, 20, 15, 10, 5, 0 dB. At each step look at two places. Before 150 ns the pulse P3 becomes visible through the closed protection; this is normal. Just after the receiver opens the signal must not grow; go on only then.
5. Close the vane to 60 dB. Repeat with the resonator `Less overcoupled, Q 300`. At which step would you stop?
6. With Q 300 at 10 dB load the preset again, which turns the phase cycling on, and set 100 G. What happens to the ringing? Why must the check be done without phase cycling?

Return to `Overcoupled, Q 88` for the other exercises.

## 1. Find the echo (Coal)

1. Load **Echo-Detected → Echo-Detected; 2S** and press **Run Pulses**. Why is there no echo?
2. Calculate the field for g = 2.0028 and 9670 MHz: B [G] = 714.48 · ν [GHz] / g. Set it in **Magnetic Field**.
3. Change the field in steps of 1 G until the echo is largest. How far is it from the calculated field?

## 2. Microwave power (Coal)

1. At the best field set the vane to 3, 6 and 10 dB and note the echo height.
2. Return to 0 dB. Change **Amplitude** of P2 and P3 together, keeping P3 twice P2: 10/20, 20/40, 30/60, 40/80, 50/100 %. Which pair gives the largest echo, and why does the echo become smaller above it?

## 3. Resonator (Coal)

1. Return to 30/60 %. Set Source 1 Frequency to 9740 MHz. The echo becomes smaller. Why?
2. Correct the field for the new frequency (20 MHz is about 7 G). Compare the echo with the one at 9720 MHz.
3. Repeat at 9600 MHz with the field 3400 G. What does this say about the resonator?

## 4. Phase cycling (Coal)

1. Return to 9720 MHz and 3443 G. Write down the phases of P1, P2 and P3.
2. Type `+x,+x` (no brackets) in all three. Which new signals appear between 140 and 200 ns? Set the field to 100 G and back: which of them belongs to the spins?
3. Load the preset again. What do the two steps of P2 and the signs of P1 do to these signals and to the echo?

## 5. Repetition rate (Coal)

Set **Repetition Rate** to 1, 5, 10 and 20 kHz and note the echo height. Estimate T₁ from the rate at which the echo starts to fall.

## 6. Field sweep (Coal, then Nitroxide)

1. Load **Echo-Detected; 2S**. Coal: Start Field 3393, End Field 3493, Field Step 1, Acquisitions 10. Press **Start Experiment**. Find the maximum and the width at half height.
2. Change the sample to Nitroxide and reopen the window. Sweep 3380 to 3490 G. Which parts of the spectrum belong to the three nitrogen lines?

## 7. T₂ (Coal, then Nitroxide)

1. Load **T₂ → Hahn Echo; 2S**. Set the field 3443 G and start the preview. The echo is weak because both pulses are at 100 %. Leave the pulses as they are.
2. Set **Integration Left** and **Integration Right** around the echo (270 and 390 ns), Points 60, Acquisitions 50. Start the experiment and fit an exponential decay.
3. Nitroxide: field 3430 G, **Start Increment** 51.2 ns for P1 and 25.6 ns for P3, Points 100, Acquisitions 10. Why must the increment of P1 be twice that of P3?

## 8. T₁ (Coal)

Load **T₁ → Invertion Recovery Echo; 4S; Log**. Field 3443 G, Points 80, Acquisitions 4. Fit the recovery. Compare T₁ with your estimate from exercise 5.

## 9. Nutation (Nitroxide)

Load **Nutation → Rabi Nutation Echo; 4S**. Field 3431 G, Points 60, Acquisitions 10. The length of P2 grows at 20 % amplitude. Find the length of the π pulse, and calculate it for 100 %.

## 10. DEER (Nitroxide pair)

1. Load **PDS → 4pDEER; 8S**. Set the field 3420 G, Amplitude of P2 to 25 %, of P3 and P5 to 50 %.
2. P4 is the pump pulse. Set its Start Increment to 16 ns. Set the integration window 240 to 400 ns, Points 100, Acquisitions 20, and start the experiment.
3. Find the time from the maximum to the first minimum. Twice this time is the dipolar period T. The distance is r [nm] = (52.04 · T [µs])^(1/3).

## 11. ESEEM (Coal with 13C)

1. Load **ESEEM → 3pESEEM; 4S**. Field 3443 G, integration window 250 to 370 ns, Points 100, Acquisitions 50.
2. Set the distance τ between P2 and P3 to 136 ns: Start of P3 136, P4 200, P1 336 ns. Start the experiment. Find the period of the modulation and compare its frequency with the ¹³C frequency, 1.0708 kHz/G · B.
3. Set τ to 272 ns: Start of P3 272, P4 336, P1 608 ns. Where is the modulation? Compare τ with the period.
4. Load **ESEEM → HYSCORE; 16S**. Start of P3 136, P4 232, P5 328, P1 464 ns, the same field, window, Points and Acquisitions. Which frequency do you see?

---

## Expected results

Measured with the simulator at 9720 MHz and 0 dB unless given. Noise changes the values by a few percent.

| Exercise | Result |
| --- | --- |
| 0 | The protection is closed until 149 ns; the noise there is about 7 times lower. The pulse P3 is seen between 85 and 125 ns: 2 mV at 20 dB, 7 mV at 10 dB, 21 mV at 0 dB. A spike of 40 mV at 149 ns is always there: it comes from the receiver protection, not from the pulse. Q 88: it stays 40 mV down to 0 dB. Q 300: 43 mV at 40 dB, 65 mV at 20 dB, 121 mV at 10 dB, 298 mV at 0 dB. With phase cycling the ringing of P3 is subtracted and cannot be seen, but it still reaches the receiver. |
| 1 | The preset field is 3322 G, far from the line. Calculated 3450 G, found 3443 G: the magnet offset is about 6.5 G. Echo 123 mV at 310 ns; at 3450 G 79 mV. |
| 2, vane | 0 dB 123 mV, 3 dB 63 mV, 6 dB 27 mV, 10 dB 8 mV. |
| 2, amplitude | 9, 55, 123, 157, 127 mV. The largest echo is at 40/80 %; above it the pulses turn the spins too far. |
| 3 | 9740 MHz: 77 mV at 3443 G and 143 mV at 3450 G. 9600 MHz: 6 mV. The spins must be excited near the resonator centre, 9692 MHz. |
| 4 | The protection spike of 40 mV at 149 ns, also at 100 G, and the free induction decay of P3, up to 25 mV between 150 and 180 ns, only on the line. The echo stays 123 mV. The two steps invert the echo but not these signals, so the subtraction removes them. |
| 5 | 123, 122, 115, 94 mV. T₁ is some tens of µs. |
| 6 | Coal: maximum 3444 G, width 14 G. Nitroxide: maximum about 3438 G, signal from 3408 to 3478 G. All three nitrogen lines overlap near the maximum; the outer parts belong to the two outer lines. |
| 7 | Coal 215 ns (set in the simulator: 208 ns). Nitroxide 2.7 µs (set: 2.5 µs). The echo moves by twice the change of the pulse distance. |
| 8 | 41 µs (set: 40 µs). |
| 9 | Minimum at about 120 ns, so 24 ns at 100 % and π/2 = 12 ns. |
| 10 | Maximum near 420 ns on the time axis, minimum near 850–950 ns, depth about 0.3. T ≈ 0.8–1.0 µs, r ≈ 3.5–3.7 nm (set: 3.5 nm). |
| 11 | τ = 136 ns: modulation of about 7 %, period 270 ns, 3.7 MHz; the ¹³C frequency at 3450 G is 3.69 MHz. τ = 272 ns is one full period, a blind spot: only noise is left. HYSCORE: one trace of the map, about 10 %, 3.6 MHz. |
