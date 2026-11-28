"""Wyoming server: Home Assistant uses Scribob's speech-to-text and text-to-speech.

One TCP port serves both services, which Home Assistant's Wyoming
integration turns into an STT entity (Whisper, with the model dictation
already keeps loaded, on the GPU) and a TTS entity (the downloaded Piper
voices). Scribob can also announce itself over mDNS so Home Assistant
discovers it on its own.

The server runs its own asyncio loop on a background thread; Whisper and
Piper calls are moved off that loop with asyncio.to_thread.
"""
import asyncio
import socket
import threading
import time
from datetime import datetime
from functools import partial

import numpy as np
from faster_whisper.tokenizer import _LANGUAGE_CODES
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioChunkConverter, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.info import (
    AsrModel, AsrProgram, Attribution, Describe, Info, TtsProgram, TtsVoice,
)
from wyoming.server import AsyncEventHandler, AsyncTcpServer
from wyoming.tts import Synthesize

import synthesizer
from logger import log
from version import get_version

DEFAULT_PORT = 10300
SERVICE_TYPE = "_wyoming._tcp.local."
TTS_LANGUAGE = "fr_FR"

_RATE, _WIDTH, _CHANNELS = 16000, 2, 1  # what Whisper is fed
_SAMPLES_PER_CHUNK = 1024
_MAX_AUDIO_SECONDS = 60  # a voice command, not a dictation
_SENTENCE_SILENCE = 0.18

_WHISPER = Attribution(name="OpenAI · SYSTRAN faster-whisper",
                       url="https://github.com/SYSTRAN/faster-whisper")
_PIPER = Attribution(name="Open Home Foundation · Piper",
                     url="https://github.com/OHF-Voice/piper1-gpl")
_PIPER_VOICES = Attribution(name="rhasspy/piper-voices",
                            url="https://huggingface.co/rhasspy/piper-voices")

STT, TTS = "stt", "tts"


def local_ip():
    """The address other machines on the LAN reach this PC at (best guess)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packet is sent: connecting a UDP socket only picks the route, here
        # the default one (192.0.2.1 is a never-routed documentation address).
        # A multicast target would not do: Windows routes it to loopback.
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def whisper_language(language):
    """Map Home Assistant's "fr", "fr-FR" or "fr_FR" to Whisper's "fr"."""
    if not language:
        return None
    code = language.replace("_", "-").split("-")[0].lower()
    return code if code in _LANGUAGE_CODES else None


class WyomingService:
    """Starts, stops and reports on the Wyoming server, as the settings say."""

    def __init__(self, app):
        self.app = app
        self._control = threading.Lock()
        self._wanted = None  # (port, zeroconf) while enabled
        self._server = None  # the running _ServerThread
        self.counts = {STT: 0, TTS: 0}
        self.last_request = None  # (kind, datetime)

    # --- Control -----------------------------------------------------------------

    def apply(self, config):
        """Bring the server in line with `config`. Returns at once."""
        wanted = None
        if config.get("wyoming_enabled"):
            wanted = (int(config.get("wyoming_port") or DEFAULT_PORT),
                      bool(config.get("wyoming_zeroconf", True)))
        if wanted == self._wanted:
            return
        self._wanted = wanted
        # Stopping waits for the old loop to wind down: not on the UI thread.
        threading.Thread(target=self._reconcile, daemon=True,
                         name="WyomingControl").start()

    def _reconcile(self):
        with self._control:
            wanted = self._wanted
            server = self._server
            if server is not None and server.settings == wanted and server.is_alive():
                return
            if server is not None:
                server.shutdown()
                self._server = None
            if wanted is not None:
                server = _ServerThread(self, *wanted)
                server.start()
                server.ready.wait(timeout=10)
                self._server = server

    def shutdown(self):
        """Stop the server for good (Scribob is quitting). Blocking."""
        self._wanted = None
        with self._control:
            if self._server is not None:
                self._server.shutdown()
                self._server = None

    # --- Status --------------------------------------------------------------------

    @property
    def enabled(self):
        return self._wanted is not None

    @property
    def running(self):
        server = self._server
        return server is not None and server.listening

    @property
    def error(self):
        server = self._server
        return server.error if server is not None else None

    @property
    def port(self):
        return self._wanted[0] if self._wanted else None

    def _count(self, kind):
        self.counts[kind] += 1
        self.last_request = (kind, datetime.now())

    # --- What Home Assistant is offered ---------------------------------------------

    def info(self):
        config = self.app.config
        version = get_version()
        model = config.get("model", "large-v3-turbo")
        asr = AsrProgram(
            name="scribob-whisper",
            description="Scribob · Whisper",
            attribution=_WHISPER,
            installed=True,
            version=version,
            models=[AsrModel(
                name=model,
                description=f"Whisper {model}",
                attribution=_WHISPER,
                installed=True,
                version=None,
                languages=list(_LANGUAGE_CODES),
            )],
        )

        # Each speaker of a multi-speaker model is offered as its own voice:
        # Home Assistant's pipeline settings only let users pick a voice.
        downloaded = set(synthesizer.downloaded_models())
        default = synthesizer.find_voice(config.get("tts_voice"))
        voices = [v for v in synthesizer.VOICES if v.model in downloaded]
        voices.sort(key=lambda v: v.id != default.id)  # the default one first
        tts = TtsProgram(
            name="scribob-piper",
            description="Scribob · Piper",
            attribution=_PIPER,
            installed=True,
            version=version,
            voices=[TtsVoice(
                name=voice.id,
                description=voice.label.split(" (")[0],
                attribution=_PIPER_VOICES,
                installed=True,
                version=None,
                languages=[TTS_LANGUAGE],
            ) for voice in voices],
        )
        return Info(asr=[asr], tts=[tts] if voices else [])

    # --- Work, on worker threads ---------------------------------------------------------

    def transcribe(self, audio_bytes, language, names):
        self._count(STT)
        audio = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if len(audio) < _RATE // 10:
            return ""
        language = whisper_language(language) or self.app.config.get("language", "fr")
        started = time.monotonic()
        text = self.app.recognize(audio, language=language, extra_hotwords=names)
        log.info("Wyoming STT (%.1f s d'audio, %.2f s) : %s",
                 len(audio) / _RATE, time.monotonic() - started, text)
        return text

    def resolve_voice(self, voice):
        """(model, speaker) for a Synthesize request's voice, or the default."""
        name = getattr(voice, "name", None)
        speaker = getattr(voice, "speaker", None)
        chosen = synthesizer.VOICES_BY_ID.get(name)
        if chosen is not None and synthesizer.is_downloaded(chosen.model):
            return chosen.model, speaker or chosen.speaker
        if name and chosen is None and synthesizer.is_downloaded(name):
            return name, speaker  # a raw Piper model key, as wyoming-piper uses
        # No voice asked for, or one that is not (or no longer) on disk.
        default = synthesizer.find_voice(self.app.config.get("tts_voice"))
        if not synthesizer.is_downloaded(default.model):
            # The chosen voice was never downloaded: use any voice there is.
            models = synthesizer.downloaded_models()
            if models:
                fallback = next(v for v in synthesizer.VOICES if v.model == models[0])
                return fallback.model, fallback.speaker
        return default.model, default.speaker

    def preload_voice(self):
        model, _speaker = self.resolve_voice(None)
        if synthesizer.is_downloaded(model):
            try:
                self.app.synthesizer.load(model)
            except Exception as exc:
                log.warning("Préchargement de la voix %s impossible: %s", model, exc)

    def synthesize(self, text, voice):
        self._count(TTS)
        model, speaker = self.resolve_voice(voice)
        log.info("Wyoming TTS (%s) : %s", model if not speaker else f"{model}:{speaker}",
                 text)
        return self.app.synthesizer.synthesize(text, model=model, speaker=speaker)


class _ServerThread(threading.Thread):
    """One run of the server: an asyncio loop listening on one port."""

    def __init__(self, service, port, zeroconf):
        super().__init__(daemon=True, name=f"Wyoming:{port}")
        self.service = service
        self.settings = (port, zeroconf)
        self.port = port
        self.zeroconf = zeroconf
        self.ready = threading.Event()  # set once listening, or failed to
        self.listening = False
        self.error = None
        self._loop = None
        self._stop_event = None  # not `_stop`: threading.Thread has one

    def run(self):
        try:
            asyncio.run(self._main())
        except Exception as exc:
            log.exception("Serveur Wyoming arrêté sur une erreur: %s", exc)
            self.error = str(exc)
        finally:
            self.listening = False
            self.ready.set()

    async def _main(self):
        self._loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        server = AsyncTcpServer("0.0.0.0", self.port)
        try:
            await server.start(partial(_Handler, self.service))
        except OSError as exc:
            # WSAEADDRINUSE on Windows (asyncio reports it as errno), EADDRINUSE else.
            in_use = 10048 in (exc.errno, getattr(exc, "winerror", None)) or \
                exc.errno in (48, 98)
            self.error = (f"le port {self.port} est déjà utilisé" if in_use else str(exc))
            log.error("Serveur Wyoming impossible à démarrer: %s", exc)
            return
        self.listening = True
        log.info("Serveur Wyoming à l'écoute sur le port %s", self.port)
        self.ready.set()

        announcer = None
        if self.zeroconf:
            announcer = await _announce(self.port)
        # Have the default voice ready, so Home Assistant's first answer is
        # not delayed by loading it.
        await asyncio.to_thread(self.service.preload_voice)
        try:
            await self._stop_event.wait()
        finally:
            self.listening = False
            if announcer is not None:
                try:
                    await announcer.async_close()
                except Exception:
                    pass
            await server.stop()
            log.info("Serveur Wyoming arrêté")

    def shutdown(self):
        self.ready.wait(timeout=10)
        loop, stop = self._loop, self._stop_event
        if loop is not None and stop is not None:
            try:
                loop.call_soon_threadsafe(stop.set)
            except RuntimeError:
                pass  # the loop already ended (it failed to start)
        self.join(timeout=5)


async def _announce(port):
    """Advertise the server over mDNS, for Home Assistant's auto-discovery."""
    try:
        from zeroconf.asyncio import AsyncServiceInfo, AsyncZeroconf

        name = f"Scribob ({socket.gethostname()})"
        info = AsyncServiceInfo(
            SERVICE_TYPE,
            f"{name}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(local_ip())],
            port=port,
        )
        zeroconf = AsyncZeroconf()
        await zeroconf.async_register_service(info)
        log.info("Serveur Wyoming annoncé en mDNS : %s", name)
        return zeroconf
    except Exception as exc:
        log.warning("Annonce mDNS impossible (découverte automatique indisponible): %s",
                    exc)
        return None


class _Handler(AsyncEventHandler):
    """One Home Assistant connection: a single transcription or synthesis."""

    def __init__(self, service, reader, writer):
        super().__init__(reader, writer)
        self.service = service
        self._converter = AudioChunkConverter(rate=_RATE, width=_WIDTH, channels=_CHANNELS)
        self._audio = bytearray()
        self._language = None
        self._names = None

    async def handle_event(self, event):
        if Describe.is_type(event.type):
            await self.write_event(self.service.info().event())
            return True

        if Transcribe.is_type(event.type):
            request = Transcribe.from_event(event)
            self._language = request.language
            self._names = request.transcript_names
            return True

        if AudioStart.is_type(event.type):
            self._audio.clear()
            return True

        if AudioChunk.is_type(event.type):
            chunk = self._converter.convert(AudioChunk.from_event(event))
            if len(self._audio) < _MAX_AUDIO_SECONDS * _RATE * _WIDTH:
                self._audio += chunk.audio
            return True

        if AudioStop.is_type(event.type):
            try:
                text = await asyncio.to_thread(
                    self.service.transcribe, bytes(self._audio), self._language,
                    self._names)
            except Exception as exc:
                log.exception("Wyoming STT en échec: %s", exc)
                await self.write_event(Error(text=str(exc), code=type(exc).__name__).event())
                return False
            await self.write_event(Transcript(text=text).event())
            return False  # one utterance per connection, as Home Assistant expects

        if Synthesize.is_type(event.type):
            request = Synthesize.from_event(event)
            try:
                await self._synthesize(request)
            except Exception as exc:
                log.exception("Wyoming TTS en échec: %s", exc)
                await self.write_event(Error(text=str(exc), code=type(exc).__name__).event())
                return False
            return True

        return True

    async def _synthesize(self, request):
        """Stream the audio sentence by sentence, as Piper produces it."""
        sentences = self.service.synthesize(request.text, request.voice)
        rate = None
        while True:
            # Each step of the generator runs one Piper inference: off the loop.
            item = await asyncio.to_thread(next, sentences, None)
            if item is None:
                break
            if rate is None:
                rate = item[0]
                await self.write_event(
                    AudioStart(rate=rate, width=_WIDTH, channels=_CHANNELS).event())
            samples = np.concatenate(
                [item[1], np.zeros(int(rate * _SENTENCE_SILENCE), dtype=np.int16)])
            data = samples.tobytes()
            step = _SAMPLES_PER_CHUNK * _WIDTH * _CHANNELS
            for offset in range(0, len(data), step):
                await self.write_event(AudioChunk(
                    audio=data[offset:offset + step], rate=rate, width=_WIDTH,
                    channels=_CHANNELS).event())
        if rate is None:  # nothing to say: still a well-formed, empty stream
            await self.write_event(
                AudioStart(rate=22050, width=_WIDTH, channels=_CHANNELS).event())
        await self.write_event(AudioStop().event())
