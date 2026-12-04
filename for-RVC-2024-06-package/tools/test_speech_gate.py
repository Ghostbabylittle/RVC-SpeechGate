"""Offline simulation of the realtime GUI loop (gui_v1.py / realtime_gui.py: same
block/SOLA/loudness math as audio_callback) with the speech gate, for listening tests and
measurements.

usage (from the RVC folder, with RVC's Python):
  python tools/test_speech_gate.py <input.wav> <out_dir> [clean_reference.wav]

Settings (model, index, pitch, f0 method, block/fade/extra, loudness, VAD threshold/hold)
come from the realtime GUI's saved config (configs/inuse/config.json in the June 2024
package, configs/config.json on the current main branch).
Writes <out_dir>/converted_no_gate.wav and converted_gated.wav (aligned to the input).
If clean_reference.wav (the same audio without the added noise) is given, also prints how
much speech the gate kept and how much non-speech it let through.
"""
import inspect
import json
import os
import sys
from multiprocessing import Queue

import librosa
import numpy as np
import soundfile as sf
import torch
import torch.nn.functional as F
import torchaudio.transforms as tat

sys.path.append(os.getcwd())

def main():
    in_wav, out_dir = sys.argv[1], sys.argv[2]
    clean_wav = sys.argv[3] if len(sys.argv) > 3 else None
    sys.argv = sys.argv[:1]  # configs.config parses the command line

    from configs.config import Config
    from tools.speech_gate import SpeechGate
    if os.path.exists(os.path.join("infer", "lib", "rtrvc.py")):
        # June 2024 release package (gui_v1.py)
        from infer.lib import rtrvc  # starts a multiprocessing.Manager: needs the __main__ guard on Windows
        cfg_path = "configs/inuse/config.json"
    else:
        # current main branch (realtime_gui.py)
        from infer import rtrvc
        cfg_path = "configs/config.json"

    cfg = json.load(open(cfg_path, encoding="utf-8"))
    config = Config()
    config.use_jit = False
    os.makedirs(out_dir, exist_ok=True)

    common = (cfg.get("pitch", 0), cfg.get("formant", 0.0), cfg["pth_path"], cfg["index_path"],
              cfg.get("index_rate", 0.0))
    if "n_cpu" in inspect.signature(rtrvc.RVC.__init__).parameters:
        rvc = rtrvc.RVC(*common, int(cfg.get("n_cpu", 4)), Queue(), Queue(), config, None)
    else:
        rvc = rtrvc.RVC(*common, config, None)
    sr = rvc.tgt_sr
    dev = config.device
    f0method = cfg.get("f0method", "fcpe")
    rms_mix_rate = float(cfg.get("rms_mix_rate", 0.0))
    zc = sr // 100
    block_frame = int(np.round(cfg.get("block_time", 0.25) * sr / zc)) * zc
    block_frame_16k = 160 * block_frame // zc
    crossfade_frame = int(np.round(cfg.get("crossfade_length", 0.05) * sr / zc)) * zc
    sola_buffer_frame = min(crossfade_frame, 4 * zc)
    sola_search_frame = zc
    extra_frame = int(np.round(cfg.get("extra_time", 2.5) * sr / zc)) * zc
    input_wav = torch.zeros(extra_frame + crossfade_frame + sola_search_frame + block_frame, device=dev)
    input_wav_res = torch.zeros(160 * input_wav.shape[0] // zc, device=dev)
    sola_buffer = torch.zeros(sola_buffer_frame, device=dev)
    skip_head = extra_frame // zc
    return_length = (block_frame + sola_buffer_frame + sola_search_frame) // zc
    fade_in = torch.sin(0.5 * np.pi * torch.linspace(0.0, 1.0, steps=sola_buffer_frame, device=dev)) ** 2
    fade_out = 1 - fade_in
    resampler = tat.Resample(orig_freq=sr, new_freq=16000, dtype=torch.float32).to(dev)
    vad = SpeechGate("assets/silero_vad", cfg.get("vad_threshold", 0.5), cfg.get("vad_hold", 300))

    x, xsr = sf.read(in_wav, dtype="float32", always_2d=True)
    x = librosa.resample(x.mean(1), orig_sr=xsr, target_sr=sr) if xsr != sr else x.mean(1)
    nblocks = int(np.ceil(len(x) / block_frame)) + int(np.ceil((extra_frame + 4 * block_frame) / block_frame))
    x = np.pad(x, (0, nblocks * block_frame - len(x)))
    out_plain = np.zeros(len(x), np.float32)
    out_gated = np.zeros(len(x), np.float32)
    gain_per_frame = {}
    print(f"model sr {sr}, block {block_frame / sr:.2f}s, fade {crossfade_frame / sr:.2f}s, extra {extra_frame / sr:.2f}s, "
          f"f0 {f0method}, pitch {cfg.get('pitch', 0)}, loudness {rms_mix_rate}, VAD thr {vad.threshold} hold {vad.hold_frames * 10} ms")

    for b in range(nblocks):
        indata = x[b * block_frame:(b + 1) * block_frame]
        input_wav[:-block_frame] = input_wav[block_frame:].clone()
        input_wav[-block_frame:] = torch.from_numpy(indata).to(dev)
        input_wav_res[:-block_frame_16k] = input_wav_res[block_frame_16k:].clone()
        input_wav_res[-160 * (block_frame // zc + 1):] = resampler(input_wav[-block_frame - 2 * zc:])[160:]
        vad.push(input_wav_res[-block_frame_16k:].cpu().numpy())
        infer_wav = rvc.infer(input_wav_res, block_frame_16k, skip_head, return_length, f0method)
        if rms_mix_rate < 1:
            iw = input_wav[extra_frame:]
            rms1 = torch.from_numpy(librosa.feature.rms(y=iw[:infer_wav.shape[0]].cpu().numpy(), frame_length=4 * zc, hop_length=zc)).to(dev)
            rms1 = F.interpolate(rms1.unsqueeze(0), size=infer_wav.shape[0] + 1, mode="linear", align_corners=True)[0, 0, :-1]
            rms2 = torch.from_numpy(librosa.feature.rms(y=infer_wav[:].cpu().numpy(), frame_length=4 * zc, hop_length=zc)).to(dev)
            rms2 = F.interpolate(rms2.unsqueeze(0), size=infer_wav.shape[0] + 1, mode="linear", align_corners=True)[0, 0, :-1]
            rms2 = torch.max(rms2, torch.zeros_like(rms2) + 1e-3)
            infer_wav *= torch.pow(rms1 / rms2, torch.tensor(1 - rms_mix_rate))
        conv_input = infer_wav[None, None, :sola_buffer_frame + sola_search_frame]
        cor_nom = F.conv1d(conv_input, sola_buffer[None, None, :])
        cor_den = torch.sqrt(F.conv1d(conv_input ** 2, torch.ones(1, 1, sola_buffer_frame, device=dev)) + 1e-8)
        sola_offset = int(torch.argmax(cor_nom[0, 0] / cor_den[0, 0]))
        infer_wav = infer_wav[sola_offset:]
        infer_wav[:sola_buffer_frame] *= fade_in
        infer_wav[:sola_buffer_frame] += sola_buffer * fade_out
        sola_buffer[:] = infer_wav[block_frame:block_frame + sola_buffer_frame]
        out = infer_wav[:block_frame]
        window_frames = input_wav_res.shape[0] // 160
        first_frame = vad.samples_in // 160 - window_frames + skip_head
        gain = vad.gain_curve(first_frame, block_frame // zc, zc)
        for k in range(block_frame // zc):
            gain_per_frame[first_frame + k] = float(gain[k * zc:(k + 1) * zc].mean())
        # place the block at the input time it represents (removes the realtime latency)
        s0 = first_frame * zc
        if 0 <= s0 and s0 + block_frame <= len(x):
            out_plain[s0:s0 + block_frame] = out.cpu().numpy()
            out_gated[s0:s0 + block_frame] = (out * torch.from_numpy(gain).to(dev)).cpu().numpy()

    n_in = int(np.ceil(sf.info(in_wav).frames * sr / xsr))
    sf.write(os.path.join(out_dir, "converted_no_gate.wav"), out_plain[:n_in], sr)
    sf.write(os.path.join(out_dir, "converted_gated.wav"), out_gated[:n_in], sr)
    print("wrote", os.path.join(out_dir, "converted_no_gate.wav"), "and converted_gated.wav")

    if clean_wav:
        c, csr = sf.read(clean_wav, dtype="float32", always_2d=True)
        c = librosa.resample(c.mean(1), orig_sr=csr, target_sr=sr) if csr != sr else c.mean(1)
        xn = x[:len(c)]
        def db(v):
            return 20 * np.log10(np.sqrt(np.mean(v ** 2)) + 1e-9)
        speech, noise = [], []
        for f in range(len(c) // zc):
            cs, ns = c[f * zc:(f + 1) * zc], xn[f * zc:(f + 1) * zc] - c[f * zc:(f + 1) * zc]
            if f not in gain_per_frame:
                continue
            if db(cs) > -45:
                speech.append(gain_per_frame[f])
            elif db(cs) < -55 and db(ns) > -50:
                noise.append(gain_per_frame[f])
        speech, noise = np.array(speech), np.array(noise)
        print(f"speech frames: {len(speech)}, kept open (gain>0.5): {np.mean(speech > 0.5) * 100:.1f}%, "
              f"muted: {np.mean(speech < 0.5) * 100:.1f}%")
        print(f"non-speech (noise-only) frames: {len(noise)}, passed (gain>0.5): {np.mean(noise > 0.5) * 100:.1f}%")
        def lvl(y):
            e = [db(y[f * zc:(f + 1) * zc]) for f in range(len(c) // zc) if f in gain_per_frame and db(c[f * zc:(f + 1) * zc]) < -55 and db(xn[f * zc:(f + 1) * zc] - c[f * zc:(f + 1) * zc]) > -50]
            return np.mean(e) if e else float("nan")
        print(f"converted noise level in pauses: no gate {lvl(out_plain[:len(c)]):.0f} dBFS -> gated {lvl(out_gated[:len(c)]):.0f} dBFS")


if __name__ == "__main__":
    main()
