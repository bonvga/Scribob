import queue
import threading
import tkinter as tk


class Overlay:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self._commands = queue.Queue()
        self._ready = threading.Event()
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
                elif command == "destroy":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(40, self._drain)

    def _show_now(self, text):
        if not self.enabled:
            self.root.withdraw()
            return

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

    def hide(self):
        self._commands.put(("hide", None))

    def destroy(self):
        self._commands.put(("destroy", None))
