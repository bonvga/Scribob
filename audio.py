import math
import threading
import numpy as np
import sounddevice as sd

# Level meter calibration: RMS quieter than -60 dBFS reads as silence (0.0),
# 0 dBFS (full scale) reads as full (1.0).
_LEVEL_FLOOR_DB = -60.0


class Recorder:
    def __init__(self, config, level_callback=None):
        self.sample_rate = int(config.get("sample_rate", 16000))
        self.blocksize = int(config.get("blocksize", 1024))
        self.microphone = config.get("microphone")
        self.max_seconds = float(config.get("max_recording_seconds", 180))
        self.level_callback = level_callback
        self._lock = threading.Lock()
        self._stream = None
        self._chunks = []

    def start(self):
        with self._lock:
            if self._stream is not None:
                return
            self._chunks = []
            device = None if self.microphone in (None, "", "default") else int(self.microphone)
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=self.blocksize,
                device=device,
                callback=self._callback,
            )
            self._stream.start()

    def _callback(self, indata, frames, callback_time, status):
        if status:
            print(f"Audio: {status}")
        samples = indata[:, 0]
        with self._lock:
            if self._stream is not None:
                self._chunks.append(samples.copy())

        if self.level_callback is not None:
            try:
                self.level_callback(self._level(samples))
            except Exception:
                pass

    @staticmethod
    def _level(samples):
        rms = float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0
        db = 20 * math.log10(max(rms, 1e-6))
        return max(0.0, min(1.0, (db - _LEVEL_FLOOR_DB) / -_LEVEL_FLOOR_DB))

    def stop(self):
        with self._lock:
            stream = self._stream
            self._stream = None
            chunks = self._chunks
            self._chunks = []

        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

        if not chunks:
            return None

        audio = np.concatenate(chunks).astype(np.float32)

        # Safety limit; normally the max duration is also enforced in app logic.
        max_samples = int(self.max_seconds * self.sample_rate)
        if len(audio) > max_samples:
            audio = audio[:max_samples]
        return audio
