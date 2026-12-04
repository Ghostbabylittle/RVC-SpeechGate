"""Speech gate for realtime RVC.

RVC converts *any* sound into voice-like audio: keyboard/mouse clicks, wind on the
microphone and background noise in pauses come out as grunts or garbled "language".
This gate runs Silero VAD (v5, assets/silero_vad, MIT licence) on the 16 kHz audio the
model receives and mutes the *converted output* while nobody is speaking.

It never changes the audio fed to RVC (the model keeps full context), and it never
filters the speech itself: it only decides, per 10 ms frame, whether the converted voice
is let through, with
  * hold      - stays open for hold_ms after speech, so word endings and short pauses
                inside sentences are untouched;
  * pre-roll  - opens up to 120 ms before detected speech (as far as the realtime
                window's lookahead allows), so the first consonant is not cut;
  * ramps     - 10 ms attack / 80 ms release gain ramps, so it never clicks.
"""

import os

import numpy as np
import onnxruntime as ort


class SpeechGate:
    CHUNK = 512    # Silero v5 window at 16 kHz (32 ms)
    CONTEXT = 64   # samples of the previous window prepended to each window (Silero v5)
    HOP = 160      # 10 ms frame at 16 kHz

    def __init__(self, model_dir="assets/silero_vad", threshold=0.5, hold_ms=300, preroll_ms=120,
                 attack_ms=10, release_ms=80):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.encoder = ort.InferenceSession(os.path.join(model_dir, "silero_encoder_v5.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.decoder = ort.InferenceSession(os.path.join(model_dir, "silero_decoder_v5.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.preroll_frames = int(round(preroll_ms / 10))
        self.attack_ms = attack_ms
        self.release_ms = release_ms
        self.set_params(threshold, hold_ms)
        self.reset()

    def set_params(self, threshold, hold_ms):
        self.threshold = float(threshold)
        self.neg_threshold = max(0.01, self.threshold - 0.15)  # Silero's hysteresis
        self.hold_frames = int(round(float(hold_ms) / 10))

    def reset(self):
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros(self.CONTEXT, dtype=np.float32)
        self.pending = np.zeros(0, dtype=np.float32)
        self.samples_in = 0      # 16 kHz samples pushed so far
        self.samples_vad = 0     # samples already analysed
        self.frame_base = 0      # absolute index of self.flags[0]
        self.flags = []          # per 10 ms frame: speech (hysteresis applied)
        self.probs = []          # per 10 ms frame: Silero probability
        self.active = False
        self.gain = 0.0
        self.last_open = False

    @property
    def frames_known(self):
        """Absolute index one past the newest frame with a VAD decision."""
        return self.frame_base + len(self.flags)

    @property
    def last_prob(self):
        return self.probs[-1] if self.probs else 0.0

    def push(self, x16):
        """Feeds the newest 16 kHz samples (in stream order)."""
        x16 = np.asarray(x16, dtype=np.float32).reshape(-1)
        self.samples_in += len(x16)
        self.pending = np.concatenate([self.pending, x16])
        n = len(self.pending) // self.CHUNK
        if n == 0:
            return
        chunks = self.pending[: n * self.CHUNK].reshape(n, self.CHUNK)
        self.pending = self.pending[n * self.CHUNK:]
        ctx = np.empty((n, self.CONTEXT), dtype=np.float32)
        ctx[0] = self.context
        if n > 1:
            ctx[1:] = chunks[:-1, -self.CONTEXT:]
        self.context = chunks[-1, -self.CONTEXT:].copy()
        enc = self.encoder.run(None, {"input": np.concatenate([ctx, chunks], axis=1)})[0]
        enc = enc.reshape(n, 128)
        probs = np.empty(n, dtype=np.float32)
        for i in range(n):
            out, self.state = self.decoder.run(None, {"input": enc[i:i + 1], "state": self.state})
            probs[i] = float(out.reshape(-1)[0])
        # Each 10 ms frame takes the probability of the Silero window containing its centre.
        start = self.samples_vad
        self.samples_vad += n * self.CHUNK
        while True:
            f = self.frames_known
            centre = f * self.HOP + self.HOP // 2
            if centre >= self.samples_vad:
                break
            p = float(probs[(centre - start) // self.CHUNK]) if centre >= start else float(probs[0])
            if p >= self.threshold:
                self.active = True
            elif p < self.neg_threshold:
                self.active = False
            self.flags.append(self.active)
            self.probs.append(p)
        # Keep only what hold / pre-roll can still look at.
        keep = self.hold_frames + self.preroll_frames + 2000
        if len(self.flags) > keep:
            drop = len(self.flags) - keep
            del self.flags[:drop]
            del self.probs[:drop]
            self.frame_base += drop

    def _speech(self, f):
        i = f - self.frame_base
        return 0 <= i < len(self.flags) and self.flags[i]

    def frame_targets(self, first_frame, nframes):
        """Open (1) / closed (0) decision for absolute 10 ms frames [first, first + n)."""
        t = np.zeros(nframes, dtype=np.float32)
        for k in range(nframes):
            f = first_frame + k
            lo = f - self.hold_frames
            hi = min(f + self.preroll_frames, self.frames_known - 1)
            for g in range(max(lo, self.frame_base), hi + 1):
                if self._speech(g):
                    t[k] = 1.0
                    break
        return t

    def gain_curve(self, first_frame, nframes, samples_per_frame):
        """Per-sample gain for the output block covering frames [first, first + n)."""
        targets = self.frame_targets(first_frame, nframes)
        up = samples_per_frame / max(1.0, self.attack_ms / 10.0 * samples_per_frame)
        down = samples_per_frame / max(1.0, self.release_ms / 10.0 * samples_per_frame)
        out = np.empty(nframes * samples_per_frame, dtype=np.float32)
        g = self.gain
        for k, tgt in enumerate(targets):
            g_end = min(tgt, g + up) if tgt > g else max(tgt, g - down)
            out[k * samples_per_frame:(k + 1) * samples_per_frame] = np.linspace(
                g, g_end, samples_per_frame, endpoint=False, dtype=np.float32)
            g = g_end
        self.gain = g
        self.last_open = bool(targets[-1] > 0) if nframes else self.last_open
        return out
