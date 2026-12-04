# RVC Speech Gate

[RVC (Retrieval-based-Voice-Conversion-WebUI)](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI)
**实时变声界面（realtime GUI）**的即插即用人声门限补丁。

> 非官方补丁，与 RVC-Project 无关，亦未获其背书。RVC 本身的一切著作权归原作者所有；
> 本仓库仅添加人声门限（speech gate）功能。

[English](README.md) | 简体中文

## 解决的问题

RVC 实时变声会把听到的**任何**声音都转换成人声：键盘敲击声、鼠标点击声、麦克风风噪，
以及句间停顿时的环境底噪，都会被转换成咕噜声、机械音节或含糊不清的“语言”。RVC 本身无法
判断某个声音是否为真实人声。其自带的选项只有响应阈值（音量门限，噪音很容易穿过去）和
频谱降噪（同时会损伤真实人声）。

## 本项目新增内容

基于 [Silero VAD](https://github.com/snakers4/silero-vad) 的**人声门限（speech gate）**。
当未检测到人声时，变声后的输出会平滑淡出至静音。

- **不滤除或篡改人声：** 模型仍然接收包含完整上下文的原始音频；门限仅决定何时放出转换后的人声。
- **保持（Hold）：** 说话结束后门限会继续保持开启一段时间（默认 300 ms），因此字尾和句内短停顿不会被截断。
- **预开（Pre-roll）：** 利用 RVC 实时窗口本身已有的前瞻缓冲，在检测到人声前最多提前 120 ms 打开，避免吞掉第一个音节。
- **无爆音切换：** 10 ms 淡入，80 ms 淡出。
- **零额外延迟：** 不增加变声延迟；每 32 ms 音频的 Silero VAD CPU 开销约 0.1 ms。

## 安装

请根据你的 RVC 版本选择对应的文件夹：

| 你的 RVC 版本 | 实时界面文件 | 启动脚本 | 使用文件夹 |
|---|---|---|---|
| 2024 年 6 月发布包（含 FCPE 选项与共振峰滑块） | `gui_v1.py` | `go-realtime-gui.bat` | [`for-RVC-2024-06-package/`](for-RVC-2024-06-package) |
| GitHub 最新 `main` 分支（2026 重构版：Python 3.12、CUDA Graph、VST） | `realtime_gui.py` | `go-realtime_gui.bat` | [`for-RVC-latest-main/`](for-RVC-latest-main) |

1. 备份你原有的实时界面文件（`gui_v1.py` 或 `realtime_gui.py`）。
2. 将对应文件夹中的**全部内容**复制到你的 RVC 根目录（即包含启动脚本的目录），并允许覆盖原有的界面文件。覆盖后你会得到替换后的界面文件以及以下新增文件：
   ```
   tools/speech_gate.py               (新增)
   tools/test_speech_gate.py          (新增，可选测试工具)
   assets/silero_vad/silero_encoder_v5.onnx
   assets/silero_vad/silero_decoder_v5.onnx
   ```
3. 像往常一样启动实时变声界面即可。无需安装其他依赖：这两个版本均已内置 `onnxruntime`。

如需卸载，将之前备份的界面文件放回原位即可。

如果你的界面文件做过自定义修改，请不要直接覆盖文件，而是改用补丁方式：在 RVC 根目录中运行
`git apply <path>/docs/gui_v1.py.diff`（2024 年 6 月包）或 `docs/realtime_gui.py.diff`（`main` 分支），
然后再仅复制 `tools/` 和 `assets/` 目录。其中 `main` 分支的补丁基于上游提交 `81eed5e8`（2026-08-04）制作。

## 使用方法

在 **响度因子（loudness factor）** 滑块下方新增了以下控制项：

| 控件 | 默认值 | 说明 |
|---|---|---|
| **Speech gate (VAD)** | 开启（on） | 启用人声门限，实时生效。 |
| **VAD threshold** | 0.5 | 打开门限所需的 Silero 人声概率阈值。 |
| **VAD hold (ms)** | 300 | 说话结束后门限继续保持开启的时长。 |

推理耗时旁的 **VAD:** 字段会实时显示当前门限状态（`open` / `muted`）以及当前人声概率，方便你直观观察门限的工作情况。

调参建议：
- 噪音仍能穿透 → 将 **VAD threshold** 调高至 0.6–0.7。
- 轻声说话被误静音 → 将阈值调低至 0.3–0.4，或调大 **VAD hold**。
- 更大的 **淡入淡出长度（fade length）**（例如 0.15 s）能为预开留出更多前瞻缓冲；在 0.05 s 时，单词开头的约 50 ms 偶尔可能会被轻微压低。

## 测试结果

对实时循环的离线仿真测试（`tools/test_speech_gate.py`，采用与实时界面完全一致的分块 / SOLA / 响度处理）：在 6 段口语的停顿间加入合成键盘声、鼠标点击声与风噪；参数为 block 0.25 s、fade 0.15 s、extra 5.0 s、FCPE、响度因子 0.6。

| 指标 | 结果 |
|---|---|
| 保留的可听语音帧（衰减均不超过 6 dB） | 821 / 821 |
| 每段话前 50 / 100 / 200 ms 保留率 | 100% 保留 |
| 漏过的纯噪音帧占比 | 1.4% |
| 停顿处被转换的噪音电平 | 未启用门限时 -52 dBFS → 启用后静音 |

在 10 位说话人与风声、点击声、嗡嗡声、风扇声、粉红/白噪声及 Windows 系统音效的对比测试中，Silero VAD 的语音/噪音区分度 ROC AUC 为 0.971；仅有 2.8% 的非语音窗口超过 0.5 阈值。作为对比，RVC 本身已计算的信号特征无法区分人声与噪音：音色检索特征距离（voice index distance）的 AUC 为 0.42，音高置信度（pitch confidence）为 0.55。

实际实时麦克风效果会因麦克风型号与房间声学环境而异。

### 使用自己的录音测试

在 RVC 根目录中通过 RVC 自带的 Python 运行（整合包为 `runtime\python.exe`，`main` 分支为你当前环境中的 `python`）：

```powershell
.\runtime\python.exe tools\test_speech_gate.py your_recording.wav TEMP\gate_test
```

该脚本会读取实时界面最近一次保存的设置，并输出 `converted_no_gate.wav` 与 `converted_gated.wav` 供对比试听。若将同一段录音的干净人声参考版本作为第三个参数传入，还会同时打印保留了多少人声以及放过了多少噪音。

## 局限性

- **与人声重叠**的噪音仍会被转换；门限仅在说话间隙起作用。
- 紧邻单词开口前（120 ms 预开窗口内）的呼吸声或唇齿音可能会被一并放出。
- 仅实时变声界面（realtime GUI）启用了该门限；WebUI 的离线推理保持不变。

## 贡献者

- **原始 RVC 作者：** `liujing04`、`源文雨`、`Ftps`（[RVC-Project/Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI)）
- **本项目作者：** [Ghostbabylittle](https://github.com/Ghostbabylittle)
- **协作者：** Claude、Antigravity

## 致谢与许可

- [RVC-Project/Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI)：`gui_v1.py` 与 `realtime_gui.py` 为在 RVC 原文件基础上添加人声门限后的衍生文件（MIT 协议）。
- [Silero VAD](https://github.com/snakers4/silero-vad)（MIT 协议）以及对其 encoder/decoder ONNX 模型文件进行拆分打包的 [faster-whisper](https://github.com/SYSTRAN/faster-whisper)（MIT 协议）。

完整许可条款请参阅 [`LICENSE`](LICENSE) 和 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。与 RVC 本身一致，本软件及其相关代码以 MIT 协议开源，作者不对软件具备任何控制力，使用软件者、传播软件导出的声音者自负全责。
