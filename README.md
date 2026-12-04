# RVC Speech Gate

A drop-in speech gate for the **realtime GUI** of
[RVC (Retrieval-based-Voice-Conversion-WebUI)](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI).

> Unofficial add-on. Not affiliated with or endorsed by RVC-Project. All credit for RVC
> itself goes to its authors; this repository only adds the speech gate.

English | [简体中文](README_zh.md)

## The problem

Realtime RVC converts **every** sound it hears into voice. Keyboard and mouse clicks, wind on
the microphone, and background noise in the pauses between sentences come out as grunts,
robotic syllables or garbled "language". RVC has no way to tell whether a sound is a human
voice. Its only built-in options are a loudness threshold (noise easily passes it) and
spectral noise reduction (which also damages real speech).

## What this adds

A **speech gate** driven by [Silero VAD](https://github.com/snakers4/silero-vad). While no
human speech is detected, the converted output is faded to silence.

- **Speech is not filtered.** The model still receives the original audio with full context;
  the gate only decides when the converted voice is let out.
- **Hold:** the gate stays open for a set time after speech (default 300 ms), so word endings
  and short pauses inside sentences are untouched.
- **Pre-roll:** it opens up to 120 ms *before* detected speech, using the lookahead RVC's
  realtime window already has, so the first syllable is not cut.
- **No clicks:** 10 ms fade-in, 80 ms fade-out.
- **Free:** no added latency; Silero costs about 0.1 ms of CPU per 32 ms of audio.

## Install

Pick the folder that matches your RVC:

| Your RVC | Realtime GUI file | Start script | Use folder |
|---|---|---|---|
| June 2024 release package (FCPE option + formant slider) | `gui_v1.py` | `go-realtime-gui.bat` | [`for-RVC-2024-06-package/`](for-RVC-2024-06-package) |
| Current GitHub `main` (2026 rework: Python 3.12, CUDA Graph, VST) | `realtime_gui.py` | `go-realtime_gui.bat` | [`for-RVC-latest-main/`](for-RVC-latest-main) |

1. Back up your realtime GUI file (`gui_v1.py` or `realtime_gui.py`).
2. Copy **everything inside** the matching folder into your RVC folder (the one that contains
   the start script) and allow it to replace the GUI file. You get the replaced GUI file plus:
   ```
   tools/speech_gate.py               (new)
   tools/test_speech_gate.py          (new, optional test tool)
   assets/silero_vad/silero_encoder_v5.onnx
   assets/silero_vad/silero_decoder_v5.onnx
   ```
3. Start the realtime GUI as usual. Nothing else to install: both versions already ship
   `onnxruntime`.

To uninstall, put your backed-up GUI file back.

If your GUI file has been modified, apply the patch instead of replacing the file:
`git apply <path>/docs/gui_v1.py.diff` (June 2024) or `docs/realtime_gui.py.diff` (main),
run inside your RVC folder, then copy only `tools/` and `assets/`. The `main` patch was made
against upstream commit `81eed5e8` (2026-08-04).

## Usage

New controls under the loudness factor (响度因子) slider:

| Control | Default | Meaning |
|---|---|---|
| **Speech gate (VAD)** | on | Enables the gate. Updates live. |
| **VAD threshold** | 0.5 | Silero speech probability needed to open. |
| **VAD hold (ms)** | 300 | How long the gate stays open after speech. |

The **VAD:** field next to the inference time shows the live decision (`open` / `muted`) and
the current speech probability, so you can watch exactly what the gate is doing.

Tuning:
- Noise still gets through → raise **VAD threshold** to 0.6–0.7.
- Soft speech gets muted → lower it to 0.3–0.4, or raise **VAD hold**.
- A larger **fade length** (淡入淡出长度, e.g. 0.15 s) gives the gate more lookahead for the
  pre-roll. At 0.05 s the first ~50 ms of a word can occasionally be softened.

## Test results

Offline simulation of the realtime loop (`tools/test_speech_gate.py`, identical block / SOLA /
loudness processing): six spoken phrases with synthetic keyboard, mouse-click and wind noise in
the pauses; block 0.25 s, fade 0.15 s, extra 5.0 s, FCPE, loudness factor 0.6.

| Measurement | Result |
|---|---|
| Audible speech frames kept (none attenuated by more than 6 dB) | 821 of 821 |
| First 50 / 100 / 200 ms of each phrase | 100% kept |
| Noise-only frames let through | 1.4% |
| Converted noise in pauses | -52 dBFS without the gate → silent |

Speech/noise discrimination of Silero VAD on 10 speakers vs. wind, clicks, hum, fan noise,
pink/white noise and Windows system sounds: ROC AUC 0.971; 2.8% of non-speech windows exceed
the 0.5 threshold. For comparison, signals RVC already computes do not separate them: distance
to the voice index scored AUC 0.42 and pitch confidence 0.55.

Live-microphone results will vary with your microphone and room.

### Test it on your own recording

Run it from your RVC folder with RVC's Python (`runtime\python.exe` in the release package,
your own environment's `python` on `main`):

```powershell
.\runtime\python.exe tools\test_speech_gate.py your_recording.wav TEMP\gate_test
```

It uses the settings the realtime GUI last saved and writes `converted_no_gate.wav` and
`converted_gated.wav` for comparison. Pass a clean version of the same recording as a third
argument to also print how much speech was kept and how much noise was let through.

## Limitations

- Noise that **overlaps** speech is still converted; the gate only acts in the gaps.
- A breath or lip noise right before a word falls inside the 120 ms pre-roll and can come
  through.
- Only the realtime GUI is gated; the WebUI's offline inference is unchanged.

## Contributors

- **Original RVC Authors:** `liujing04`, `源文雨`, `Ftps` ([RVC-Project/Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI))
- **Project Author:** [Ghostbabylittle](https://github.com/Ghostbabylittle)
- **Contributors:** Claude, Antigravity

## Credits and licenses

- [RVC-Project/Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI):
  `gui_v1.py` and `realtime_gui.py` are RVC's files with the speech gate added (MIT).
- [Silero VAD](https://github.com/snakers4/silero-vad) (MIT) and
  [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT), which packaged the
  encoder/decoder ONNX files used here.

See [`LICENSE`](LICENSE) and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). As with RVC
itself, whoever uses the software or distributes voices made with it bears full responsibility
for them.
