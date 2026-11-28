import json
import threading
import time
import winsound

import keyboard
import pyperclip

import hotkey
import status
from audio import Recorder
from autostart import set_autostart
from history import History
from injector import inject_text
from logger import log
from overlay import Overlay
from panel import Panel
from paths import config_path
from postprocessor import PostProcessor
from synthesizer import Synthesizer
from tray import Tray
from transcriber import Transcriber
from ui import TkRoot
from vocabulary import apply_aliases, hotwords
from wyoming_server import WyomingService


class Scribob:
    def __init__(self, config):
        self.config = config
        self.state = status.READY
        self.overlay = Overlay(bool(config.get("overlay", True)))
        self.history = History()
        self.tray = Tray(on_click=self.toggle_panel)

        self.recorder = Recorder(self.config, level_callback=self.overlay.set_level)
        self.transcriber = Transcriber(self.config)
        self.postprocessor = PostProcessor(self.config)
        self.synthesizer = Synthesizer(self.config)
        self.wyoming = WyomingService(self)
        self.tkroot = TkRoot()
        self.panel = Panel(self, self.tkroot)

        self._lock = threading.Lock()
        self._reload_lock = threading.Lock()
        self._recording = False
        self._stopping = False
        self._record_started = 0.0
        self._held_keys = set()
        self._enabled = True
        self._capture = None

        self._mode = config.get("mode", "push_to_talk")
        self._hotkey = hotkey.normalize(config.get("hotkey"))
        self._parts = hotkey.parse(self._hotkey)
        self._max_seconds = float(config.get("max_recording_seconds", 180))

    @property
    def enabled(self):
        return self._enabled

    def run(self):
        log.info("Application démarrée | hotkey=%s | mode=%s", self._hotkey, self._mode)
        print("Scribob — prêt.")
        print(f"Raccourci : {self._hotkey}")
        print(f"Mode      : {self._mode}")

        keyboard.hook(self._keyboard_event, suppress=False)
        self._set_state(status.READY)
        self.panel.prepare()
        self.wyoming.apply(self.config)

        try:
            self.tray.run()
        finally:
            keyboard.unhook_all()
            self.overlay.destroy()

    # --- Keyboard -------------------------------------------------------------------

    def _keyboard_event(self, event):
        try:
            # The library reports "A" instead of "a" while Shift is held.
            name = (event.name or "").lower()
            if not name:
                return
            is_down = event.event_type == "down"

            capture = self._capture
            if capture is not None:
                capture.feed(name, is_down)
                if capture.done:
                    self._capture = None
                if is_down:
                    self._held_keys.add(name)
                else:
                    self._held_keys.discard(name)
                return

            if not self._enabled:
                return

            was_down = name in self._held_keys
            if is_down:
                # Ignore OS key-repeat events as a second physical press.
                if was_down and self._mode == "toggle":
                    return
                self._held_keys.add(name)

            parts = self._parts
            if not parts or name not in parts:
                if not is_down:
                    self._held_keys.discard(name)
                return

            if self._mode == "toggle":
                if is_down and self._hotkey_is_down(name, parts):
                    if self._recording:
                        self._stop_recording()
                    else:
                        self._start_recording()
            else:
                if is_down and self._hotkey_is_down(name, parts):
                    self._start_recording()
                elif not is_down and self._recording:
                    self._stop_recording()

            if not is_down:
                self._held_keys.discard(name)

            self._enforce_timeout()
        except Exception as exc:
            log.exception("Erreur dans le hook clavier: %s", exc)
            print(f"Erreur clavier : {exc}")

    def _hotkey_is_down(self, changed_key, parts):
        return all(p == changed_key or p in self._held_keys for p in parts)

    def begin_hotkey_capture(self, on_done):
        """Route the next key combination to `on_done` instead of dictating.

        `on_done` runs on the keyboard hook thread with the new hotkey string,
        or None if the user pressed Escape.
        """
        self.cancel_hotkey_capture()
        self._capture = hotkey.HotkeyCapture(on_done)

    def cancel_hotkey_capture(self):
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.cancel()

    # --- Dictation -----------------------------------------------------------------------

    def _start_recording(self):
        with self._lock:
            if not self._enabled or self._recording or self._stopping:
                return
            self._recording = True
            self._record_started = time.monotonic()

        try:
            self.recorder.start()
            self._set_state(status.LISTENING)
            if self.config.get("sound_start", True):
                try:
                    winsound.Beep(880, 70)
                except Exception:
                    pass
            log.info("Capture audio démarrée")
        except Exception as exc:
            log.exception("Impossible de démarrer le micro: %s", exc)
            print(f"Erreur audio : {exc}")
            with self._lock:
                self._recording = False
            self._flash_error()

    def _stop_recording(self):
        with self._lock:
            if not self._recording or self._stopping:
                return
            self._stopping = True
            self._recording = False

        try:
            audio = self.recorder.stop()
            if self.config.get("sound_end", True):
                try:
                    winsound.Beep(660, 60)
                except Exception:
                    pass
            self._set_state(status.TRANSCRIBING)
            threading.Thread(
                target=self._transcribe_worker,
                args=(audio,),
                daemon=True,
                name="Transcription",
            ).start()
        except Exception as exc:
            log.exception("Erreur arrêt audio: %s", exc)
            with self._lock:
                self._stopping = False
            self._flash_error()

    def _transcribe_worker(self, audio):
        try:
            if audio is None or len(audio) < 1600:
                log.info("Audio trop court")
                return

            text = self.recognize(
                audio,
                language=self.config.get("language", "fr"),
                initial_prompt=self.config.get("initial_prompt"),
            )

            if text:
                print(f"→ {text}")
                log.info("Transcription : %s", text)
                raw_text = text

                if self.config.get("postprocess_enabled"):
                    self._set_state(status.POSTPROCESSING)
                    processed = self.postprocessor.process(text)
                    if processed != text:
                        log.info("Post-traitement : %s", processed)
                        print(f"⇒ {processed}")
                    text = processed

                if self.config.get("sound_ready", True):
                    try:
                        winsound.Beep(1040, 70)
                    except Exception:
                        pass

                self.history.add(text, raw_text=raw_text)
                self.panel.notify_history()
                inject_text(
                    text,
                    prepend_space=self.config.get("prepend_space", False),
                )
            else:
                log.info("Aucun texte détecté")
        except Exception as exc:
            log.exception("Erreur transcription: %s", exc)
            print(f"Erreur transcription : {exc}")
            self._set_state(status.ERROR)
            time.sleep(1)
        finally:
            with self._lock:
                self._stopping = False
            self._set_state(status.READY if self._enabled else status.DISABLED)

    def recognize(self, audio, language=None, initial_prompt=None, extra_hotwords=None):
        """Whisper transcription with the custom vocabulary applied.

        Shared by dictation and by Home Assistant's requests (which may bring
        their own names to bias the decoding towards, e.g. its rooms).
        """
        vocabulary = self.config.get("vocabulary")
        words = [hotwords(vocabulary) or ""]
        words += [name.strip() for name in extra_hotwords or [] if name and name.strip()]
        text = self.transcriber.transcribe(
            audio,
            language=language,
            initial_prompt=initial_prompt,
            hotwords=" ".join(w for w in words if w) or None,
        )
        corrected = apply_aliases(text, vocabulary)
        if corrected != text:
            log.info("Transcription Whisper avant alias : %s", text)
        return corrected

    def _enforce_timeout(self):
        with self._lock:
            active = self._recording
            started = self._record_started
        if active and time.monotonic() - started > self._max_seconds:
            log.warning("Durée maximale atteinte")
            self._stop_recording()

    def _flash_error(self):
        self._set_state(status.ERROR)

        def settle():
            time.sleep(1.5)
            if self.state == status.ERROR:
                self._set_state(status.READY if self._enabled else status.DISABLED)

        threading.Thread(target=settle, daemon=True).start()

    def _set_state(self, state):
        self.state = state
        self.tray.set_state(state)
        if state in status.OVERLAY_STATES:
            self.overlay.show(state)
        else:
            self.overlay.hide()
        self.panel.notify_state()

    def _wait_until_idle(self):
        while True:
            with self._lock:
                if not self._recording and not self._stopping:
                    return
            time.sleep(0.2)

    # --- Panel actions ---------------------------------------------------------------------

    def toggle_panel(self):
        self.panel.toggle()

    def speak(self, text, on_done=None):
        """Read `text` aloud with the chosen voice. False if it isn't downloaded."""
        if not self.synthesizer.is_voice_available():
            return False
        self.synthesizer.speak(text, on_done=on_done)
        return True

    def stop_speaking(self):
        self.synthesizer.stop()

    def copy_to_clipboard(self, text):
        try:
            pyperclip.copy(text)
        except Exception as exc:
            log.exception("Impossible de copier dans le presse-papiers: %s", exc)

    def clear_history(self):
        self.history.clear()
        self.panel.notify_history()

    def toggle_enabled(self):
        if self._enabled:
            self._disable()
        else:
            self._enable()

    def _disable(self):
        with self._lock:
            recording = self._recording
        if recording:
            self._stop_recording()

        self._enabled = False
        self._set_state(status.DISABLED)
        log.info("Application désactivée")

        def worker():
            # Wait for any in-flight transcription/post-processing to finish
            # before freeing the models out from under it.
            while True:
                with self._lock:
                    if not self._stopping:
                        break
                time.sleep(0.2)
            self.transcriber.unload()
            self.postprocessor.unload()
            self.synthesizer.unload()

        threading.Thread(target=worker, daemon=True, name="Unload").start()

    def _enable(self):
        self._enabled = True
        self._set_state(status.LOADING)
        log.info("Application réactivée; rechargement des modèles")

        def worker():
            try:
                self.transcriber.load()
            except Exception as exc:
                log.exception("Impossible de recharger Whisper: %s", exc)
            if self.state == status.LOADING:
                self._set_state(status.READY if self._enabled else status.DISABLED)

        threading.Thread(target=worker, daemon=True, name="Reload").start()

    # --- Configuration -------------------------------------------------------------------------

    def update_config(self, changes):
        """Save `changes` to config.json and apply them right away."""
        new = dict(self.config)
        new.update(changes)
        config_path().write_text(
            json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        self.apply_config(new)
        if "autostart" in changes:
            set_autostart(bool(new.get("autostart")))

    def apply_config(self, new_config):
        self.config = new_config
        self._mode = new_config.get("mode", "push_to_talk")
        self._hotkey = hotkey.normalize(new_config.get("hotkey"))
        self._parts = hotkey.parse(self._hotkey)
        self._max_seconds = float(new_config.get("max_recording_seconds", 180))
        self.recorder.microphone = new_config.get("microphone")
        self.recorder.max_seconds = self._max_seconds
        self.overlay.enabled = bool(new_config.get("overlay", True))
        if not self.overlay.enabled:
            self.overlay.hide()
        self.postprocessor.config = new_config
        self.synthesizer.config = new_config
        if self.transcriber.reconfigure(new_config):
            self._reload_whisper()
        self.wyoming.apply(new_config)
        log.info("Configuration appliquée")

    def _reload_whisper(self):
        """Swap in a newly selected Whisper model, once no dictation is running."""

        def worker():
            with self._reload_lock:
                self._wait_until_idle()
                self.transcriber.unload()
                if not self._enabled:
                    return  # loaded on re-enable
                self._set_state(status.LOADING)
                try:
                    self.transcriber.load()
                except Exception as exc:
                    log.exception("Impossible de charger le modèle Whisper: %s", exc)
                if self.state == status.LOADING:
                    self._set_state(status.READY if self._enabled else status.DISABLED)

        threading.Thread(target=worker, daemon=True, name="ReloadWhisper").start()

    def quit(self):
        try:
            self.cancel_hotkey_capture()
            with self._lock:
                active = self._recording
                self._recording = False
            if active:
                self.recorder.stop()
            self.synthesizer.stop()
            self.wyoming.shutdown()
        finally:
            self.overlay.destroy()
            self.tkroot.shutdown()
            log.info("Application arrêtée")
            self.tray.stop()
