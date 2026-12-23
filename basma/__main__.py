# -*- coding: utf-8 -*-
"""تشغيل بصمة: python -m basma  (أو --browser لفتحه بالمتصفح)."""
import os
import sys
import threading
import webbrowser



def clean_only():
    """تشغيل من المهمة المجدولة: تنظيف بالخلفية بدون واجهة."""
    from .schedule import run_clean
    from .store import Store
    st = Store()
    try:
        run_clean(st)
    finally:
        st.flush()


def main():
    if "--meter" in sys.argv:  # عدّاد التنزيل والرفع (عملية بصلاحية المسؤول)
        from . import meter
        return meter.main(sys.argv)
    if "--clean" in sys.argv:
        return clean_only()
    background = "--background" in sys.argv  # من بدء تشغيل ويندوز: بدون نافذة
    from . import shellmenu, tray as traymod
    if "--unregister" in sys.argv:  # من أداة إلغاء التثبيت
        shellmenu.undo_classic()
        return shellmenu.remove()
    if "--do" in sys.argv and not shellmenu.parse(sys.argv):
        return
    task = shellmenu.parse(sys.argv)  # طلب من قائمة الزر اليمين
    turn = shellmenu.LaunchLock() if task else None
    traymod.wait_exit(sys.argv)
    other = traymod.other_instance()
    if other:
        if task:
            shellmenu.send(other, *task)
            turn.release()
            return
        # بصمة شغال من قبل (غالباً جنب الساعة): بنظهر نافذته بدل ما نفتح نسخة تانية
        if not background:
            traymod.show_other(other)
        return
    from . import server
    httpd = server.make_server()
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    traymod.write_lock(port)
    if task:
        server.shell_open({"verb": task[0], "path": task[1]})
    threading.Thread(target=shellmenu.sync, args=(server.STORE.settings().get("shell_menu", True),), daemon=True).start()
    # إذا بصمة مضاف لبدء التشغيل (من خيار التثبيت مثلاً) بنعتبر التشغيل بالخلفية مفعّل
    # (بس إذا القيمة بتشغّل نفس هالنسخة، ما منلمس قيمة نسخة تانية)
    if traymod.autostart_is_me():
        if not server.STORE.settings().get("run_background"):
            server.STORE.save_settings({"run_background": True})
        if "--background" not in traymod.autostart_value():
            try:
                traymod.set_autostart(True)  # بنحدّث الأمر ليشتغل بدون نافذة
            except OSError:
                pass
    # فحوصات خفيفة بالخلفية عشان لوحة "حالة جهازك" تكون جاهزة
    server.TEMP.start()
    server.SYSF.start()
    server.HEALTH.start()
    server.STARTUP.start()
    server.SWUP.start()
    server.PRIV.start()
    server.SEC.start()
    if server.STORE.settings().get("temp_alert", True):
        server.THERMAL.ensure_running()
    server.GUARD.ensure()
    server.GAME.ensure_watch()
    server.WEEKLY.ensure()
    server.CAM.ensure()
    server.VAULT.start()
    server.USB.ensure()
    server.LAN.ensure()
    server.BACKUP.ensure()
    server.PHONE.ensure()
    server.CHANGES.ensure()
    server.NETMON.autostart()
    # ملفات التحديثات اللي انثبتت ما عاد إلها لزوم
    threading.Timer(10.0, server.UPDATER.cleanup).start()
    if server.STORE.settings().get("auto_update", True):
        threading.Timer(4.0, server.UPDATER.check).start()
    use_browser = "--browser" in sys.argv
    window = None
    if not use_browser:
        try:
            import webview
        except Exception:
            use_browser = True

    def keep_bg():
        return bool(server.STORE.settings().get("run_background"))

    def shutdown():
        server.VAULT.lock_now("exit")
        server.BACKUP.cancel()
        server.NETMON._save(True)
        if server.GAME.active():
            server.GAME.stop()  # بنرجّع إعدادات الطاقة والإشعارات والبرامج
        server.SCANNER.cancel()
        server.TOOLS.cancel()
        server.STORE.flush()

    def game_toggle():
        server.GAME.toggle()
        st = server.GAME.st()
        server.notify("وضع الألعاب", "تم تفعيل وضع الألعاب" if st.get("active") else "تم إيقاف وضع الألعاب وإرجاع كل شيء كما كان")
        tray.refresh()

    if use_browser:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        print("بصمة شغال على:", url)

        def b_exit():
            shutdown()
            os._exit(0)
        tray = traymod.Tray(lambda: webbrowser.open(url), game_toggle, server.GAME.active, b_exit)
        if tray.start():
            server.WINDOW["tray"] = tray
        server.WINDOW["show"] = lambda: webbrowser.open(url)
        if "--no-open" not in sys.argv and not background:
            threading.Timer(0.6, lambda: webbrowser.open(url)).start()
        try:
            if turn:
                threading.Timer(1.0, turn.release).start()
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        tray.stop()
        shutdown()
        return

    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    if turn:
        turn.release()
    window = webview.create_window(
        "بصمة", url, width=1320, height=860, min_size=(980, 660), background_color="#07080f",
        resizable=True, maximized=not background, hidden=background)
    server.WINDOW["w"] = window
    flags = {"quit": False, "shown": not background, "told": False}

    def show():
        window.show()
        if not flags["shown"]:
            flags["shown"] = True
            window.maximize()
        else:
            window.restore()

    def on_closing():
        if flags["quit"] or not keep_bg():
            return True
        # بنخفي النافذة بس، وبصمة بيضل شغال جنب الساعة
        threading.Timer(0.05, window.hide).start()
        if not flags["told"]:
            flags["told"] = True
            server.notify("بصمة يعمل في الخلفية", "تستمر حماية التنزيلات والإشعارات. افتح بصمة أو أنهِه من أيقونته بجانب الساعة.")
        return False

    def quit_all():
        flags["quit"] = True
        try:
            window.destroy()
        except Exception:
            os._exit(0)

    def on_drop(e):
        files = (e.get("dataTransfer") or {}).get("files") or []
        paths = [f["pywebviewFullPath"] for f in files if f.get("pywebviewFullPath")]
        if paths and server.VAULT.master and window.evaluate_js("S.screen") == "vault":
            import json
            window.evaluate_js(f"vtAddPaths({json.dumps(paths)})")
            return
        if paths:
            try:
                server.SHRED.add(paths)
            except RuntimeError:
                pass
        window.evaluate_js("loadShred()")

    def on_loaded():
        # إفلات الملفات بيشتغل بس على مربع الحذف النهائي
        box = window.dom.get_element("#shDrop")
        if box:
            box.events.drop += on_drop
        box = window.dom.get_element("#vtDrop")
        if box:
            box.events.drop += on_drop

    window.events.loaded += on_loaded
    window.events.closing += on_closing
    tray = traymod.Tray(show, game_toggle, server.GAME.active, quit_all)
    if tray.start():
        server.WINDOW["tray"] = tray
    server.WINDOW["show"] = show
    webview.start()
    tray.stop()
    shutdown()


if __name__ == "__main__":
    main()
