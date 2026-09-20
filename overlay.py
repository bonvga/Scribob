import queue
import threading
import tkinter as tk

LISTENING_TEXT = "🎙️ ÉCOUTE"


class Overlay:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self._commands = queue.Queue()
        self._ready = threading.Event()
        self._meter_width = 140
        self._meter_height = 5
        self._smoothed_level = 0.0
        self._thread = threading.Thread(target=self._run, daemon=True, name="Overlay")
        self._thread.start()
        self._ready.wait(timeout=3)

    def _run(self):
        try:
            self.root = tk.Tk()
            self.root.withdraw()
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            try:
                self.root.attributes("-alpha", 0.93)
            except Exception:
                pass

            frame = tk.Frame(
                self.root,
                bg="#202020",
                highlightthickness=1,
                highlightbackground="#555555",
            )
            frame.pack()

            self.label = tk.Label(
                frame,
                text="PRÊT",
                bg="#202020",
                fg="white",
                font=("Segoe UI", 10, "bold"),
                padx=18,
                pady=9,
            )
            self.label.pack()

            self.meter = tk.Canvas(
                frame,
                width=self._meter_width,
                height=self._meter_height,
                bg="#3a3a3a",
                highlightthickness=0,
            )
            self.meter.pack(padx=18, pady=(0, 12))
            self._bar = self.meter.create_rectangle(
                0, 0, 0, self._meter_height, fill="#4dd671", width=0
            )

            self._ready.set()
            self.root.after(40, self._drain)

            self.root.mainloop()
        except Exception as exc:
            print(f"Overlay indisponible: {exc}")
            self._ready.set()

    def _drain(self):
        try:
            while True:
                command, value = self._commands.get_nowait()
                if command == "show":
                    self._show_now(value)
                elif command == "hide":
                    self.root.withdraw()
                elif command == "level":
                    self._set_level(value)
                elif command == "destroy":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(40, self._drain)

    def _set_level(self, value):
        value = max(0.0, min(1.0, value))
        # Fast attack, slower decay so the bar reads as a natural VU meter
        # instead of flickering with every audio block.
        rate = 0.6 if value > self._smoothed_level else 0.2
        self._smoothed_level += (value - self._smoothed_level) * rate

        width = self._meter_width * self._smoothed_level
        color = "#e6553a" if self._smoothed_level > 0.85 else "#4dd671"
        self.meter.itemconfig(self._bar, fill=color)
        self.meter.coords(self._bar, 0, 0, width, self._meter_height)

    def _show_now(self, text):
        if not self.enabled:
            self.root.withdraw()
            return

        if text != LISTENING_TEXT:
            self._set_level(0.0)

        self.label.config(text=text)
        self.root.update_idletasks()
        width = self.root.winfo_reqwidth()
        height = self.root.winfo_reqheight()
        x = (self.root.winfo_screenwidth() - width) // 2
        y = self.root.winfo_screenheight() - height - 75
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.deiconify()

    def show(self, text):
        if self.enabled:
            self._commands.put(("show", text))

    def set_level(self, value):
        if self.enabled:
            self._commands.put(("level", value))

    def hide(self):
        self._commands.put(("hide", None))

    def destroy(self):
        self._commands.put(("destroy", None))
