# RVC Speech Gate

A drop-in speech gate for the **realtime GUI** of
[RVC (Retrieval-based-Voice-Conversion-WebUI)](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI).

> Unofficial add-on. Not affiliated with or endorsed by RVC-Project. All credit for RVC
> itself goes to its authors; this repository only adds the speech gate.

[中文说明](#中文说明)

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

## Credits and licenses

- [RVC-Project/Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI):
  `gui_v1.py` and `realtime_gui.py` are RVC's files with the speech gate added (MIT).
- [Silero VAD](https://github.com/snakers4/silero-vad) (MIT) and
  [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT), which packaged the
  encoder/decoder ONNX files used here.

See [`LICENSE`](LICENSE) and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). As with RVC
itself, whoever uses the software or distributes voices made with it bears full responsibility
for them.

---

## 中文说明

**问题：** RVC 实时变声会把麦克风听到的**任何**声音都转换成人声——键盘鼠标声、风吹麦克风、
停顿时的底噪，都会变成怪声、机器人语音或含糊不清的"语言"。RVC 本身无法判断声音是不是人声；
自带的"响应阈值"只看音量，"降噪"又会损伤真实人声。

**本补丁：** 用 [Silero VAD](https://github.com/snakers4/silero-vad) 判断是否有人在说话，
没有人声时把**变声输出**平滑静音。

- 不处理你的人声：模型仍然收到完整原始音频，门限只决定何时放出变声结果。
- 保持（hold）：说话结束后继续打开一段时间（默认 300 ms），不切字尾。
- 预开（pre-roll）：在检测到人声前最多提前 120 ms 打开，不切第一个字。
- 10 ms 淡入 / 80 ms 淡出，无爆音；不增加延迟。

**安装：** 按你的 RVC 版本选择文件夹：

- 2024 年 6 月发布包（实时界面是 `gui_v1.py`，用 `go-realtime-gui.bat` 启动）→ `for-RVC-2024-06-package/`
- GitHub 最新 main（2026 重构版，实时界面是 `realtime_gui.py`，用 `go-realtime_gui.bat` 启动）→ `for-RVC-latest-main/`

先备份实时界面文件，再把对应文件夹里的**全部内容**复制到 RVC 目录（有启动脚本的那个目录）并覆盖，
然后照常启动。界面文件改过的话，可以在 RVC 目录里用 `git apply` 应用 `docs/` 下对应的补丁，
再只复制 `tools/` 和 `assets/`。

**使用：** "响度因子"下方新增 **Speech gate (VAD)** 开关、**VAD threshold**（阈值，默认 0.5）、
**VAD hold (ms)**（保持时间，默认 300）。界面底部 **VAD:** 实时显示 open/muted 和人声概率。
噪音仍漏过 → 阈值调到 0.6–0.7；轻声被静音 → 阈值调到 0.3–0.4 或加大保持时间。
"淡入淡出长度"设为 0.15 s 可给预开留出更多前瞻。

非官方补丁，与 RVC-Project 无关。使用者及传播生成声音者自负全部责任。
