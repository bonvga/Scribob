import threading
import time
import winsound
from pathlib import Path

import keyboard
import pyperclip

from audio import Recorder
from history import History
from history_window import HistoryWindow
from injector import inject_text
from logger import log
from overlay import Overlay
from postprocessor import PostProcessor
from settings import SettingsWindow
from tray import Tray
from transcriber import Transcriber
from ui import TkRoot
from vocabulary import apply_aliases, hotwords


class Scribob:
    def __init__(self, config):
        self.config = config
        self.overlay = Overlay(bool(config.get("overlay", True)))
        self.history = History()
        self.tray = Tray({
            "settings": self.open_settings,
            "open_history": self.open_history,
            "quit": self.quit,
            "get_history": self.history.all,
            "copy": self._copy_to_clipboard,
            "clear_history": self._clear_history,
            "is_enabled": lambda: self._enabled,
            "toggle_enabled": self.toggle_enabled,
        })

        self.recorder = Recorder(self.config, level_callback=self.overlay.set_level)
        self.transcriber = Transcriber(self.config)
        self.postprocessor = PostProcessor(self.config)
        self.tkroot = TkRoot()
        self.settings = SettingsWindow(self, self.tkroot)
        self.history_window = HistoryWindow(self, self.tkroot)

        self._lock = threading.Lock()
        self._recording = False
        self._stopping = False
        self._record_started = 0.0
        self._held_keys = set()
        self._enabled = True

        self._hotkey = str(config.get("hotkey", "ctrl+space")).strip().lower()
        self._mode = config.get("mode", "push_to_talk")
        self._parts = self._parse_hotkey(self._hotkey)
        self._max_seconds = float(config.get("max_recording_seconds", 180))
        self._stop_event = threading.Event()

    @staticmethod
    def _parse_hotkey(value):
        return [x.strip() for x in value.replace("-", "+").split("+") if x.strip()]

    def run(self):
        log.info("Application démarrée | hotkey=%s | mode=%s", self._hotkey, self._mode)
        print("Scribob — prêt.")
        print(f"Raccourci : {self._hotkey}")
        print(f"Mode      : {self._mode}")

        keyboard.hook(self._keyboard_event, suppress=False)

        try:
            self.tray.run()
        finally:
            keyboard.unhook_all()
            self.overlay.destroy()

    def _keyboard_event(self, event):
        try:
            if not self._enabled:
                return

            was_down = event.name in self._held_keys
            if event.event_type == "down":
                # Ignore OS key-repeat events as a second physical press.
                if was_down and self._mode == "toggle":
                    return
                self._held_keys.add(event.name)
            elif event.event_type == "up":
                # For release logic, process before removal.
                pass

            if not self._parts or event.name not in self._parts:
                if event.event_type == "up":
                    self._held_keys.discard(event.name)
                return

            if self._mode == "toggle":
                if event.event_type == "down" and self._hotkey_is_down(event.name):
                    if self._recording:
                        self._stop_recording()
                    else:
                        self._start_recording()
            else:
                if event.event_type == "down" and self._hotkey_is_down(event.name):
                    self._start_recording()
                elif event.event_type == "up" and self._recording:
                    self._stop_recording()

            if event.event_type == "up":
                self._held_keys.discard(event.name)

            self._enforce_timeout()
        except Exception as exc:
            log.exception("Erreur dans le hook clavier: %s", exc)
            print(f"Erreur clavier : {exc}")

    def _hotkey_is_down(self, changed_key):
        return all(p == changed_key or p in self._held_keys for p in self._parts)

    def _start_recording(self):
        with self._lock:
            if not self._enabled or self._recording or self._stopping:
                return
            self._recording = True
            self._record_started = time.monotonic()

        try:
            self.recorder.start()
            self._status("🎙️ ÉCOUTE")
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
            self._status("ERREUR")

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
            self._status("⚙️ TRANSCRIPTION")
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
            self._status("ERREUR")

    def _transcribe_worker(self, audio):
        try:
            if audio is None or len(audio) < 1600:
                log.info("Audio trop court")
                return

            text = self.transcriber.transcribe(
                audio,
                language=self.config.get("language", "fr"),
                initial_prompt=self.config.get("initial_prompt"),
                hotwords=hotwords(self.config.get("vocabulary")),
            )

            if text:
                corrected = apply_aliases(text, self.config.get("vocabulary"))
                if corrected != text:
                    log.info("Transcription Whisper avant alias : %s", text)
                    text = corrected
                print(f"→ {text}")
                log.info("Transcription : %s", text)
                raw_text = text

                if self.config.get("postprocess_enabled"):
                    self._status("🧠 POST-TRAITEMENT")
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
                self.tray.refresh_menu()
                self.history_window.refresh()
                inject_text(
                    text,
                    prepend_space=self.config.get("prepend_space", False),
                )
            else:
                log.info("Aucun texte détecté")
        except Exception as exc:
            log.exception("Erreur transcription: %s", exc)
            print(f"Erreur transcription : {exc}")
            self._status("ERREUR")
            time.sleep(1)
        finally:
            with self._lock:
                self._stopping = False
            self._status("PRÊT")

    def _enforce_timeout(self):
        with self._lock:
            active = self._recording
            started = self._record_started
        if active and time.monotonic() - started > self._max_seconds:
            log.warning("Durée maximale atteinte")
            self._stop_recording()

    def _status(self, text):
        self.tray.set_title(text)
        if text == "PRÊT":
            self.overlay.hide()
        else:
            self.overlay.show(text)

    def open_settings(self):
        self.settings.open()

    def open_history(self):
        self.history_window.open()

    def _copy_to_clipboard(self, text):
        try:
            pyperclip.copy(text)
        except Exception as exc:
            log.exception("Impossible de copier dans le presse-papiers: %s", exc)

    def _clear_history(self):
        self.history.clear()
        self.tray.refresh_menu()
        self.history_window.refresh()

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
        self.tray.set_title("Désactivé")
        self.overlay.hide()
        self.tray.refresh_menu()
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

        threading.Thread(target=worker, daemon=True, name="Unload").start()

    def _enable(self):
        self._enabled = True
        self.tray.set_title("Chargement…")
        self.tray.refresh_menu()
        log.info("Application réactivée; rechargement des modèles")

        def worker():
            try:
                self.transcriber.load()
            except Exception as exc:
                log.exception("Impossible de recharger Whisper: %s", exc)
            self._status("PRÊT")

        threading.Thread(target=worker, daemon=True, name="Reload").start()

    def apply_config(self, new_config):
        self.config = new_config
        self._mode = new_config.get("mode", "push_to_talk")
        self.overlay.enabled = bool(new_config.get("overlay", True))
        self.postprocessor.config = new_config
        log.info("Configuration enregistrée; redémarrage recommandé")

    def quit(self):
        try:
            with self._lock:
                active = self._recording
                self._recording = False
            if active:
                self.recorder.stop()
        finally:
            self.overlay.destroy()
            self.tkroot.run(self.history_window.persist_geometry)
            self.tkroot.shutdown()
            log.info("Application arrêtée")
