import threading
import tkinter as tk

from paths import icon_tk_path


class TkRoot:
    """Owns the single persistent Tk root, running on its own thread.

    The panel opens as a Toplevel against this one root instead of creating
    its own tk.Tk(). Running more than one Tk() across threads is undefined
    behavior in Tcl/Tk (StringVars can silently bind to the wrong
    interpreter), so the root must be shared. (The overlay is the one
    exception: it owns a separate, variable-free Tk on its own thread.)
    """

    def __init__(self):
        self.root = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()

    def _thread_main(self):
        self.root = tk.Tk()
        self.root.withdraw()
        try:
            self.root.iconbitmap(str(icon_tk_path()))
        except Exception:
            pass
        self._ready.set()
        self.root.mainloop()

    def run(self, fn):
        self._ready.wait()
        self.root.after(0, fn)

    def shutdown(self):
        self._ready.wait(timeout=1)
        if self.root is not None:
            self.root.after(0, self.root.quit)
        self._thread.join(timeout=2)
