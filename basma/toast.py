# -*- coding: utf-8 -*-
"""إشعارات ويندوز الحديثة: شعار بصمة واسمه، وأزرار، وشريط تقدم للتقرير الأسبوعي."""
import os
import threading
from xml.sax.saxutils import escape

AUMID = "Basma.Shield"
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "toast-logo.png")
_KEEP = []  # لازم نحتفظ بالإشعارات بالذاكرة عشان أحداث الضغط توصل
_lock = threading.Lock()
_ready = {"ok": None}


def register():
    """تسجيل اسم بصمة وشعاره عند ويندوز (بدون مسؤول) عشان يظهروا بالإشعار بدل «Python»."""
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId\\" + AUMID) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "بصمة")
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, LOGO)
            winreg.SetValueEx(k, "IconBackgroundColor", 0, winreg.REG_SZ, "FF0C0E1A")
            winreg.SetValueEx(k, "ShowInSettings", 0, winreg.REG_DWORD, 1)
        return True
    except OSError:
        return False


def available():
    if _ready["ok"] is None:
        try:
            from winrt.windows.ui.notifications import ToastNotificationManager  # noqa: F401
            _ready["ok"] = register()
        except Exception:  # noqa: BLE001
            _ready["ok"] = False
    return _ready["ok"]


def _xml(title, lines, kind, progress, buttons):
    uri = "file:///" + LOGO.replace("\\", "/")
    body = "".join(f"<text>{escape(x)}</text>" for x in lines[:2])
    prog = ""
    if progress:
        prog = (f'<progress title="{escape(progress["title"])}" value="{progress["value"]:.2f}" '
                f'valueStringOverride="{escape(progress["label"])}" status="{escape(progress.get("status", ""))}"/>')
    acts = "".join(f'<action content="{escape(lbl)}" arguments="{escape(arg)}" activationType="{"system" if arg == "dismiss" else "foreground"}"/>'
                   for lbl, arg in buttons)
    scen = ' scenario="urgent"' if kind == "threat" else ""
    return (f'<toast launch="open" lang="ar-SA"{scen}><visual lang="ar-SA"><binding template="ToastGeneric">'
            f'<text hint-maxLines="1">{escape(title)}</text>{body}'
            f'<image placement="appLogoOverride" src="{escape(uri)}"/>'
            f'<text placement="attribution">بصمة · درعك الذكي</text>{prog}</binding></visual>'
            f'<actions>{acts}</actions>'
            "<audio src=\"ms-winsoundevent:Notification.Default\"/></toast>")


def show(title, msg, kind="info", progress=None, on_open=None, buttons=None):
    """kind: info | threat | report | game. msg: نص بسطور مفصولة بـ \\n."""
    if not available():
        return False
    from winrt.windows.data.xml.dom import XmlDocument
    from winrt.windows.ui.notifications import ToastNotification, ToastNotificationManager
    lines = [x.strip() for x in str(msg).split("\n") if x.strip()]
    if len(lines) > 2:  # ويندوز بيعرض 3 سطور نص كحد أقصى
        lines = [lines[0], " · ".join(lines[1:])]
    btns = buttons or [("فتح بصمة", "open"), ("تجاهل", "dismiss")]
    doc = XmlDocument()
    doc.load_xml(_xml(title, lines, kind, progress, btns))
    n = ToastNotification(doc)

    def activated(sender, args):
        if on_open:
            try:
                on_open()
            except Exception:  # noqa: BLE001
                pass

    n.add_activated(activated)
    with _lock:
        _KEEP.append(n)
        del _KEEP[:-20]
    ToastNotificationManager.create_toast_notifier_with_id(AUMID).show(n)
    return True
