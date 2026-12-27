import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

const APP_ID = 'io.github.claude_asistan';

export default class ClaudeAsistanExtension extends Extension {
    enable() {
        this._used = 0;
        this._button = new PanelMenu.Button(0.5, 'Claude Asistan', true);
        this._ring = new St.DrawingArea({width: 18, height: 18, y_align: 2});
        this._ring.connect('repaint', area => this._draw(area));
        this._button.add_child(this._ring);
        this._button.reactive = true;
        this._click = this._button.connect('captured-event', (_a, event) => {
            // 6 = BUTTON_PRESS, 9 = TOUCH_BEGIN
            if (event.type() === 6 || event.type() === 9) {
                // 4 = Control held
                this._run(event.get_state() & 4 ? ['--pin'] : []);
                return true;
            }
            return false;
        });
        Main.panel.addToStatusArea(this.uuid, this._button);

        const dir = GLib.build_filenamev([GLib.get_user_cache_dir(), 'claude-asistan']);
        GLib.mkdir_with_parents(dir, 0o700);
        this._usage = Gio.File.new_for_path(GLib.build_filenamev([dir, 'usage']));
        this._monitor = this._usage.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._changed = this._monitor.connect('changed', () => this._read());
        this._accent = Gio.File.new_for_path(GLib.build_filenamev([dir, 'accent']));
        this._accentMonitor = this._accent.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._accentChanged = this._accentMonitor.connect('changed', () => this._read());
        this._read();

        // Wayland apps cannot place themselves, so the shell does it.
        this._created = global.display.connect('window-created', (_d, win) => this._watch(win));
        this._startup = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 10, () => {
            this._run(['--background']);
            this._startup = 0;
            return GLib.SOURCE_REMOVE;
        });
    }

    disable() {
        if (this._startup)
            GLib.source_remove(this._startup);
        this._startup = 0;
        global.display.disconnect(this._created);
        global.get_window_actors().forEach(a => a.meta_window.disconnectObject(this));
        this._monitor.disconnect(this._changed);
        this._monitor.cancel();
        this._accentMonitor.disconnect(this._accentChanged);
        this._accentMonitor.cancel();
        this._accent = this._accentMonitor = null;
        this._button.destroy();
        this._button = this._ring = this._monitor = this._usage = null;
    }

    _run(args) {
        const script = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', 'claude-asistan']);
        try {
            Gio.Subprocess.new([script, ...args], Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notifyError('Claude Asistan', e.message);
        }
    }

    _watch(win) {
        const actor = win.get_compositor_private();
        if (!actor)
            return;
        const id = actor.connect('first-frame', () => {
            actor.disconnect(id);
            if (win.get_gtk_application_id() !== APP_ID || !this._button)
                return;
            win.hide_from_window_list();
            const area = win.get_work_area_current_monitor();
            const frame = win.get_frame_rect();
            win.move_frame(true, area.x + area.width - frame.width - 8, area.y + 8);
            win.make_above();
            const sync = () => win.get_title()?.endsWith('(pinned)') ? win.stick() : win.unstick();
            win.connectObject('notify::title', sync, this);
            sync();
        });
    }

    _read() {
        try {
            const [, bytes] = this._usage.load_contents(null);
            this._used = Math.max(0, Math.min(100, Number(new TextDecoder().decode(bytes)) || 0));
        } catch {
            this._used = 0;
        }
        this._color = [0.91, 0.38, 0.17];
        try {
            const [, bytes] = this._accent.load_contents(null);
            const hex = /^#([0-9a-f]{6})$/i.exec(new TextDecoder().decode(bytes).trim());
            if (hex)
                this._color = [0, 2, 4].map(i => parseInt(hex[1].slice(i, i + 2), 16) / 255);
        } catch {
            // no palette chosen yet
        }
        this._ring.queue_repaint();
    }

    _draw(area) {
        const cr = area.get_context();
        const [w, h] = area.get_surface_size();
        const r = Math.min(w, h) / 2 - 2;
        cr.setLineWidth(2.8);
        cr.setSourceRGBA(1, 1, 1, 0.25);
        cr.arc(w / 2, h / 2, r, 0, 2 * Math.PI);
        cr.stroke();
        cr.setSourceRGBA(...this._color, 1);
        cr.arc(w / 2, h / 2, r, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * this._used / 100);
        cr.stroke();
        cr.$dispose();
    }
}
