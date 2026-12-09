import sys

from app.api.client import ApiClient
from app.config import gateway_url
from app.ui.app import App


def _enable_hidpi():
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def main():
    _enable_hidpi()
    App(ApiClient(gateway_url())).mainloop()


if __name__ == "__main__":
    main()
