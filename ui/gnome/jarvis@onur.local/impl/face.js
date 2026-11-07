// Jarvis'in yüzü: üst çubukta küçük, panelde büyük. Aynı çizim, iki boy.
//
// Durumlar: off (Jarvis çalışmıyor), loading, sleep (gözler kapalı), listening (gözler açık),
// hearing (ağız mikrofon sesine göre açılır), thinking (gözler gezinir), speaking (ağız konuşur),
// confirm (amber renk, ağız "o": onay bekliyor).

import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import {THEME, STATE_STYLE} from './theme.js';

const W = 22, H = 16;                    // tasarım ızgarası
const EYE_Y = 5.8, EYE_L = 6.6, EYE_R = 15.4, EYE_RAD = 2.4;
const MOUTH_Y = 12.0, MOUTH_X = 11;
const ANIMATED = new Set(['loading', 'listening', 'hearing', 'thinking', 'speaking', 'confirm']);

export const JarvisFace = GObject.registerClass(
class JarvisFace extends St.DrawingArea {
    _init(size = 16, params = {}) {
        super._init({
            style: `width: ${Math.round(size * W / H)}px; height: ${size}px;`,
            y_align: 2,   // Clutter.ActorAlign.CENTER
            ...params,
        });
        this._state = 'off';
        this._level = 0;
        this._levelTarget = 0;
        this._t0 = GLib.get_monotonic_time();
        this._timer = 0;
        this.connect('destroy', () => this._stopTimer());
    }

    set state(s) {
        if (s === this._state)
            return;
        this._state = s;
        if (ANIMATED.has(s))
            this._startTimer();
        else
            this._stopTimer();
        this.queue_repaint();
    }

    get state() {
        return this._state;
    }

    setLevel(v) {
        this._levelTarget = Math.max(0, Math.min(1, v));
    }

    _startTimer() {
        if (this._timer)
            return;
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 33, () => {
            this._level += (this._levelTarget - this._level) * 0.35;
            this._levelTarget *= 0.92;     // sinyal gelmezse yavaşça kapanır
            this.queue_repaint();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _stopTimer() {
        if (this._timer) {
            GLib.source_remove(this._timer);
            this._timer = 0;
        }
        this._level = this._levelTarget = 0;
    }

    vfunc_repaint() {
        const cr = this.get_context();
        const [w, h] = this.get_surface_size();
        const s = Math.min(w / W, h / H);
        cr.translate((w - W * s) / 2, (h - H * s) / 2);
        cr.scale(s, s);

        const st = STATE_STYLE[this._state] ?? STATE_STYLE.off;
        const [r, g, b] = THEME[st.color];
        const t = (GLib.get_monotonic_time() - this._t0) / 1e6;
        let alpha = st.alpha;
        if (this._state === 'loading')
            alpha *= 0.55 + 0.45 * Math.abs(Math.sin(t * 2.4));
        cr.setSourceRGBA(r, g, b, alpha);
        cr.setLineWidth(THEME.lineWidth);
        cr.setLineCap(1);    // ROUND
        cr.setLineJoin(1);

        this._eyes(cr, t);
        this._mouth(cr, t);
        cr.$dispose();
    }

    _eyes(cr, t) {
        const s = this._state;
        if (s === 'off') {
            for (const x of [EYE_L, EYE_R]) {
                cr.moveTo(x - 2.0, EYE_Y);
                cr.lineTo(x + 2.0, EYE_Y);
            }
            cr.stroke();
            return;
        }
        if (s === 'sleep') {        // kapalı gözler ‿ ‿
            for (const x of [EYE_L, EYE_R]) {
                cr.newSubPath();
                cr.arc(x, EYE_Y - 1.2, EYE_RAD, 0.18 * Math.PI, 0.82 * Math.PI);
            }
            cr.stroke();
            return;
        }
        let dx = 0, dy = 0, squash = 1;
        if (s === 'thinking') {
            dx = 1.1 * Math.sin(t * 2.2);
            dy = -0.7;
        }
        // ara sıra göz kırpma (dinlerken canlı dursun)
        if ((s === 'listening' || s === 'hearing') && (t % 4.2) < 0.13)
            squash = 0.15;
        for (const x of [EYE_L, EYE_R]) {
            cr.save();
            cr.translate(x + dx, EYE_Y + dy);
            cr.scale(1, squash);
            cr.arc(0, 0, EYE_RAD, 0, 2 * Math.PI);
            cr.restore();
            cr.fill();
        }
    }

    _mouth(cr, t) {
        const s = this._state;
        if (s === 'off' || s === 'sleep' || s === 'loading') {
            cr.moveTo(MOUTH_X - 2.2, MOUTH_Y);
            cr.lineTo(MOUTH_X + 2.2, MOUTH_Y);
            cr.stroke();
            return;
        }
        if (s === 'confirm') {
            cr.arc(MOUTH_X, MOUTH_Y, 1.6, 0, 2 * Math.PI);
            cr.stroke();
            return;
        }
        let open = 0;
        if (s === 'hearing')
            open = 0.4 + this._level * 3.6;
        else if (s === 'speaking')
            open = 0.6 + 2.6 * Math.abs(Math.sin(t * 9)) * (0.6 + 0.4 * Math.sin(t * 3.7));
        if (s === 'thinking') {     // ağızda sırayla yanan üç nokta
            for (let i = 0; i < 3; i++) {
                const on = Math.floor(t * 3) % 3 === i;
                cr.arc(MOUTH_X - 3.0 + i * 3.0, MOUTH_Y, on ? 1.15 : 0.75, 0, 2 * Math.PI);
                cr.fill();
            }
            return;
        }
        if (open < 0.5) {           // dinlerken hafif gülümseme
            cr.arc(MOUTH_X, MOUTH_Y - 4.2, 4.6, 0.30 * Math.PI, 0.70 * Math.PI);
            cr.stroke();
            return;
        }
        // açık ağız: yuvarlatılmış dikdörtgen
        const mw = 6.4, mh = Math.min(open, 4.2), x = MOUTH_X - mw / 2, y = MOUTH_Y - mh / 2, rad = Math.min(mh / 2, 1.4);
        cr.newSubPath();
        cr.arc(x + mw - rad, y + rad, rad, -Math.PI / 2, 0);
        cr.arc(x + mw - rad, y + mh - rad, rad, 0, Math.PI / 2);
        cr.arc(x + rad, y + mh - rad, rad, Math.PI / 2, Math.PI);
        cr.arc(x + rad, y + rad, rad, Math.PI, 1.5 * Math.PI);
        cr.closePath();
        cr.fill();
    }
});
