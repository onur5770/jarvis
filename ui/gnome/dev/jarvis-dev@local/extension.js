// Yalnızca test-headless.sh'in açtığı görünmez GNOME oturumunda yüklenir (gerçek oturumda YOK).
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
export default class Dev extends Extension {
    enable() {
        Main.messageTray.bannerBlocked = true;     // "güvensiz kip" bildirimi ekran görüntülerini kapatmasın
        global.context.unsafe_mode = true;
    }
    disable() { global.context.unsafe_mode = false; }
}
