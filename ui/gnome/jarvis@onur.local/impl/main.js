// Jarvis GNOME eklentisi: üst çubukta durumu gösteren yüz + küçük panel (varsayılan görünüm).
//
// Jarvis'in kendisi ayrı bir program (python -m jarvis). Bu eklenti onunla D-Bus üzerinden
// konuşur: durumu ve konuşmaları gösterir; yazılı komut, onay (Evet/Hayır), uyandır/uyut gönderir.
// Jarvis kapalıysa yüz gri durur, menüden başlatılabilir.
//
//  Sol tık  → küçük paneli aç/kapat
//  Sağ tık  → menü (uyandır/uyut, görünüm, başlat/tamamen kapat)

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {JarvisFace} from './face.js';
import {JarvisHud} from './hud.js';
import {STATE_TEXT} from './theme.js';

const BUS_NAME = 'io.github.onur5770.Jarvis';
const BUS_PATH = '/io/github/onur5770/Jarvis';
const IFACE_XML = `
<node><interface name="${BUS_NAME}">
  <property name="State" type="s" access="read"/>
  <property name="Mode" type="s" access="read"/>
  <property name="Pending" type="s" access="read"/>
  <signal name="Message"><arg type="s" name="role"/><arg type="s" name="text"/></signal>
  <signal name="Level"><arg type="d" name="level"/></signal>
  <method name="Wake"/>
  <method name="Sleep"/>
  <method name="Quit"/>
  <method name="Stop"/>
  <method name="SendText"><arg type="s" name="text" direction="in"/></method>
  <method name="Answer"><arg type="b" name="yes" direction="in"/></method>
  <method name="SetMode"><arg type="s" name="mode" direction="in"/></method>
  <method name="GetHistory"><arg type="a(ss)" name="history" direction="out"/></method>
</interface></node>`;
const JarvisProxy = Gio.DBusProxy.makeProxyWrapper(IFACE_XML);

const ACTIVE = new Set(['listening', 'hearing', 'thinking', 'speaking', 'confirm']);
const MODE_LABEL = {panel: 'Küçük panel', window: 'Normal pencere', hud: 'Tam ekran (HUD)'};
const WINDOW_APP_ID = 'io.github.onur5770.Jarvis.Window';
const CARD_WIDTH = 380;
const CARD_HEIGHT = 540;
const MAX_BUBBLES = 60;


// ------------------------------------------------------------------ Jarvis'e bağlantı
class JarvisClient {
    constructor(onChange, onMessage, onLevel) {
        this._cb = {onChange, onMessage, onLevel};
        this.proxy = null;
        this._sigs = [];
        new JarvisProxy(Gio.DBus.session, BUS_NAME, BUS_PATH, (proxy, error) => {
            if (error) {
                console.error(`[Jarvis] bağlantı hatası: ${error.message}`);
                return;
            }
            this.proxy = proxy;
            this._sigs.push(
                proxy.connect('notify::g-name-owner', () => this._ownerChanged()),
                proxy.connect('g-properties-changed', () => this._cb.onChange()),
                proxy.connectSignal('Message', (_p, _s, [role, text]) => this._cb.onMessage(role, text)),
                proxy.connectSignal('Level', (_p, _s, [level]) => this._cb.onLevel(level)));
            this._ownerChanged();
        }, null, Gio.DBusProxyFlags.DO_NOT_AUTO_START);
    }

    get running() {
        return !!this.proxy?.g_name_owner;
    }

    get state() {
        return this.running ? (this.proxy.State ?? 'loading') : 'off';
    }

    get mode() {
        return (this.running && this.proxy.Mode) || 'panel';
    }

    get pending() {
        return (this.running && this.proxy.Pending) || '';
    }

    _ownerChanged() {
        this._cb.onChange(true);
    }

    call(method, ...args) {
        if (!this.running)
            return;
        this.proxy[`${method}Remote`](...args, (_res, err) => {
            if (err)
                console.error(`[Jarvis] ${method}: ${err.message}`);
        });
    }

    history(cb) {
        if (!this.running)
            return;
        this.proxy.GetHistoryRemote(([items], err) => {
            if (!err)
                cb(items);
        });
    }

    destroy() {
        if (this.proxy) {
            for (const id of this._sigs) {
                try {
                    this.proxy.disconnectSignal(id);
                } catch {
                    this.proxy.disconnect(id);
                }
            }
        }
        this._sigs = [];
        this.proxy = null;
    }
}


// ------------------------------------------------------------------ küçük panel
const JarvisCard = GObject.registerClass(
class JarvisCard extends St.BoxLayout {
    _init(client, startJarvis) {
        super._init({
            style_class: 'jarvis-card',
            vertical: true,
            reactive: true,
            visible: false,
            opacity: 0,
            width: CARD_WIDTH,
        });
        this._client = client;
        this._startJarvis = startJarvis;
        this._lastJarvis = null;
        this.queued = [];          // Jarvis kapalıyken yazılanlar: açılınca gönderilir

        // ---- başlık: büyük yüz + durum + düğmeler
        const header = new St.BoxLayout({style_class: 'jarvis-header'});
        this.face = new JarvisFace(34, {style_class: 'jarvis-face-big'});
        header.add_child(this.face);
        const titles = new St.BoxLayout({vertical: true, x_expand: true, y_align: Clutter.ActorAlign.CENTER});
        titles.add_child(new St.Label({text: 'Jarvis', style_class: 'jarvis-title'}));
        this._status = new St.Label({text: '', style_class: 'jarvis-status'});
        titles.add_child(this._status);
        header.add_child(titles);
        // ■ Durdur: düşünürken/konuşurken/dinlerken her an çalışır → hemen susar ve uyur
        this._stopBtn = this._iconButton('media-playback-stop-symbolic', () => this._client.call('Stop'), 'jarvis-stop-btn');
        header.add_child(this._stopBtn);
        // ⏻ Kapat: Jarvis tamamen kapanır (mikrofonu bırakır). Panele yazınca yeniden açılır.
        this._quitBtn = this._iconButton('system-shutdown-symbolic', () => this._client.call('Quit'));
        header.add_child(this._quitBtn);
        // × Paneli gizle (Jarvis çalışmaya devam eder)
        header.add_child(this._iconButton('window-close-symbolic', () => this.hideCard()));
        this.add_child(header);

        // ---- konuşma dökümü
        this._scroll = new St.ScrollView({
            style_class: 'jarvis-scroll',
            hscrollbar_policy: St.PolicyType.NEVER,
            vscrollbar_policy: St.PolicyType.AUTOMATIC,
            overlay_scrollbars: true,
            x_expand: true,
            y_expand: true,
        });
        this._list = new St.BoxLayout({vertical: true, style_class: 'jarvis-list'});
        this._scroll.set_child(this._list);
        this.add_child(this._scroll);
        this._empty = new St.Label({text: '“Hey Jarvis” deyin ya da aşağıya yazın.', style_class: 'jarvis-empty'});
        this._list.add_child(this._empty);

        // ---- onay kutusu
        this._confirm = new St.BoxLayout({vertical: true, style_class: 'jarvis-confirm', visible: false});
        this._confirmText = this._wrapLabel('', 'jarvis-confirm-text');
        this._confirm.add_child(this._confirmText);
        const btns = new St.BoxLayout({style_class: 'jarvis-confirm-buttons', x_align: Clutter.ActorAlign.END});
        btns.add_child(this._button('Hayır', 'jarvis-btn', () => this._client.call('Answer', false)));
        btns.add_child(this._button('Evet', 'jarvis-btn jarvis-btn-primary', () => this._client.call('Answer', true)));
        this._confirm.add_child(btns);
        this.add_child(this._confirm);

        // ---- yazı kutusu
        this._entry = new St.Entry({
            style_class: 'jarvis-entry',
            hint_text: 'Jarvis’e yazın…',
            can_focus: true,
            x_expand: true,
        });
        this._entry.clutter_text.connect('activate', () => {
            const text = this._entry.get_text().trim();
            this._entry.set_text('');
            if (!text)
                return;
            if (this._client.running && this._client.state !== 'loading') {
                this._client.call('SendText', text);
                return;
            }
            // Jarvis kapalı ya da yükleniyor: mesajı sakla, gerekirse başlat, hazır olunca gönder
            this.queued.push(text);
            this.addMessage('user', text);
            if (!this._client.running) {
                this.addMessage('system', 'Jarvis başlatılıyor, hazır olunca iletilecek…');
                this._startJarvis();
            }
        });
        this._entry.clutter_text.connect('key-press-event', (_a, ev) => {
            if (ev.get_key_symbol() === Clutter.KEY_Escape) {
                this._releaseFocus();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this.add_child(this._entry);
    }

    _iconButton(icon, fn, extraClass = '') {
        const b = new St.Button({
            style_class: `jarvis-icon-btn ${extraClass}`.trim(),
            child: new St.Icon({icon_name: icon, icon_size: 14}),
            y_align: Clutter.ActorAlign.CENTER,
        });
        b.connect('clicked', fn);
        return b;
    }

    _button(label, cls, fn) {
        const b = new St.Button({label, style_class: cls, can_focus: true});
        b.connect('clicked', fn);
        return b;
    }

    _wrapLabel(text, cls) {
        const l = new St.Label({text, style_class: cls, x_expand: true});
        l.clutter_text.line_wrap = true;
        l.clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
        l.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
        return l;
    }

    _releaseFocus() {
        if (global.stage.get_key_focus() === this._entry.clutter_text)
            global.stage.set_key_focus(null);
    }

    // ---- içerik
    clear() {
        this._list.destroy_all_children();
        this._lastJarvis = null;
        this._empty = new St.Label({text: '“Hey Jarvis” deyin ya da aşağıya yazın.', style_class: 'jarvis-empty'});
        this._list.add_child(this._empty);
    }

    addMessage(role, text) {
        if (this._empty) {
            this._empty.destroy();
            this._empty = null;
        }
        if (role === 'more' && this._lastJarvis) {
            this._lastJarvis.text = `${this._lastJarvis.text} ${text}`;
        } else {
            const r = role === 'more' ? 'jarvis' : role;
            const row = new St.BoxLayout({
                style_class: `jarvis-row jarvis-row-${r}`,
                x_align: r === 'user' ? Clutter.ActorAlign.END : Clutter.ActorAlign.FILL,
                x_expand: true,
            });
            const label = this._wrapLabel(text, `jarvis-msg jarvis-msg-${r}`);
            row.add_child(label);
            this._list.add_child(row);
            this._lastJarvis = r === 'jarvis' ? label : null;
            while (this._list.get_n_children() > MAX_BUBBLES)
                this._list.get_first_child().destroy();
        }
        this._scrollToEnd();
    }

    _scrollToEnd() {
        GLib.idle_add(GLib.PRIORITY_LOW, () => {
            const adj = this._scroll.vadjustment;
            adj.ease(adj.upper - adj.page_size, {duration: 160, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
            return GLib.SOURCE_REMOVE;
        });
    }

    sync() {
        const st = this._client.state;
        this.face.state = st;
        this._status.text = STATE_TEXT[st] ?? '';
        this._stopBtn.visible = ACTIVE.has(st);
        this._quitBtn.visible = this._client.running;
        const q = this._client.pending;
        this._confirm.visible = st === 'confirm' && !!q;
        this._confirmText.text = q;
        this._entry.hint_text = this._client.running ? 'Jarvis’e yazın…' : 'Yazın, Jarvis açılsın…';
    }

    // ---- göster / gizle (pencereleri kapatmaz, odak çalmaz)
    place() {
        const m = Main.layoutManager.primaryMonitor;
        if (!m)
            return;
        this.set_size(CARD_WIDTH, Math.min(CARD_HEIGHT, Math.round(m.height * 0.7)));
        this.set_position(m.x + m.width - CARD_WIDTH - 12, m.y + Main.panel.height + 8);
    }

    get shown() {
        return this.visible && this._target !== false;
    }

    showCard() {
        this._target = true;
        this.place();
        if (!this.visible) {
            this.translation_y = -8;
            this.show();
        }
        this.ease({opacity: 255, translation_y: 0, duration: 180, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
        this._scrollToEnd();
    }

    hideCard() {
        this._target = false;
        this._releaseFocus();
        this.ease({
            opacity: 0, translation_y: -8, duration: 160, mode: Clutter.AnimationMode.EASE_IN_QUAD,
            onComplete: () => {
                if (this._target === false)
                    this.hide();
            },
        });
    }
});


// ------------------------------------------------------------------ üst çubuk düğmesi
const JarvisIndicator = GObject.registerClass(
class JarvisIndicator extends PanelMenu.Button {
    _init(ext) {
        super._init(0.5, 'Jarvis', false);
        this._ext = ext;
        this._wasActive = false;
        this._hideTimer = 0;

        // Üst çubukta: yuvarlak hap içinde yüz. Aktifken hap hafifçe renklenir.
        this._pill = new St.BoxLayout({style_class: 'jarvis-pill', y_align: Clutter.ActorAlign.CENTER});
        this.face = new JarvisFace(20);
        this._pill.add_child(this.face);
        this.add_child(this._pill);
        this.add_style_class_name('jarvis-panel-button');

        this.client = new JarvisClient(
            ownerChanged => this._sync(ownerChanged),
            (role, text) => this._onMessage(role, text),
            level => {
                this.face.setLevel(level);
                this.card.face.setLevel(level);
                this.hud?.setLevel(level);
            });

        this.card = new JarvisCard(this.client, () => this._ext.startJarvis());
        Main.layoutManager.addChrome(this.card, {affectsInputRegion: true, trackFullscreen: true});
        this.hud = new JarvisHud(this.client);
        this._lastMode = null;

        this._buildMenu();
        this._sync(true);
    }

    _buildMenu() {
        this._wakeItem = this.menu.addAction('Uyandır', () => this.client.call('Wake'));
        this._sleepItem = this.menu.addAction('Uyut', () => this.client.call('Sleep'));
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._modeItems = {};
        const modes = new PopupMenu.PopupSubMenuMenuItem('Görünüm');
        for (const [m, label] of Object.entries(MODE_LABEL)) {
            const it = new PopupMenu.PopupMenuItem(label);
            it.connect('activate', () => this.client.call('SetMode', m));
            modes.menu.addMenuItem(it);
            this._modeItems[m] = it;
        }
        this._modesMenu = modes;
        this.menu.addMenuItem(modes);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._startItem = this.menu.addAction('Jarvis’i başlat', () => this._ext.startJarvis());
        this._quitItem = this.menu.addAction('Tamamen kapat', () => this.client.call('Quit'));
    }

    // Sol tık: paneli aç/kapat. Sağ tık: menü.
    vfunc_event(event) {
        if (event.type() === Clutter.EventType.BUTTON_PRESS && event.get_button() === Clutter.BUTTON_PRIMARY) {
            const mode = this.client.running ? this.client.mode : 'panel';
            if (mode === 'window')
                this._toggleWindow();
            else if (mode === 'hud')
                this.hud.shown ? this.hud.hide() : this.hud.show();
            else if (this.card.shown)
                this.card.hideCard();
            else
                this.card.showCard();
            return Clutter.EVENT_STOP;
        }
        if (event.type() === Clutter.EventType.BUTTON_PRESS || event.type() === Clutter.EventType.TOUCH_BEGIN)
            return super.vfunc_event(event);
        return Clutter.EVENT_PROPAGATE;
    }

    _onMessage(role, text) {
        this.card.addMessage(role, text);
        this.hud.addMessage(role, text);
        if (this.client.mode === 'panel' && !this.card.shown && role !== 'user')
            this.card.showCard();      // hatırlatma gibi kendiliğinden konuşmalar da görünsün
    }

    _sync(ownerChanged = false) {
        const st = this.client.state;
        this.face.state = st;
        for (const c of ['active', 'confirm', 'off'])
            this._pill.remove_style_class_name(`jarvis-pill-${c}`);
        if (st === 'confirm')
            this._pill.add_style_class_name('jarvis-pill-confirm');
        else if (ACTIVE.has(st))
            this._pill.add_style_class_name('jarvis-pill-active');
        else if (st === 'off')
            this._pill.add_style_class_name('jarvis-pill-off');
        this.card.sync();
        this.hud.sync();

        if (ownerChanged && !this.card.queued.length) {
            this.card.clear();
            this.client.history(items => {
                for (const [role, text] of items)
                    this.card.addMessage(role, text);
            });
        }

        const running = this.client.running;
        // Kapalıyken yazılan mesajlar: Jarvis hazır olunca (yükleme bitince) gönderilir
        if (running && st !== 'loading' && this.card.queued.length) {
            const items = this.card.queued.splice(0);
            this.card.clear();
            for (const text of items)
                this.client.call('SendText', text);
        }
        this._wakeItem.visible = running && !ACTIVE.has(st);
        this._sleepItem.visible = running && ACTIVE.has(st);
        this._modesMenu.visible = running;
        this._startItem.visible = !running;
        this._quitItem.visible = running;
        for (const [m, it] of Object.entries(this._modeItems))
            it.setOrnament(m === this.client.mode ? PopupMenu.Ornament.DOT : PopupMenu.Ornament.NONE);

        // Görünüm: uyanınca seçili görünüm açılır, uyuyunca biraz sonra kapanır
        const active = ACTIVE.has(st);
        const mode = this.client.mode;
        if (running && mode !== this._lastMode) {        // görünüm değişti → eskisini kapat, yenisini aç
            if (mode !== 'panel' && this.card.shown)
                this.card.hideCard();
            if (mode !== 'hud' && this.hud.shown)
                this.hud.hide();
            if (this._lastMode !== null) {
                if (mode === 'panel')
                    this.card.showCard();
                else if (mode === 'hud')
                    this.hud.show();
                else
                    this._openWindow(false);
            }
            this._lastMode = mode;
        }
        if (active && !this._wasActive) {
            if (mode === 'panel')
                this.card.showCard();
            else if (mode === 'hud')
                this.hud.show();
            else
                this._openWindow(true);
        }
        if (!active && this._wasActive && mode !== 'window')
            this._scheduleHide();
        if (active && this._hideTimer) {
            GLib.source_remove(this._hideTimer);
            this._hideTimer = 0;
        }
        this._wasActive = active;
    }

    _scheduleHide() {
        if (this._hideTimer)
            GLib.source_remove(this._hideTimer);
        this._hideTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 2500, () => {
            this._hideTimer = 0;
            if (!ACTIVE.has(this.client.state)) {
                if (this.card.shown)
                    this.card.hideCard();
                if (this.hud.shown)
                    this.hud.hide();
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    // ---- normal pencere (ayrı GTK uygulaması)
    _findWindow() {
        return global.get_window_actors().map(a => a.meta_window)
            .find(w => w.get_gtk_application_id() === WINDOW_APP_ID || w.get_wm_class() === WINDOW_APP_ID) ?? null;
    }

    _openWindow(auto) {
        const w = this._findWindow();
        if (w) {
            Main.activateWindow(w);
            return;
        }
        const script = GLib.build_filenamev([GLib.get_home_dir(), 'jarvis', 'ui', 'window', 'jarvis_window.py']);
        try {
            Gio.Subprocess.new(['/usr/bin/python3', script, ...(auto ? ['--auto'] : [])], Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notifyError('Jarvis penceresi açılamadı', e.message);
            return;
        }
        // Wayland odak kuralı: arka plandan açılan pencere öne gelmeyebilir → açılınca eklenti öne getirir
        const sig = global.display.connect('window-created', (_d, win) => {
            const check = () => {
                if (win.get_gtk_application_id() === WINDOW_APP_ID || win.get_wm_class() === WINDOW_APP_ID) {
                    global.display.disconnect(sig);
                    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, () => (Main.activateWindow(win), GLib.SOURCE_REMOVE));
                    return true;
                }
                return false;
            };
            if (!check())
                win.connect('notify::wm-class', check);
        });
        GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 8, () => {
            try {
                global.display.disconnect(sig);
            } catch {}
            return GLib.SOURCE_REMOVE;
        });
    }

    _toggleWindow() {
        const w = this._findWindow();
        if (w && w.has_focus())
            w.delete(global.get_current_time());
        else
            this._openWindow(false);
    }

    destroy() {
        this.hud.destroy();
        if (this._hideTimer)
            GLib.source_remove(this._hideTimer);
        this.client.destroy();
        this.card.destroy();
        super.destroy();
    }
});


// Eklentinin asıl kodu. extension.js (yükleyici) bunu her etkinleştirmede taze kopyadan yükler,
// böylece kod değişince oturumu kapatıp açmak gerekmez (gnome-extensions disable/enable yeter).
export class JarvisUI {
    constructor(ext) {
        this._ext = ext;
        this.uuid = ext.uuid;
    }

    enable() {
        this._indicator = new JarvisIndicator(this);
        Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
        // Yer: sağdaki sistem menüsünün (Wi-Fi/ses/pil) hemen solu. Sonradan yüklenen eklentiler araya
        // girerse yeniden yerine taşınır.
        this._box = Main.panel._rightBox;
        this._boxSig = this._box.connect('child-added', () => this._placeIndicator());
        this._placeIndicator();
    }

    _placeIndicator() {
        const ours = this._indicator?.container;
        const qs = Main.panel.statusArea.quickSettings?.container;
        if (!ours || !qs || ours.get_parent() !== this._box || qs.get_parent() !== this._box || this._placing)
            return;
        const kids = this._box.get_children();
        const want = kids.indexOf(qs) - 1;
        if (kids.indexOf(ours) === want)
            return;
        this._placing = true;
        this._box.set_child_below_sibling(ours, qs);
        this._placing = false;
    }

    disable() {
        if (this._boxSig)
            this._box.disconnect(this._boxSig);
        this._boxSig = 0;
        this._box = null;
        this._indicator?.destroy();
        this._indicator = null;
    }

    // Jarvis çalışmıyorken menüden başlatma. (Aşama 4'te bunun yerini systemd servisi alacak.)
    startJarvis() {
        const now = GLib.get_monotonic_time();
        if (this._startedAt && now - this._startedAt < 60e6)    // art arda iki kez başlatma
            return;
        this._startedAt = now;
        const root = GLib.build_filenamev([GLib.get_home_dir(), 'jarvis']);
        const python = GLib.build_filenamev([root, '.venv', 'bin', 'python']);
        try {
            const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.NONE});
            launcher.set_cwd(root);
            // JARVIS_EXTRA_ARGS: sadece görünmez test oturumunda (ör. "--mikrofonsuz --sessiz --kuru")
            const extra = (GLib.getenv('JARVIS_EXTRA_ARGS') ?? '').split(' ').filter(Boolean);
            launcher.spawnv([python, '-m', 'jarvis', ...extra]);
        } catch (e) {
            Main.notifyError('Jarvis başlatılamadı', e.message);
        }
    }
}
