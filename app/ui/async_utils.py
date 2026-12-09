import queue
import threading
import tkinter as tk


def run_async(widget, fn, on_ok, on_err=None):
    """Run fn() in a worker thread; deliver the result on the Tk main thread.
    Tkinter is not thread-safe, so widgets must only be touched from on_ok/on_err."""
    results: queue.Queue = queue.Queue()

    def worker():
        try:
            results.put((True, fn()))
        except Exception as exc:  # noqa: BLE001 - forwarded to on_err
            results.put((False, exc))

    def poll():
        try:
            if not widget.winfo_exists():
                return
            ok, value = results.get_nowait()
        except queue.Empty:
            widget.after(50, poll)
            return
        except tk.TclError:
            return
        if ok:
            on_ok(value)
        elif on_err:
            on_err(value)

    threading.Thread(target=worker, daemon=True).start()
    poll()
