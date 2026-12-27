import Cairo from 'cairo';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

const APP_ID = 'io.github.claude_assistant';

export default class ClaudeAssistantExtension extends Extension {
    enable() {
        this._used = 0;
        this._unrolls = new Set();
        this._button = new PanelMenu.Button(0.5, 'Claude Assistant', true);
        this._ring = new St.DrawingArea({width: 18, height: 18, y_align: 2});
        this._ring.connect('repaint', area => this._draw(area));
        this._button.add_child(this._ring);
        this._button.reactive = true;
        this._click = this._button.connect('captured-event', (_a, event) => {
            // 6 = BUTTON_PRESS, 9 = TOUCH_BEGIN
            if (event.type() === 6 || event.type() === 9) {
                this._run([]);
                return true;
            }
            return false;
        });
        Main.panel.addToStatusArea(this.uuid, this._button);
        // hovering the ring shows the usage as a number
        this._tip = new St.Label({style_class: 'dash-label', visible: false});
        Main.layoutManager.uiGroup.add_child(this._tip);
        this._button.connect('notify::hover', () => this._showTip());

        const dir = GLib.build_filenamev([GLib.get_user_cache_dir(), 'claude-assistant']);
        GLib.mkdir_with_parents(dir, 0o700);
        this._usage = Gio.File.new_for_path(GLib.build_filenamev([dir, 'usage']));
        this._monitor = this._usage.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._changed = this._monitor.connect('changed', () => this._read());
        this._accent = Gio.File.new_for_path(GLib.build_filenamev([dir, 'accent']));
        this._accentMonitor = this._accent.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._accentChanged = this._accentMonitor.connect('changed', () => this._read());
        this._glow = 0;
        this._done = Gio.File.new_for_path(GLib.build_filenamev([dir, 'done']));
        this._doneMonitor = this._done.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._doneChanged = this._doneMonitor.connect('changed', () => this._flash());
        this._read();

        // Wayland apps cannot place themselves, so the shell does it.
        this._mapped = global.window_manager.connect('map', (_wm, actor) => this._place(actor));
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
        global.window_manager.disconnect(this._mapped);
        this._monitor.disconnect(this._changed);
        this._monitor.cancel();
        this._accentMonitor.disconnect(this._accentChanged);
        this._accentMonitor.cancel();
        this._accent = this._accentMonitor = null;
        this._doneMonitor.disconnect(this._doneChanged);
        this._doneMonitor.cancel();
        this._pulse?.stop();
        this._unrolls.forEach(timeline => timeline.stop());
        this._done = this._doneMonitor = this._pulse = null;
        this._button.destroy();
        this._tip.destroy();
        this._tip = null;
        this._button = this._ring = this._monitor = this._usage = null;
    }

    _showTip() {
        if (!this._button.hover) {
            this._tip.hide();
            return;
        }
        this._tip.text = `${Math.round(this._used)}%${this._resetTime()}`;
        this._tip.show();
        const [x, y] = this._button.get_transformed_position();
        const monitor = Main.layoutManager.primaryMonitor;
        const left = x + (this._button.width - this._tip.width) / 2;
        const max = monitor.x + monitor.width - this._tip.width - 4;
        this._tip.set_position(Math.round(Math.min(left, max)), Math.round(y + this._button.height + 4));
        Main.layoutManager.uiGroup.set_child_above_sibling(this._tip, null);
    }

    // " · 18:00", when the 5-hour limit renews; empty if unknown or past
    _resetTime() {
        try {
            const path = GLib.build_filenamev([GLib.get_user_cache_dir(), 'claude-assistant', 'resets']);
            const [, bytes] = Gio.File.new_for_path(path).load_contents(null);
            const at = Date.parse(new TextDecoder().decode(bytes));
            if (at > Date.now())
                return ` · ${GLib.DateTime.new_from_unix_local(Math.round(at / 1000)).format('%H:%M')}`;
        } catch {
            // not written yet
        }
        return '';
    }

    // A light inside the ring swells twice when an answer arrives.
    _flash() {
        if (this._pulse)
            return;
        const pulse = new Clutter.Timeline({actor: this._ring, duration: 1800});
        pulse.connect('new-frame', () => {
            this._glow = Math.abs(Math.sin(2 * Math.PI * pulse.get_progress()));
            this._ring.queue_repaint();
        });
        pulse.connect('completed', () => {
            this._glow = 0;
            this._pulse = null;
            this._ring.queue_repaint();
        });
        this._pulse = pulse;
        pulse.start();
    }

    _run(args) {
        // the packaged extension carries the app; install.sh puts a launcher in ~/.local/bin
        const own = GLib.build_filenamev([this.path, 'app.py']);
        const script = GLib.file_test(own, GLib.FileTest.EXISTS)
            ? ['/usr/bin/python3', own]
            : [GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', 'claude-assistant'])];
        try {
            Gio.Subprocess.new([...script, ...args], Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notifyError('Claude Assistant', e.message);
        }
    }

    // Runs after the shell's own map handler and before the first paint.
    _place(actor) {
        const win = actor.meta_window;
        if (win.get_gtk_application_id() !== APP_ID)
            return;
        // drop the shell's zoom; the popup unrolls from the top bar instead
        actor.remove_all_transitions();
        win.hide_from_window_list?.(); // newer shells only
        const area = win.get_work_area_current_monitor();
        const frame = win.get_frame_rect();
        win.move_frame(true, area.x + area.width - frame.width - 8, area.y + 8);
        win.make_above();
        if (St.Settings.get().enable_animations)
            this._unroll(actor);
    }

    _unroll(actor) {
        const timeline = new Clutter.Timeline({actor, duration: 280});
        timeline.set_progress_mode(Clutter.AnimationMode.EASE_OUT_CUBIC);
        const step = progress => {
            actor.set_clip(0, 0, actor.width, actor.height * progress);
            actor.translation_y = -16 * (1 - progress);
        };
        timeline.connect('new-frame', () => step(timeline.get_progress()));
        // an unreferenced timeline can be garbage collected midway, leaving the popup clipped
        this._unrolls.add(timeline);
        timeline.connect('stopped', () => {
            this._unrolls.delete(timeline);
            actor.remove_clip();
            actor.translation_y = 0;
        });
        step(0);
        timeline.start();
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
        if (this._tip.visible)
            this._showTip();
    }

    _draw(area) {
        const cr = area.get_context();
        const [w, h] = area.get_surface_size();
        const r = Math.min(w, h) / 2 - 2;
        if (this._glow > 0) {
            const light = new Cairo.RadialGradient(w / 2, h / 2, 0, w / 2, h / 2, r);
            light.addColorStopRGBA(0, 1, 1, 1, this._glow);
            light.addColorStopRGBA(0.4, ...this._color, this._glow);
            light.addColorStopRGBA(1, ...this._color, 0);
            cr.setSource(light);
            cr.arc(w / 2, h / 2, r, 0, 2 * Math.PI);
            cr.fill();
        }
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
