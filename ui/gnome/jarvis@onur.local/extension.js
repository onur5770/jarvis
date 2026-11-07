// Jarvis eklentisi — YÜKLEYİCİ.
//
// GNOME, bir eklentinin JavaScript kodunu oturum boyunca önbellekte tutar; kod değişince normalde oturumu
// kapatıp açmak gerekir. Bu yükleyici asıl kodu (impl/) her etkinleştirmede içeriğine göre adlandırılmış
// taze bir klasöre kopyalayıp oradan yükler. Böylece güncelleme için şu yeterli:
//     gnome-extensions disable jarvis@onur.local && gnome-extensions enable jarvis@onur.local

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

export default class JarvisExtension extends Extension {
    enable() {
        this._gen = (this._gen ?? 0) + 1;
        const gen = this._gen;
        let entry;
        try {
            entry = this._stage();
        } catch (e) {
            console.error(`[Jarvis] kod hazırlanamadı: ${e.message}`);
            return;
        }
        import(entry).then(mod => {
            if (gen !== this._gen)          // bu arada devre dışı bırakıldıysa
                return;
            this._ui = new mod.JarvisUI(this);
            this._ui.enable();
        }).catch(e => console.error(`[Jarvis] yüklenemedi: ${e}\n${e.stack ?? ''}`));
    }

    disable() {
        this._gen = (this._gen ?? 0) + 1;
        this._ui?.disable();
        this._ui = null;
    }

    // impl/*.js → $XDG_RUNTIME_DIR/jarvis-ext/<sürüm>/ ; sürüm = dosyaların değişme zamanı + boyutu
    _stage() {
        const src = this.dir.get_child('impl');
        const files = [];
        const en = src.enumerate_children('standard::name,standard::size,time::modified', Gio.FileQueryInfoFlags.NONE, null);
        let info;
        while ((info = en.next_file(null)) !== null) {
            if (info.get_name().endsWith('.js'))
                files.push(info);
        }
        en.close(null);
        let sig = 0;
        for (const f of files) {
            const t = f.get_modification_date_time();
            sig = (sig * 31 + t.to_unix() * 1000 + Math.floor(t.get_microsecond() / 1000) + f.get_size()) % 2147483647;
        }
        const dest = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_runtime_dir(), 'jarvis-ext', `${sig}`]));
        if (!dest.query_exists(null)) {
            dest.make_directory_with_parents(null);
            for (const f of files) {
                src.get_child(f.get_name()).copy(dest.get_child(f.get_name()),
                    Gio.FileCopyFlags.OVERWRITE, null, null);
            }
        }
        return dest.get_child('main.js').get_uri();
    }
}
