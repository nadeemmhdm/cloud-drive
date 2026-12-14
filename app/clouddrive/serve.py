"""Production entry point (Waitress, works on Linux, macOS and Windows)."""
import logging, os, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "clouddrive.settings")

from waitress import serve  # noqa: E402
from clouddrive.wsgi import application  # noqa: E402
from django.conf import settings  # noqa: E402


def background():
    from core import maintenance
    while True:
        try:
            maintenance.run()
        except Exception:
            logging.exception("maintenance failed")
        time.sleep(3600)


if __name__ == "__main__":
    threading.Thread(target=background, daemon=True).start()
    low = os.cpu_count() or 2
    print(f"CLOUD DRIVE listening on {settings.CD['bind']}:{settings.CD['port']}", flush=True)
    serve(application, host=settings.CD["bind"], port=int(settings.CD["port"]),
          threads=min(16, max(4, low * 2)), max_request_body_size=64 * 1024 * 1024,
          channel_timeout=300, ident="CloudDrive")
