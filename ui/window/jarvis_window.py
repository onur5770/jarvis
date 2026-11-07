#!/usr/bin/env python3
"""Jarvis — normal pencere (GTK4 + libadwaita).

Sistem Python'u ile çalışır (/usr/bin/python3; gi kütüphanesi orada). Jarvis çekirdeğiyle D-Bus üzerinden
konuşur; çekirdek kapalıysa pencere "Kapalı" gösterir ve Başlat düğmesi sunar.

    /usr/bin/python3 ui/window/jarvis_window.py          # elle açma
    /usr/bin/python3 ui/window/jarvis_window.py --auto   # eklenti açtı: Jarvis uyuyunca kendiliğinden kapanır

Solda yüz + durum + düğmeler, sağda sekmeler: Sohbet · Hafıza · Komutlar · Ayarlar.
"""

import json
import math
import os
import subprocess
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

APP_ID = "io.github.onur5770.Jarvis.Window"
NAME = "io.github.onur5770.Jarvis"
PATH = "/io/github/onur5770/Jarvis"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ACTIVE = {"listening", "hearing", "thinking", "speaking", "confirm"}

# Tema: GNOME eklentisindeki theme.js ile aynı renkler (tema katmanı; Aşama 6'da tek kaynaktan okunacak)
THEME = {"fg": (0.91, 0.92, 0.93), "dim": (0.60, 0.63, 0.66), "accent": (0.62, 0.80, 1.00),
         "warm": (0.96, 0.76, 0.42), "off": (0.45, 0.47, 0.50), "line": 1.9}
STATE_STYLE = {"off": ("off", .55), "loading": ("dim", .85), "sleep": ("fg", .60), "listening": ("accent", 1),
               "hearing": ("accent", 1), "thinking": ("accent", 1), "speaking": ("accent", 1), "confirm": ("warm", 1)}
STATE_TEXT = {"off": "Kapalı", "loading": "Hazırlanıyor…", "sleep": "Uykuda · “Hey Jarvis” deyin",
              "listening": "Dinliyorum", "hearing": "Dinliyorum", "thinking": "Düşünüyorum",
              "speaking": "Konuşuyor", "confirm": "Onayınızı bekliyorum"}

CSS = """
window.jarvis { background-color: #121418; }
.jarvis-side { background-color: #16191e; border-right: 1px solid alpha(white, 0.06); }
.jarvis-name { font-size: 20pt; font-weight: 600; letter-spacing: 1px; }
.jarvis-state { color: #9aa0a6; }
.jarvis-chat { padding: 18px 22px; }
.msg-user { background-color: alpha(white, 0.075); border-radius: 14px; padding: 8px 12px; }
.msg-jarvis { border-left: 2px solid alpha(#9eccff, 0.55); padding: 2px 0 2px 12px; }
.msg-confirm { color: #f5c26b; border-left: 2px solid alpha(#f5c26b, 0.7); padding: 2px 0 2px 12px; }
.msg-system { color: #6f757b; font-size: 9pt; font-style: italic; padding-left: 14px; }
.confirm-box { background-color: alpha(#f5c26b, 0.08); border: 1px solid alpha(#f5c26b, 0.28);
               border-radius: 14px; padding: 12px 14px; margin: 0 22px 8px 22px; }
.confirm-text { color: #f3d9a8; }
.btn-yes { background-color: #f5c26b; color: #1d1a14; }
.chat-entry { margin: 6px 22px 18px 22px; }
.empty-hint { color: #6f757b; }
"""


# ------------------------------------------------------------------ yüz
class Face(Gtk.DrawingArea):
    """Eklentideki yüzün aynısı (face.js), büyük boy."""
    W, H = 22, 16

    def __init__(self, size=150):
        super().__init__()
        self.set_content_width(int(size * self.W / self.H))
        self.set_content_height(size)
        self.state, self.level, self._target = "off", 0.0, 0.0
        self._t0 = time.monotonic()
        self.set_draw_func(self._draw)
        self.add_tick_callback(self._tick)

    def set_state(self, s):
        self.state = s
        self.queue_draw()

    def set_level(self, v):
        self._target = max(0.0, min(1.0, v))

    def _tick(self, *_):
        if self.state in ACTIVE or self.state == "loading":
            self.level += (self._target - self.level) * 0.35
            self._target *= 0.92
            self.queue_draw()
        return GLib.SOURCE_CONTINUE

    def _draw(self, _a, cr, w, h):
        s = min(w / self.W, h / self.H)
        cr.translate((w - self.W * s) / 2, (h - self.H * s) / 2)
        cr.scale(s, s)
        color, alpha = STATE_STYLE.get(self.state, STATE_STYLE["off"])
        t = time.monotonic() - self._t0
        if self.state == "loading":
            alpha *= 0.55 + 0.45 * abs(math.sin(t * 2.4))
        # yumuşak hale (aktifken)
        if self.state in ACTIVE:
            r, g, b = THEME[color]
            cr.save()
            cr.arc(11, 8.4, 7.9, 0, 2 * math.pi)
            cr.set_source_rgba(r, g, b, 0.06 + 0.04 * math.sin(t * 2))
            cr.fill()
            cr.restore()
        cr.set_source_rgba(*THEME[color], alpha)
        cr.set_line_width(THEME["line"] * 0.6)
        cr.set_line_cap(1)
        ey, el, er, rad, my, mx = 5.8, 6.6, 15.4, 2.4, 12.0, 11
        st = self.state
        if st == "off":
            for x in (el, er):
                cr.move_to(x - 2, ey)
                cr.line_to(x + 2, ey)
            cr.move_to(mx - 2.2, my)
            cr.line_to(mx + 2.2, my)
            cr.stroke()
            return
        if st == "sleep":
            for x in (el, er):
                cr.new_sub_path()
                cr.arc(x, ey - 1.2, rad, 0.18 * math.pi, 0.82 * math.pi)
            cr.move_to(mx - 2.2, my)
            cr.line_to(mx + 2.2, my)
            cr.stroke()
            return
        dx, dy, squash = 0.0, 0.0, 1.0
        if st == "thinking":
            dx, dy = 1.1 * math.sin(t * 2.2), -0.7
        if st in ("listening", "hearing") and (t % 4.2) < 0.13:
            squash = 0.15
        for x in (el, er):
            cr.save()
            cr.translate(x + dx, ey + dy)
            cr.scale(1, squash)
            cr.arc(0, 0, rad, 0, 2 * math.pi)
            cr.restore()
            cr.fill()
        if st == "loading":
            cr.move_to(mx - 2.2, my)
            cr.line_to(mx + 2.2, my)
            cr.stroke()
        elif st == "confirm":
            cr.arc(mx, my, 1.6, 0, 2 * math.pi)
            cr.stroke()
        elif st == "thinking":
            for i in range(3):
                on = int(t * 3) % 3 == i
                cr.arc(mx - 3 + i * 3, my, 1.15 if on else 0.75, 0, 2 * math.pi)
                cr.fill()
        else:
            open_ = 0.0
            if st == "hearing":
                open_ = 0.4 + self.level * 3.6
            elif st == "speaking":
                open_ = 0.6 + 2.6 * abs(math.sin(t * 9)) * (0.6 + 0.4 * math.sin(t * 3.7))
            if open_ < 0.5:
                cr.arc(mx, my - 4.2, 4.6, 0.30 * math.pi, 0.70 * math.pi)
                cr.stroke()
            else:
                mw, mh = 6.4, min(open_, 4.2)
                x, y, r = mx - mw / 2, my - mh / 2, min(mh / 2, 1.4)
                cr.new_sub_path()
                cr.arc(x + mw - r, y + r, r, -math.pi / 2, 0)
                cr.arc(x + mw - r, y + mh - r, r, 0, math.pi / 2)
                cr.arc(x + r, y + mh - r, r, math.pi / 2, math.pi)
                cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
                cr.close_path()
                cr.fill()


# ------------------------------------------------------------------ Jarvis bağlantısı
class Client:
    def __init__(self, on_change, on_message, on_level):
        self.on_change, self.on_message, self.on_level = on_change, on_message, on_level
        self.proxy = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                                                    None, NAME, PATH, NAME, None)
        self.proxy.connect("notify::g-name-owner", lambda *_: self.on_change(True))
        self.proxy.connect("g-properties-changed", lambda *_: self.on_change(False))
        self.proxy.connect("g-signal", self._signal)

    def _signal(self, _p, _sender, name, params):
        if name == "Message":
            self.on_message(*params.unpack())
        elif name == "Level":
            self.on_level(params.unpack()[0])

    @property
    def running(self):
        return bool(self.proxy.get_name_owner())

    def prop(self, name, default=""):
        v = self.proxy.get_cached_property(name)
        return v.unpack() if v is not None else default

    @property
    def state(self):
        return self.prop("State", "loading") if self.running else "off"

    def call(self, method, args=None, done=None):
        if not self.running:
            return

        def finish(p, res):
            try:
                out = p.call_finish(res)
                if done:
                    done(out.unpack() if out is not None else None)
            except GLib.Error as e:
                print(f"[Jarvis] {method}: {e.message}", file=sys.stderr)
        self.proxy.call(method, args, Gio.DBusCallFlags.NONE, 8000, None, finish)

    def info(self, what, done):
        self.call("GetInfo", GLib.Variant("(s)", (what,)), lambda r: done(json.loads(r[0])))


def start_core():
    """Jarvis çekirdeğini başlat (Aşama 4'te systemd servisi olacak)."""
    subprocess.Popen([os.path.join(ROOT, ".venv", "bin", "python"), "-m", "jarvis"], cwd=ROOT,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def open_path(path):
    Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), None)


# ------------------------------------------------------------------ pencere
class JarvisWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Jarvis", default_width=980, default_height=640)
        self.add_css_class("jarvis")
        self.app = app
        self.client = Client(self._sync, self._on_message, lambda v: self.face.set_level(v))
        self._last_jarvis = None
        self._was_active = False
        self.user_touched = False

        self.toasts = Adw.ToastOverlay()
        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.toasts.set_child(root)
        self.set_content(self.toasts)

        # ---- sol: yüz + durum + düğmeler
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=280)
        side.add_css_class("jarvis-side")
        side.set_margin_top(0)
        side_head = Adw.HeaderBar(show_end_title_buttons=False, show_title=False)
        side_head.add_css_class("flat")
        side.append(side_head)
        side.append(Gtk.Box(vexpand=True))
        self.face = Face(130)
        self.face.set_halign(Gtk.Align.CENTER)
        side.append(self.face)
        name = Gtk.Label(label="Jarvis")
        name.add_css_class("jarvis-name")
        side.append(name)
        self.state_label = Gtk.Label()
        self.state_label.add_css_class("jarvis-state")
        side.append(self.state_label)
        btns = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER, margin_top=14)
        self.btn_main = Gtk.Button()
        self.btn_main.add_css_class("pill")
        self.btn_main.connect("clicked", self._main_clicked)
        btns.append(self.btn_main)
        self.btn_quit = Gtk.Button(icon_name="system-shutdown-symbolic", tooltip_text="Jarvis'i tamamen kapat")
        self.btn_quit.add_css_class("circular")
        self.btn_quit.connect("clicked", lambda *_: self.client.call("Quit"))
        btns.append(self.btn_quit)
        side.append(btns)
        side.append(Gtk.Box(vexpand=True))
        root.append(side)

        # ---- sağ: sekmeler
        right = Adw.ToolbarView(hexpand=True)
        head = Adw.HeaderBar()
        self.stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        head.set_title_widget(switcher)
        right.add_top_bar(head)
        right.set_content(self.stack)
        root.append(right)

        self.stack.add_titled_with_icon(self._chat_page(), "sohbet", "Sohbet", "user-available-symbolic")
        self.mem_page = Adw.PreferencesPage()
        self.stack.add_titled_with_icon(self.mem_page, "hafiza", "Hafıza", "starred-symbolic")
        self.tools_page = Adw.PreferencesPage()
        self.stack.add_titled_with_icon(self.tools_page, "komutlar", "Komutlar", "applications-system-symbolic")
        self.set_page = Adw.PreferencesPage()
        self.stack.add_titled_with_icon(self.set_page, "ayarlar", "Ayarlar", "emblem-system-symbolic")
        self.stack.connect("notify::visible-child-name", lambda *_: self._refresh_tab())

        # kullanıcı pencereyle ilgilendiyse Jarvis uyuyunca kapanmasın
        for ev in (Gtk.GestureClick(), ):
            ev.connect("pressed", lambda *_: setattr(self, "user_touched", True))
            self.add_controller(ev)

        self._sync(True)

    # ---------------------------------------------------------- sohbet
    def _chat_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.list.add_css_class("jarvis-chat")
        clamp = Adw.Clamp(maximum_size=760, child=self.list)
        self.scroll.set_child(clamp)
        box.append(self.scroll)

        self.confirm = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, visible=False)
        self.confirm.add_css_class("confirm-box")
        self.confirm_text = Gtk.Label(wrap=True, xalign=0)
        self.confirm_text.add_css_class("confirm-text")
        self.confirm.append(self.confirm_text)
        cb = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        no = Gtk.Button(label="Hayır")
        no.add_css_class("pill")
        no.connect("clicked", lambda *_: self.client.call("Answer", GLib.Variant("(b)", (False,))))
        yes = Gtk.Button(label="Evet")
        yes.add_css_class("pill")
        yes.add_css_class("btn-yes")
        yes.connect("clicked", lambda *_: self.client.call("Answer", GLib.Variant("(b)", (True,))))
        cb.append(no)
        cb.append(yes)
        self.confirm.append(cb)
        box.append(Adw.Clamp(maximum_size=800, child=self.confirm))

        self.entry = Gtk.Entry(placeholder_text="Jarvis’e yazın…", hexpand=True)
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "mail-send-symbolic")
        self.entry.connect("activate", self._send)
        self.entry.connect("icon-press", self._send)
        self.entry.add_css_class("chat-entry")
        box.append(Adw.Clamp(maximum_size=800, child=self.entry))
        self._show_empty()
        return box

    def _show_empty(self):
        self._empty = Gtk.Label(label="“Hey Jarvis” deyin ya da aşağıya yazın.", vexpand=True)
        self._empty.add_css_class("empty-hint")
        self.list.append(self._empty)

    def _clear(self):
        while (c := self.list.get_first_child()) is not None:
            self.list.remove(c)
        self._last_jarvis = None
        self._show_empty()

    def _send(self, *_):
        text = self.entry.get_text().strip()
        self.entry.set_text("")
        self.user_touched = True
        if not text:
            return
        if not self.client.running:
            self._pending_text = text
            self._on_message("user", text)
            self._on_message("system", "Jarvis başlatılıyor, hazır olunca iletilecek…")
            start_core()
            return
        self.client.call("SendText", GLib.Variant("(s)", (text,)))

    def _on_message(self, role, text):
        if self._empty is not None:
            self.list.remove(self._empty)
            self._empty = None
        if role == "more" and self._last_jarvis is not None:
            self._last_jarvis.set_label(f"{self._last_jarvis.get_label()} {text}")
        else:
            r = "jarvis" if role == "more" else role
            lab = Gtk.Label(label=text, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, xalign=0, selectable=True)
            lab.add_css_class(f"msg-{r}")
            if r == "user":
                lab.set_halign(Gtk.Align.END)
                lab.set_margin_start(90)
            else:
                lab.set_halign(Gtk.Align.FILL)
                lab.set_margin_end(60)
            self.list.append(lab)
            self._last_jarvis = lab if r == "jarvis" else None
        GLib.idle_add(self._scroll_end)

    def _scroll_end(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    # ---------------------------------------------------------- durum
    def _sync(self, owner_changed):
        st = self.client.state
        self.face.set_state(st)
        self.state_label.set_label(STATE_TEXT.get(st, ""))
        running = self.client.running
        if not running:
            self.btn_main.set_label("Başlat")
        elif st in ACTIVE:
            self.btn_main.set_label("Durdur")
        else:
            self.btn_main.set_label("Uyandır")
        self.btn_main.set_sensitive(st != "loading")
        self.btn_quit.set_visible(running)
        pending = self.client.prop("Pending", "") if running else ""
        self.confirm.set_visible(st == "confirm" and bool(pending))
        self.confirm_text.set_label(pending)
        if owner_changed and running:
            self._clear()
            self.client.call("GetHistory", None, lambda r: [self._on_message(a, b) for a, b in r[0]])
            self._refresh_tab()
        # kapalıyken yazılan mesaj: Jarvis hazır olunca gönder
        if running and st not in ("loading", "off") and getattr(self, "_pending_text", None):
            text, self._pending_text = self._pending_text, None
            self._clear()
            self.client.call("SendText", GLib.Variant("(s)", (text,)))
        # eklentinin açtığı pencere: Jarvis uyuyunca (kullanıcı ilgilenmediyse) kapanır
        active = st in ACTIVE
        if self.app.auto and self._was_active and not active and not self.user_touched:
            GLib.timeout_add(2500, self._auto_close)
        self._was_active = active or (self._was_active and st == "loading")

    def _auto_close(self):
        if self.client.state not in ACTIVE and not self.user_touched:
            self.close()
        return False

    def _main_clicked(self, *_):
        self.user_touched = True
        st = self.client.state
        if st == "off":
            start_core()
            self.state_label.set_label("Başlatılıyor…")
        elif st in ACTIVE:
            self.client.call("Stop")
        else:
            self.client.call("Wake")

    # ---------------------------------------------------------- sekmeler
    def _refresh_tab(self):
        name = self.stack.get_visible_child_name()
        if not self.client.running:
            return
        if name == "hafiza":
            self.client.info("memories", self._fill_memories)
        elif name == "komutlar":
            self.client.info("tools", self._fill_tools)
        elif name == "ayarlar":
            self.client.info("settings", lambda s: self.client.info("paths", lambda p: self._fill_settings(s, p)))

    @staticmethod
    def _reset_page(page):
        for g in list(getattr(page, "_groups", [])):
            page.remove(g)
        page._groups = []

    def _group(self, page, title, desc=None):
        g = Adw.PreferencesGroup(title=title, description=desc)
        page.add(g)
        page._groups.append(g)
        return g

    def _fill_memories(self, items):
        self._reset_page(self.mem_page)
        g = self._group(self.mem_page, "Kalıcı hafıza",
                        "Jarvis'in sizin hakkınızda hatırladıkları. “Şunu hatırla …” diyerek eklenir.")
        if not items:
            g.add(Adw.ActionRow(title="Henüz kayıtlı bir bilgi yok"))
            return
        for it in reversed(items):
            fact = it["fact"]
            row = Adw.ActionRow(title=GLib.markup_escape_text(fact.removeprefix("Kullanıcı şunu söyledi: ")),
                                subtitle=it.get("date", ""))
            row.set_title_lines(3)
            b = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Sil")
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, f=fact: self._ask_forget(f))
            row.add_suffix(b)
            g.add(row)

    def _ask_forget(self, fact):
        d = Adw.AlertDialog(heading="Hafızadan silinsin mi?", body=fact.removeprefix("Kullanıcı şunu söyledi: "))
        d.add_response("cancel", "Vazgeç")
        d.add_response("delete", "Sil")
        d.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def done(_d, resp):
            if resp == "delete":
                self.client.call("ForgetMemory", GLib.Variant("(s)", (fact,)),
                                 lambda r: (self.toasts.add_toast(Adw.Toast(title="Silindi")),
                                            self.client.info("memories", self._fill_memories)))
        d.connect("response", done)
        d.present(self)

    def _fill_tools(self, tools):
        self._reset_page(self.tools_page)
        g = self._group(self.tools_page, "Jarvis'in yapabildikleri")
        ga = self._group(self.tools_page, "Sizin eklediğiniz komutlar",
                         "komutlar.yaml dosyasından. Kod yazmadan yeni komut eklemek için dosyayı düzenleyip Yenile'ye basın.")
        bar = Gtk.Box(spacing=6)
        for label, fn in (("komutlar.yaml'ı aç", lambda *_: self.client.info("paths", lambda p: open_path(p["komutlar"]))),
                          ("Yenile", lambda *_: self.client.call("ReloadTools", None, lambda r: (
                              self.toasts.add_toast(Adw.Toast(title=f"{r[0]} araç hazır")),
                              self.client.info("tools", self._fill_tools))))):
            b = Gtk.Button(label=label)
            b.add_css_class("flat")
            b.connect("clicked", fn)
            bar.append(b)
        ga.set_header_suffix(bar)
        for t in tools:
            row = Adw.ActionRow(title=GLib.markup_escape_text(t.get("title", t["name"])),
                                subtitle=GLib.markup_escape_text(t["description"]))
            row.set_subtitle_lines(2)
            if t["confirm"]:
                tag = Gtk.Label(label="onay ister")
                tag.add_css_class("dim-label")
                tag.add_css_class("caption")
                row.add_suffix(tag)
            (ga if t["source"] == "custom" else g).add(row)

    def _fill_settings(self, settings, paths):
        self._reset_page(self.set_page)
        g = self._group(self.set_page, "Ayarlar", "Değişiklikler hemen uygulanır ve config.toml'a kaydedilir.")
        for s in settings:
            g.add(self._setting_row(s))
        f = self._group(self.set_page, "Dosyalar")
        for title, key, sub in (("Hata defteri", "hata_defteri", "Jarvis'in yapamadıkları"),
                                ("Notlar klasörü", "notlar", "Jarvis'in aldığı notlar"),
                                ("config.toml", "config", "Bütün ayarlar"),
                                ("Kayıt (log)", "log", "Teknik ayrıntılar")):
            row = Adw.ActionRow(title=title, subtitle=sub, activatable=True)
            row.add_suffix(Gtk.Image(icon_name="document-open-symbolic"))
            row.connect("activated", lambda _r, p=paths[key]: open_path(p))
            f.add(row)

    def _set(self, key, value):
        def done(r):
            err = r[0] if r else ""
            self.toasts.add_toast(Adw.Toast(title=err or "Kaydedildi", timeout=2))
        self.client.call("SetSetting", GLib.Variant("(ss)", (key, json.dumps(value))), done)

    def _setting_row(self, s):
        key, val, t = s["key"], s.get("value"), s["type"]
        if t == "bool":
            row = Adw.SwitchRow(title=s["label"], subtitle=s.get("hint", ""), active=bool(val))
            row.connect("notify::active", lambda r, _p: self._set(key, r.get_active()))
        elif t == "choice":
            keys = list(s["choices"])
            row = Adw.ComboRow(title=s["label"], subtitle=s.get("hint", ""),
                               model=Gtk.StringList.new([s["choices"][k] for k in keys]))
            if val in keys:
                row.set_selected(keys.index(val))
            row.connect("notify::selected", lambda r, _p: self._set(key, keys[r.get_selected()]))
        elif t == "float":
            row = Adw.SpinRow.new_with_range(s["min"], s["max"], s["step"])
            row.set_title(s["label"])
            row.set_subtitle(s.get("hint", ""))
            row.set_digits(2 if s["step"] < 1 else 0)
            row.set_value(float(val or s["min"]))
            row._t = 0

            def changed(r, _p):            # yazarken her tuşta kaydetmesin
                if r._t:
                    GLib.source_remove(r._t)
                r._t = GLib.timeout_add(600, lambda: (setattr(r, "_t", 0), self._set(key, r.get_value()))[1] or False)
            row.connect("notify::value", changed)
        else:
            row = Adw.EntryRow(title=s["label"], text=str(val or ""), show_apply_button=True)
            row.set_tooltip_text(s.get("hint", ""))
            row.connect("apply", lambda r: self._set(key, r.get_text()))
        return row


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.auto = False
        self.win = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        auto = "--auto" in args
        if self.win is None:
            self.auto = auto
            self.win = JarvisWindow(self)
            self.win.connect("close-request", self._closed)
        elif not auto:                       # elle açıldıysa artık kendiliğinden kapanmasın
            self.auto = False
            self.win.user_touched = True
        if "--toggle" in args and self.win.is_active():
            self.win.close()
            return 0
        for a in args:                       # --sekme=ayarlar → o sekmeyle aç
            if a.startswith("--sekme="):
                self.win.stack.set_visible_child_name(a.split("=", 1)[1])
        self.win.present()
        return 0

    def _closed(self, *_):
        self.win = None
        return False


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
