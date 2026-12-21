# -*- coding: utf-8 -*-
"""تشغيل بصمة: python -m basma  (أو --browser لفتحه بالمتصفح)."""
import sys
import threading
import webbrowser

from . import server


def main():
    httpd = server.make_server()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    # فحوصات خفيفة بالخلفية عشان لوحة "حالة جهازك" تكون جاهزة
    server.TEMP.start()
    server.SYSF.start()
    server.HEALTH.start()
    server.STARTUP.start()
    server.SWUP.start()
    if server.STORE.settings().get("auto_update", True):
        threading.Timer(4.0, server.UPDATER.check).start()
    use_browser = "--browser" in sys.argv
    window = None
    if not use_browser:
        try:
            import webview
        except Exception:
            use_browser = True

    if use_browser:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        print("بصمة شغال على:", url)
        if "--no-open" not in sys.argv:
            threading.Timer(0.6, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        return

    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    window = webview.create_window(
        "بصمة", url, width=1320, height=860, min_size=(980, 660), background_color="#07080f",
        resizable=True, maximized=True)
    server.WINDOW["w"] = window
    webview.start()
    server.SCANNER.cancel()
    server.TOOLS.cancel()
    server.STORE.flush()


if __name__ == "__main__":
    main()
