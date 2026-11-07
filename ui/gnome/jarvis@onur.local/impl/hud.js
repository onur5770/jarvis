// Tam ekran HUD: yarı saydam katman, ortada büyük yüz ve son konuşma, köşelerde saat/tarih ve pil.
//
// Katman TIKLAMALARI GEÇİRİR (altındaki pencerelerle çalışmaya devam edilebilir); sadece alttaki küçük
// düğme şeridi (Durdur, onay Evet/Hayır, Kapat) tıklanabilir.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {JarvisFace} from './face.js';
import {STATE_TEXT} from './theme.js';

const ACTIVE = new Set(['listening', 'hearing', 'thinking', 'speaking', 'confirm']);

function batteryText() {
    try {
        const dir = Gio.File.new_for_path('/sys/class/power_supply');
        const en = dir.enumerate_children('standard::name', Gio.FileQueryInfoFlags.NONE, null);
        let info;
        while ((info = en.next_file(null)) !== null) {
            const name = info.get_name();
            if (!name.startsWith('BAT'))
                continue;
            const read = f => new TextDecoder().decode(dir.get_child(name).get_child(f).load_contents(null)[1]).trim();
            const cap = read('capacity');
            const status = read('status');
            return `Pil %${cap}${status === 'Charging' ? ' · şarj oluyor' : ''}`;
        }
    } catch {}
    return '';
}

export class JarvisHud {
    constructor(client) {
        this._client = client;
        this._lastJarvis = null;
        this._clockTimer = 0;

        // ---- görsel katman (tıklama geçirir)
        this.actor = new St.Widget({
            style_class: 'jarvis-hud', reactive: false, visible: false, opacity: 0,
            layout_manager: new Clutter.BinLayout(),
        });
        // Arkadaki pencereler bulanık görünsün (kilit ekranındaki gibi), yazılar okunaklı kalsın
        try {
            this.actor.add_effect(new Shell.BlurEffect({mode: Shell.BlurMode.BACKGROUND, brightness: 0.55, radius: 36}));
        } catch (e) {
            console.warn(`[Jarvis] bulanıklık yok: ${e.message}`);
        }
        const center = new St.BoxLayout({
            vertical: true, x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
            x_expand: true, y_expand: true,
            style_class: 'jarvis-hud-center',
        });
        this.face = new JarvisFace(120, {x_align: Clutter.ActorAlign.CENTER});
        center.add_child(this.face);
        this._state = this._label('jarvis-hud-state');
        center.add_child(this._state);
        this._user = this._label('jarvis-hud-user');
        center.add_child(this._user);
        this._reply = this._label('jarvis-hud-reply');
        center.add_child(this._reply);
        this.actor.add_child(center);

        const tl = new St.BoxLayout({vertical: true, style_class: 'jarvis-hud-corner',
            x_align: Clutter.ActorAlign.START, y_align: Clutter.ActorAlign.START, x_expand: true, y_expand: true});
        this._clock = new St.Label({style_class: 'jarvis-hud-clock'});
        this._date = new St.Label({style_class: 'jarvis-hud-date'});
        tl.add_child(this._clock);
        tl.add_child(this._date);
        this.actor.add_child(tl);

        const tr = new St.BoxLayout({vertical: true, style_class: 'jarvis-hud-corner',
            x_align: Clutter.ActorAlign.END, y_align: Clutter.ActorAlign.START, x_expand: true, y_expand: true});
        this._battery = new St.Label({style_class: 'jarvis-hud-date', x_align: Clutter.ActorAlign.END});
        tr.add_child(this._battery);
        this.actor.add_child(tr);

        // ---- tıklanabilir düğme şeridi (ayrı katman)
        this.bar = new St.BoxLayout({style_class: 'jarvis-hud-bar', reactive: true, visible: false, opacity: 0});
        this._confirm = new St.BoxLayout({style_class: 'jarvis-hud-confirm', visible: false});
        this._confirm.add_child(this._btn('Hayır', 'jarvis-btn', () => this._client.call('Answer', false)));
        this._confirm.add_child(this._btn('Evet', 'jarvis-btn jarvis-btn-primary', () => this._client.call('Answer', true)));
        this.bar.add_child(this._confirm);
        this._stopBtn = this._iconBtn('media-playback-stop-symbolic', () => this._client.call('Stop'));
        this.bar.add_child(this._stopBtn);
        this.bar.add_child(this._iconBtn('window-close-symbolic', () => this.hide()));

        Main.layoutManager.addChrome(this.actor, {affectsInputRegion: false, trackFullscreen: false});
        Main.layoutManager.addChrome(this.bar, {affectsInputRegion: true, trackFullscreen: false});
        this._monSig = Main.layoutManager.connect('monitors-changed', () => this._place());
    }

    _label(cls) {
        const l = new St.Label({style_class: cls, x_align: Clutter.ActorAlign.CENTER});
        l.clutter_text.line_wrap = true;
        l.clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
        l.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
        l.clutter_text.line_alignment = Pango.Alignment.CENTER;
        return l;
    }

    _btn(label, cls, fn) {
        const b = new St.Button({label, style_class: cls});
        b.connect('clicked', fn);
        return b;
    }

    _iconBtn(icon, fn) {
        const b = new St.Button({style_class: 'jarvis-hud-icon-btn', child: new St.Icon({icon_name: icon, icon_size: 16})});
        b.connect('clicked', fn);
        return b;
    }

    _place() {
        const m = Main.layoutManager.primaryMonitor;
        if (!m)
            return;
        this.actor.set_position(m.x, m.y);
        this.actor.set_size(m.width, m.height);
        const [, w] = this.bar.get_preferred_width(-1);
        const [, h] = this.bar.get_preferred_height(-1);
        this.bar.set_position(m.x + Math.round((m.width - w) / 2), m.y + m.height - h - 48);
        const textW = Math.min(1000, m.width - 160);
        for (const l of [this._state, this._user, this._reply])
            l.set_width(textW);
    }

    _tick() {
        const now = GLib.DateTime.new_now_local();
        this._clock.text = now.format('%H:%M');
        this._date.text = now.format('%-d %B %A');
        this._battery.text = batteryText();
    }

    get shown() {
        return this.actor.visible && this._target !== false;
    }

    show() {
        this._target = true;
        this._tick();
        if (!this._clockTimer)
            this._clockTimer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 20, () => (this._tick(), GLib.SOURCE_CONTINUE));
        this.sync();
        this._place();
        for (const a of [this.actor, this.bar]) {
            if (!a.visible) {
                a.opacity = 0;
                a.show();
            }
            a.ease({opacity: 255, duration: 220, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
        }
    }

    hide() {
        this._target = false;
        if (this._clockTimer) {
            GLib.source_remove(this._clockTimer);
            this._clockTimer = 0;
        }
        for (const a of [this.actor, this.bar]) {
            a.ease({
                opacity: 0, duration: 200, mode: Clutter.AnimationMode.EASE_IN_QUAD,
                onComplete: () => {
                    if (this._target === false)
                        a.hide();
                },
            });
        }
    }

    sync() {
        const st = this._client.state;
        this.face.state = st;
        this._state.text = (STATE_TEXT[st] ?? '').toLocaleUpperCase('tr-TR');
        const q = this._client.pending;
        this._confirm.visible = st === 'confirm' && !!q;
        this._stopBtn.visible = ACTIVE.has(st);
        if (this._confirm.visible)
            this._reply.text = q;
        if (this.actor.visible)
            this._place();
    }

    addMessage(role, text) {
        if (role === 'user') {
            this._user.text = text;
            this._reply.text = '';
        } else if (role === 'more') {
            this._reply.text = `${this._reply.text} ${text}`.trim();
        } else if (role === 'jarvis' || role === 'confirm') {
            this._reply.text = text;
        }
    }

    setLevel(v) {
        this.face.setLevel(v);
    }

    destroy() {
        if (this._clockTimer)
            GLib.source_remove(this._clockTimer);
        Main.layoutManager.disconnect(this._monSig);
        this.actor.destroy();
        this.bar.destroy();
    }
}
