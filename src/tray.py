import queue
import pystray
from PIL import Image, ImageDraw


def _make_icon_image() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Teal filled circle
    draw.ellipse([2, 2, size - 2, size - 2], fill="#3dd7c4")
    # Dark centre dot — makes it look like a focus/target mark
    r = size // 5
    cx = size // 2
    draw.ellipse([cx - r, cx - r, cx + r, cx + r], fill="#0c2622")
    return img


def create_tray(app_queue: queue.Queue, scheduler) -> pystray.Icon:

    def on_open_dashboard(icon, item):
        app_queue.put("open_dashboard")

    def on_log_now(icon, item):
        scheduler.fire_now()

    def on_pause(icon, item):
        scheduler.pause(60)

    def on_weekly_review(icon, item):
        app_queue.put("open_weekly_review")

    def on_quit(icon, item):
        icon.stop()
        app_queue.put("quit")

    menu = pystray.Menu(
        # default=True means this action fires on left-click
        pystray.MenuItem("Log Now", on_log_now, default=True),
        pystray.MenuItem("Open Dashboard", on_open_dashboard),
        pystray.MenuItem("Pause 1h", on_pause),
        pystray.MenuItem("Run Weekly Review", on_weekly_review),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", on_quit),
    )

    return pystray.Icon("FocusLog", _make_icon_image(), "FocusLog", menu=menu)
