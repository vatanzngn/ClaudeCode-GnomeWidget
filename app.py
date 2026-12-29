#!/usr/bin/python3
"""Claude Assistant: a small top-bar popup around Claude Code."""
import array, base64, json, math, os, re, shutil, subprocess, sys, threading, time, uuid
import gi
gi.require_version('Gdk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk', '4.0')
gi.require_version('Graphene', '1.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Graphene, Gtk, WebKit

APP_ID = 'io.github.claude_assistant'
HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')
WORK = f'{HOME}/.local/share/claude-assistant'
CONF = f'{HOME}/.config/claude-assistant'
CACHE = f'{HOME}/.cache/claude-assistant'
CLAUDE = shutil.which('claude') or f'{HOME}/.local/bin/claude'
PROMPT = """You are the assistant of this computer, shown in a small popup under the GNOME top bar. The user usually speaks by voice dictation, so expect transcription errors; ask when a request is ambiguous. Reply in the user's language, short, in plain text without markdown, except **bold** for the important parts.
Diagnose with read-only commands first. Explain any change or install before making it. If ~/.claude/osconfig.md exists, read it first, follow it, and log the change there. Run each root command as a single plain `pkexec ...` call, after saying what it does."""
# the first one installed shows the folder trust question
TERMINALS = (('ptyxis', '--new-window', '--'), ('kgx', '--'), ('gnome-terminal', '--'), ('xdg-terminal-exec',),
             ('konsole', '-e'), ('xterm', '-e'))
# "we'll continue" saves a conversation; "continue" in an empty one picks it up
SAVE_MARK = '<save-conversation/>'
SAVE_PROMPT = f"""
If the user says they will continue this conversation later ("we'll continue", "devam edeceğiz"), answer briefly and put {SAVE_MARK} at the very end of your reply. The app hides it and saves the conversation; "continue" in a new conversation brings it back."""
CONTINUE_WORDS = {'continue', '/continue', 'devam', 'devam et', 'devam edelim'}
SHELL_CHARS = set(';&|<>`$()\n\\')
MEDIA_KEYS = 'org.gnome.settings-daemon.plugins.media-keys'
# action -> (argument the shortcut runs, name shown in GNOME Settings)
KEYS = {'toggle': ('--toggle', 'Claude Assistant: open or hide'),
        'text': ('--text', 'Claude Assistant: open for typing')}


def shortcut(action):
    path = f'/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/claude-assistant-{action}/'
    return path, Gio.Settings.new_with_path(f'{MEDIA_KEYS}.custom-keybinding', path)


def get_keys():
    paths = Gio.Settings.new(MEDIA_KEYS).get_strv('custom-keybindings')
    out = {}
    for action in KEYS:
        path, item = shortcut(action)
        out[action] = item.get_string('binding') if path in paths else ''
    return out


def set_key(action, binding):
    """Shortcuts live in GNOME's own custom shortcuts; an empty binding removes one."""
    top = Gio.Settings.new(MEDIA_KEYS)
    path, item = shortcut(action)
    paths = [p for p in top.get_strv('custom-keybindings') if p != path]
    if binding:
        arg, name = KEYS[action]
        item.set_string('name', name)
        item.set_string('command', f"/usr/bin/python3 {GLib.shell_quote(f'{HERE}/app.py')} {arg}")
        item.set_string('binding', binding)
        paths.append(path)
    else:
        for key in ('name', 'command', 'binding'):
            item.reset(key)
    top.set_strv('custom-keybindings', paths)
    Gio.Settings.sync()


def auto_allowed(tool, data):
    """Opt-in: a single plain pkexec command is gated by the system password dialog itself."""
    if not os.path.exists(f'{CONF}/auto-pkexec'):
        return False
    cmd = data.get('command', '') if tool == 'Bash' else ''
    return cmd.startswith('pkexec ') and not SHELL_CHARS & set(cmd)


def setup_problem():
    """Why Claude Code cannot be used yet, or '' when it is ready."""
    if not os.access(CLAUDE, os.X_OK):
        return 'Claude Code is not installed.'
    try:
        out = subprocess.run([CLAUDE, 'auth', 'status'], capture_output=True, text=True, timeout=20).stdout
        if json.loads(out).get('loggedIn') is False:
            return 'Claude Code is not logged in. Run "claude" in a terminal and log in first.'
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass  # unknown: let Claude Code report its own error
    return ''


def first_run():
    """Default settings, for installs that did not go through install.sh."""
    os.makedirs(CONF, exist_ok=True)
    lang = re.split('[_.]', os.environ.get('LANG', ''))[0]
    if not lang.isalpha() or lang in ('C', 'POSIX'):
        lang = 'en'
    for name, text in (('voice.json', json.dumps({'language': lang, 'prefersReducedMotion': True,
                                                  'voice': {'enabled': True, 'mode': 'tap'}})), ('prompt.md', PROMPT)):
        if not os.path.exists(f'{CONF}/{name}'):
            with open(f'{CONF}/{name}', 'w') as f:
                f.write(text + '\n')


def saved_session():
    """The conversation put aside for later, while Claude Code still has its transcript."""
    try:
        with open(f'{CONF}/continue') as f:
            session = f.read().strip()
    except OSError:
        return None
    projects = f'{HOME}/.claude/projects'
    found = session and os.path.isdir(projects) and any(
        os.path.exists(f'{projects}/{d}/{session}.jsonl') for d in os.listdir(projects))
    return session if found else None


def image_url(data):
    """Any picture as a data URL the API accepts: at most 2000px a side and a few MB."""
    loader = GdkPixbuf.PixbufLoader()
    loader.write(data)
    loader.close()
    pix = loader.get_pixbuf().apply_embedded_orientation()
    scale = 2000 / max(pix.get_width(), pix.get_height())
    if scale < 1:
        pix = pix.scale_simple(max(1, round(pix.get_width() * scale)), max(1, round(pix.get_height() * scale)),
                               GdkPixbuf.InterpType.BILINEAR)
    kind, out = 'png', pix.save_to_bufferv('png', [], [])[1]
    if len(out) > 3_500_000:
        kind, out = 'jpeg', pix.save_to_bufferv('jpeg', ['quality'], ['90'])[1]
    return f'data:image/{kind};base64,{base64.b64encode(out).decode()}'


def tagged(text, source, dictated):
    """With ~/.claude/English.md present, say how the message was entered (for language feedback)."""
    if not (text and source) or text.startswith('/') or not os.path.exists(f'{HOME}/.claude/English.md'):
        return text
    heard = f'; dictated: {json.dumps(dictated, ensure_ascii=False)}' if source == 'mixed' else ''
    return f'[input: {source}{heard}]\n{text}'


DEFAULT_PICK = ('sonnet', 'high')  # model and effort of a new conversation


class Chat:
    """One tab: one long-lived `claude -p` process speaking stream-json."""

    def __init__(self, app, tab, session=None):
        self.app, self.tab, self.pending = app, tab, {}
        self.session = session
        self.closed = self.stopped = False
        with open(f'{CONF}/prompt.md') as f:
            prompt = f.read()
        model, effort = app.picks.get(tab, DEFAULT_PICK)
        self.p = subprocess.Popen(
            [CLAUDE, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose',
             '--permission-mode', 'auto', '--permission-prompt-tool', 'stdio', '--model', model, '--effort', effort,
             '--append-system-prompt', prompt + SAVE_PROMPT, '--strict-mcp-config', *(['--resume', session] if session else [])],
            cwd=WORK, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        threading.Thread(target=self.read, daemon=True).start()

    def write(self, obj):
        try:
            self.p.stdin.write(json.dumps(obj) + '\n')
            self.p.stdin.flush()
        except (BrokenPipeError, ValueError):
            self.app.ui(type='error', tab=self.tab, text='Claude stopped. Send again to restart.')

    def control(self, **request):
        self.write({'type': 'control_request', 'request_id': str(uuid.uuid4()), 'request': request})

    def idle(self):
        """Nothing running or waiting, so the process can be ended and resumed later."""
        if not self.session or self.pending or self.tab in self.app.busy:
            return False
        try:  # a background command would die with the process
            tasks = f'/proc/{self.p.pid}/task'
            return not any(open(f'{tasks}/{t}/children').read().strip() for t in os.listdir(tasks))
        except OSError:
            return False

    def stop(self):
        """Interrupt the running turn; the process and the conversation stay."""
        self.stopped = True
        for rid in list(self.pending):
            self.answer(rid, False)
        self.control(subtype='interrupt')

    def send(self, text, images=()):
        content = text
        if images:
            content = []
            for url in images:
                head, data = url.split(',', 1)
                source = {'type': 'base64', 'media_type': head[5:].split(';')[0], 'data': data}
                content.append({'type': 'image', 'source': source})
            if text:
                content.append({'type': 'text', 'text': text})
        self.write({'type': 'user', 'message': {'role': 'user', 'content': content}})

    def answer(self, rid, allow):
        data = self.pending.pop(rid, None)
        if data is None:
            return
        reply = {'behavior': 'allow', 'updatedInput': data} if allow else {'behavior': 'deny', 'message': 'The user denied this.'}
        self.write({'type': 'control_response', 'response': {'subtype': 'success', 'request_id': rid, 'response': reply}})

    def read(self):
        for line in self.p.stdout:
            try:
                GLib.idle_add(self.handle, json.loads(line))
            except json.JSONDecodeError:
                pass
        self.p.wait()
        GLib.idle_add(self.ended)

    def ended(self):
        if not self.closed and self.tab in self.app.busy:
            self.app.busy.discard(self.tab)
            self.app.ui(type='idle', tab=self.tab)
            self.app.ui(type='error', tab=self.tab, text=setup_problem() or 'Claude stopped. Send again to restart.')
        return False

    def handle(self, m):
        if self.closed:
            return False
        self.session = m.get('session_id') or self.session
        kind = m.get('type')
        if kind == 'assistant' and not m.get('parent_tool_use_id'):
            for block in m['message']['content']:
                if block['type'] == 'text' and block['text'].strip():
                    text = block['text'].strip()
                    save = text.endswith(SAVE_MARK) and self.session
                    text = text.removesuffix(SAVE_MARK).strip()
                    if text:
                        self.app.ui(type='ai', tab=self.tab, text=text)
                    if save:
                        with open(f'{CONF}/continue', 'w') as f:
                            f.write(self.session)
                        self.app.ui(type='step', tab=self.tab, text='Saved. Say "continue" in a new conversation.')
                elif block['type'] == 'tool_use':
                    what = block['input'].get('description') or block['name']
                    self.app.ui(type='step', tab=self.tab, text=what)
        elif kind == 'control_request' and m['request'].get('subtype') == 'can_use_tool':
            req, rid = m['request'], m['request_id']
            self.pending[rid] = req['input']
            if auto_allowed(req['tool_name'], req['input']):
                self.app.ui(type='step', tab=self.tab, text=req['input']['command'])
                self.answer(rid, True)
            else:
                detail = req['input'].get('command') or json.dumps(req['input'], indent=1, ensure_ascii=False)
                self.app.ui(type='ask', tab=self.tab, id=rid, tool=req['tool_name'], text=detail)
                self.app.present()
        elif kind == 'control_response':
            limits = (m['response'].get('response') or {}).get('rate_limits')
            if limits:
                self.app.save_usage(limits)
        elif kind == 'result':
            self.app.busy.discard(self.tab)
            self.app.ui(type='idle', tab=self.tab)
            stopped, self.stopped = self.stopped, False
            if stopped:
                self.app.ui(type='step', tab=self.tab, text='Stopped')
            elif m.get('is_error'):
                self.app.ui(type='error', tab=self.tab, text=str(m.get('result')))
            if not stopped:
                self.app.chime()
                with open(f'{CACHE}/done', 'w') as f:  # the top bar ring glows
                    f.write(str(time.time()))
            self.control(subtype='get_usage')
        return False


def media_playing():
    """True while any player (browser, Spotify, ...) reports over MPRIS that it is playing."""
    def call(name, path, interface, method, args):
        return Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            name, path, interface, method, args, None, Gio.DBusCallFlags.NONE, 200, None).unpack()[0]
    try:
        names = call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'ListNames', None)
    except GLib.Error:
        return False
    for name in names:
        if not name.startswith('org.mpris.MediaPlayer2.'):
            continue
        try:
            if call(name, '/org/mpris/MediaPlayer2', 'org.freedesktop.DBus.Properties', 'Get',
                    GLib.Variant('(ss)', ('org.mpris.MediaPlayer2.Player', 'PlaybackStatus'))) == 'Playing':
                return True
        except GLib.Error:  # a player that is closing or hung
            pass
    return False


class Voice:
    """Ears: a hidden Claude Code in tmux, used only for its /voice dictation.

    All tools are disabled there, and the transcript is read off the screen and
    then cancelled, so nothing is ever submitted to that session.
    """

    def __init__(self, app):
        self.done = 0.0  # when Alt asked to send
        self.app, self.on = app, False
        self.hold = False  # "Enter only": record on through pauses
        threading.Thread(target=self.loop, daemon=True).start()
        threading.Thread(target=self.meter, daemon=True).start()

    def tmux(self, *args):
        return subprocess.run(['tmux', '-L', 'claude-assistant', '-f', '/dev/null', *args], capture_output=True, text=True).stdout

    def screen(self):
        return self.tmux('capture-pane', '-p', '-J', '-t', 'v')

    def start(self):
        if self.tmux('list-sessions'):
            return
        self.tmux('new-session', '-d', '-s', 'v', '-x', '200', '-y', '50', '-c', WORK,
                  CLAUDE, '--settings', f'{CONF}/voice.json', '--permission-mode', 'default', '--tools', '', '--strict-mcp-config')

    def stop(self):
        self.tmux('kill-server')

    @staticmethod
    def transcript(screen):
        lines = screen.splitlines()
        starts = [i for i, line in enumerate(lines) if line.startswith('❯')]
        if not starts:
            return ''
        out = []
        for line in lines[starts[-1]:]:
            if line.startswith('─'):
                break
            out.append(line.lstrip('❯').strip())
        # drop the level-meter cursor (block characters) shown while recording
        out = [''.join(c for c in x if not ('\u2500' <= c <= '\u25ff' or '\u2800' <= c <= '\u28ff' or '\U0001fb00' <= c <= '\U0001fbff')).strip() for x in out]
        text = ' '.join(x for x in out if x)
        return '' if text.startswith('Try "') else text

    def clear(self):
        """End the recording and empty the input: Space only records on an empty prompt."""
        for _ in range(30):
            screen = self.screen()
            if 'REC' in screen or 'listening' in screen:
                self.tmux('send-keys', '-t', 'v', 'Escape')
            elif self.transcript(screen):
                self.tmux('send-keys', '-t', 'v', 'C-u')
            else:
                return
            time.sleep(0.1)

    def status(self, text):
        GLib.idle_add(lambda: self.app.ui(type='voice', text=text) and False)

    def submit(self):
        self.done = 0.0
        GLib.idle_add(lambda: self.app.ui(type='submit') and False)

    def loop(self):
        last, since, asked, started, told = '', 0.0, False, 0.0, ''
        ready, checked, problem = False, 0.0, ''
        was = False
        while True:
            time.sleep(0.25)
            if not self.on:
                if last or started:
                    self.clear()
                    last, started = '', 0.0
                told, was = '', False
                continue
            if not ready:
                if time.time() - checked > 5:
                    problem, checked = setup_problem(), time.time()
                    ready = not problem
                if problem:
                    if problem != told:
                        told = problem
                        self.status(problem)
                    continue
            self.start()
            screen = self.screen()
            recording = 'REC' in screen or 'listening' in screen
            if was and not recording:
                # Claude stopped by itself (60 s without words, or 10 min): keep the words, record again
                text = self.transcript(screen) if last else ''
                if text:
                    GLib.idle_add(lambda t=text: self.app.ui(type='heard', text=t) and False)
                    self.clear()
                    screen = self.screen()
                last, started = '', 0.0
            was = recording
            if self.done and not recording:
                self.submit()
            state = ''
            if 'Trust this folder' in screen:
                state = 'Approve the folder once in the terminal that opened.'
                if not asked:
                    asked = True
                    term = next((t for t in TERMINALS if shutil.which(t[0])), None)
                    if term:
                        subprocess.Popen([*term, 'tmux', '-L', 'claude-assistant', 'attach'])
                if not any(shutil.which(t[0]) for t in TERMINALS):
                    state = 'No terminal found. Run: tmux -L claude-assistant attach'
            elif '❯' not in screen:
                state = 'Starting voice…'
            elif 'REC' not in screen and 'listening' not in screen:
                if time.time() - started > 3:
                    if started:
                        state = 'Voice did not start: ' + ' '.join(screen.split())[-160:]
                        self.tmux('send-keys', '-t', 'v', 'Escape')
                        time.sleep(0.3)
                    self.tmux('send-keys', '-t', 'v', 'Space')
                    started = time.time()
            else:
                text = self.transcript(screen)
                if text != last:
                    last, since = text, time.time()
                    GLib.idle_add(lambda t=text: self.app.ui(type='partial', text=t) and False)
                # after Alt, wait a moment for the last words to arrive
                elif (time.time() - max(since, self.done) > 0.5 if self.done
                      else text and not self.hold and time.time() - since > 2.0):
                    if text:
                        GLib.idle_add(lambda t=text: self.app.ui(type='heard', text=t) and False)
                        self.clear()
                        last, started, was = '', 0.0, False
                    self.submit()
            if state != told:
                told = state
                self.status(state)

    def meter(self):
        """Loudness for the mic button colour; audio is measured and discarded."""
        rec = None
        while True:
            if not self.on:
                if rec:
                    rec.kill()
                    rec.wait()
                    rec = None
                time.sleep(0.2)
                continue
            if rec is None:
                rec = subprocess.Popen(['pw-record', '--raw', '--rate', '16000', '--channels', '1', '--format', 's16', '-'],
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            chunk = rec.stdout.read(2400)
            if len(chunk) < 2:
                rec.kill()
                rec.wait()
                rec = None
                time.sleep(1)
                continue
            a = array.array('h', chunk[:len(chunk) // 2 * 2])
            level = min(1.0, math.sqrt(sum(x * x for x in a) / len(a)) / 5000)
            GLib.idle_add(lambda v=level: self.app.ui(type='level', v=round(v, 3)) and False)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = self.web = self.voice = None
        self.sound = ''  # own answer chime; empty means done.wav
        self.picking = False  # the file dialog is open
        self.volume = 100  # answer chime, percent; 0 is silent
        self.chats, self.tab, self.ready = {}, 0, False
        self.sessions, self.hidden_at = {}, time.time()  # conversations put to sleep
        self.picks = {}  # tab: (model, effort)
        self.limits = {}  # plan usage, shown in the settings
        self.busy, self.blurred = set(), 0.0
        self.resizing = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        for d in (WORK, CACHE):
            os.makedirs(d, exist_ok=True)
        first_run()
        css = Gtk.CssProvider()
        # not fully transparent: GTK never sends an empty first frame, so the popup would stay invisible
        css.load_from_string('window.assistant { background: rgba(0, 0, 0, 0.01); box-shadow: none; }')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.win = Gtk.Window(application=self, decorated=False, title='Claude Assistant')
        self.win.add_css_class('assistant')
        self.win.set_default_size(*self.load_size())
        manager = WebKit.UserContentManager()
        manager.register_script_message_handler('app', None)
        manager.connect('script-message-received::app', self.on_message)
        self.web = WebKit.WebView(user_content_manager=manager)
        transparent = Gdk.RGBA()
        transparent.parse('rgba(0,0,0,0)')
        self.web.set_background_color(transparent)
        self.web.load_uri(GLib.filename_to_uri(f'{HERE}/ui.html'))
        self.web.set_size_request(340, 360)
        overlay = Gtk.Overlay(child=self.web)
        overlay.add_overlay(self.grip())
        self.win.set_child(overlay)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.on_key)
        self.win.add_controller(keys)
        for side in ('width', 'height'):
            self.win.connect(f'notify::default-{side}', self.save_size)
        self.win.connect('close-request', lambda *_: self.hide() or True)
        self.win.connect('notify::is-active', self.on_active)
        self.voice = Voice(self)
        self.hold()
        GLib.timeout_add_seconds(300, self.refresh_usage)
        self.playing = False
        GLib.timeout_add_seconds(1, self.watch_media)
        GLib.timeout_add_seconds(60, self.nap)

    def on_key(self, _controller, keyval, _code, state):
        """Ctrl+V with a picture or picture files attaches them; text pastes as usual."""
        if not state & Gdk.ModifierType.CONTROL_MASK or Gdk.keyval_to_lower(keyval) != Gdk.KEY_v:
            return False
        clipboard, tab = self.win.get_clipboard(), self.tab
        formats = clipboard.get_formats()
        if formats.contain_gtype(Gdk.FileList):
            clipboard.read_value_async(Gdk.FileList, GLib.PRIORITY_DEFAULT, None, self.pasted_files, tab)
        elif formats.contain_gtype(Gdk.Texture) and not any(
                m.startswith('text/plain') for m in formats.get_mime_types() or []):
            clipboard.read_texture_async(None, self.pasted_texture, tab)
        else:
            return False
        return True

    def attach(self, tab, data):
        self.ui(type='image', tab=tab, url=image_url(data))

    def pasted_texture(self, clipboard, result, tab):
        try:
            self.attach(tab, clipboard.read_texture_finish(result).save_to_png_bytes().get_data())
        except GLib.Error as e:
            self.ui(type='error', tab=tab, text=f'Could not paste the picture: {e.message}')

    def pasted_files(self, clipboard, result, tab):
        try:
            for f in clipboard.read_value_finish(result).get_files():
                kind = Gio.content_type_guess(f.get_basename(), None)[0]
                if f.get_path() and kind.startswith('image/'):
                    with open(f.get_path(), 'rb') as image:
                        self.attach(tab, image.read())
                else:
                    self.ui(type='error', tab=tab, text=f'Not a picture: {f.get_basename()}')
        except (GLib.Error, OSError) as e:
            self.ui(type='error', tab=tab, text=f'Could not paste the picture: {e}')

    def load_size(self):
        try:
            with open(f'{CONF}/size') as f:
                width, height = map(int, f.read().split())
            return width, height
        except (OSError, ValueError):
            return 400, 440

    def save_size(self, *_):
        width, height = self.win.get_default_size()
        with open(f'{CONF}/size', 'w') as f:
            f.write(f'{width} {height}')

    def grip(self):
        """Bottom-left drag handle; the popup hangs from the top-right corner."""
        grip = Gtk.Box(halign=Gtk.Align.START, valign=Gtk.Align.END)
        grip.set_size_request(16, 16)
        grip.set_cursor_from_name('sw-resize')
        grip.set_tooltip_text('Drag to resize')
        click = Gtk.GestureClick(button=1)

        def pressed(gesture, _n, x, y):
            ok, point = grip.compute_point(self.win, Graphene.Point().init(x, y))
            if not ok:
                return
            dx, dy = self.win.get_surface_transform()
            # the compositor takes focus away while it resizes; that is not an outside click
            self.resizing = True
            self.win.get_surface().begin_resize(
                Gdk.SurfaceEdge.SOUTH_WEST, gesture.get_current_event_device(), gesture.get_current_button(),
                point.x + dx, point.y + dy, gesture.get_current_event_time())
            gesture.reset()

        click.connect('pressed', pressed)
        grip.add_controller(click)
        return grip

    def do_command_line(self, line):
        args = line.get_arguments()[1:]
        if '--quit' in args:
            self.voice.on = False
            self.voice.stop()
            self.quit()
        elif '--background' in args:
            GLib.timeout_add_seconds(3, lambda: self.refresh_usage() and False)
        elif '--text' in args:
            self.type_only()
        elif self.win.get_visible():
            self.hide()
        elif '--toggle' in args or time.time() - self.blurred > 0.6:
            self.present()
        return 0

    def type_only(self):
        """Opens with the mic off; if open and listening, only stops listening; else hides."""
        if self.win.get_visible() and not self.voice.on:
            self.hide()
            return
        self.present(mic=False)
        self.set_mic(False)
        self.ui(type='type')

    def present(self, mic=True):
        if not self.win.get_visible():
            self.resizing = False
            self.win.present()
            self.web.grab_focus()
            # the mic would hear the video or music, so it starts off then
            self.playing = media_playing()
            self.set_mic(mic and not self.playing)

    def hide(self):
        self.set_mic(False)
        self.win.set_visible(False)
        self.hidden_at = time.time()

    def on_active(self, *_):
        if self.win.is_active():
            self.resizing = False
        else:
            GLib.timeout_add(250, self.blur)

    def blur(self):
        """The popup closes on an outside click, unless Claude is mid-task."""
        working = any(c.pending for c in self.chats.values()) or self.busy
        if self.win.get_visible() and not self.win.is_active() and not working and not self.resizing and not self.picking:
            self.blurred = time.time()
            self.hide()
        return False

    def watch_media(self):
        """Turns the mic off when playback starts; turning it back on by hand stays possible."""
        if self.win.get_visible():
            playing = media_playing()
            if playing and not self.playing and self.voice.on:
                self.set_mic(False)
            self.playing = playing
        return True

    def nap(self):
        """Hidden for 5 minutes: end the voice session and idle conversations to free memory."""
        if self.win.get_visible() or time.time() - self.hidden_at < 300:
            return True
        if not self.voice.on:
            self.voice.stop()  # it starts again with the mic
        for tab, c in list(self.chats.items()):
            if c.p.poll() is None and c.idle():
                self.sessions[tab] = c.session
                c.closed = True
                c.p.terminate()
                del self.chats[tab]
        return True

    def set_mic(self, on):
        self.voice.on = on
        self.voice.done = 0.0
        self.ui(type='mic', on=on)

    def ui(self, **event):
        if self.ready:
            self.web.evaluate_javascript(f'ui({json.dumps(event)})', -1, None, None, None, None, None)

    def chat(self, tab):
        c = self.chats.get(tab)
        if c is None or c.p.poll() is not None:
            session = c.session if c else self.sessions.pop(tab, None)
            c = self.chats[tab] = Chat(self, tab, session)
        return c

    def chime(self):
        if self.volume <= 0:
            return
        own = os.path.expanduser(self.sound)
        subprocess.Popen(['pw-play', f'--volume={min(self.volume, 100) / 100}',
                          own if os.path.isfile(own) else f'{HERE}/done.wav'])

    def browse(self):
        """Pick the answer sound; the popup must not close while the dialog has focus."""
        if self.picking:
            return
        self.picking = True
        audio = Gtk.FileFilter(name='Audio')
        audio.add_mime_type('audio/*')
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(audio)
        Gtk.FileDialog(title='Answer sound', filters=filters).open(self.win, None, self.picked)

    def picked(self, dialog, result):
        self.picking = False
        try:
            path = dialog.open_finish(result).get_path()
        except GLib.Error:  # cancelled
            path = None
        self.win.present()
        if path:
            self.ui(type='sound', path=path)

    def set_model(self, tab, model, effort):
        """One conversation only; a running one changes from its next answer on."""
        if (model, effort) == self.picks.get(tab, DEFAULT_PICK):
            return
        self.picks[tab] = model, effort
        c = self.chats.get(tab)
        if c and c.p.poll() is None:
            c.control(subtype='set_model', model=model)
            c.control(subtype='apply_flag_settings', settings={'effortLevel': effort})

    def said(self, text, images=(), source=None, dictated=''):
        """Speech goes to the tab on screen, even while Claude is still working."""
        self.ui(type='me', tab=self.tab, text=text, images=list(images))
        empty = self.tab not in self.chats and self.tab not in self.sessions
        if empty and text.strip().rstrip('.!').lower() in CONTINUE_WORDS and (session := saved_session()):
            open_in = [*self.sessions.values(), *(c.session for c in self.chats.values())]
            if session in open_in:
                self.busy.discard(self.tab)
                self.ui(type='idle', tab=self.tab)
                self.ui(type='error', tab=self.tab, text='That conversation is still open here; continue it there.')
                return
            self.sessions[self.tab] = session  # chat() resumes it
            self.ui(type='step', tab=self.tab, text='Continuing the saved conversation')
        self.busy.add(self.tab)
        try:
            self.chat(self.tab).send(tagged(text, source, dictated), images)
        except OSError:
            self.busy.discard(self.tab)
            self.ui(type='idle', tab=self.tab)
            self.ui(type='error', tab=self.tab, text=setup_problem() or 'Claude could not be started.')

    def on_message(self, _manager, value):
        m = json.loads(value.to_string())
        kind = m['type']
        if kind == 'ready':
            self.ready = True
            self.ui(type='mic', on=self.voice.on)
            self.ui(type='keys', **get_keys())
            self.show_usage()
            families = self.win.get_pango_context().list_families()
            self.ui(type='fonts', names=sorted((f.get_name() for f in families), key=str.lower))
            try:
                with open(f'{CONF}/ui.json') as f:
                    saved = json.load(f)
                self.sound = saved.get('sound', '')
                self.voice.hold = saved.get('send') == 'enter'
                self.volume = saved.get('volume', self.volume)
                self.ui(**saved, type='settings')
            except (OSError, ValueError):
                pass
        elif kind == 'settings':
            with open(f'{CONF}/ui.json', 'w') as f:
                json.dump({k: m[k] for k in ('palette', 'size', 'font', 'local', 'sound', 'volume', 'send')}, f)
            heard = (self.sound, self.volume)
            self.sound, self.volume = m['sound'], m['volume']
            self.voice.hold = m['send'] == 'enter'
            if heard != (self.sound, self.volume):
                self.chime()  # let the new setting be heard
            with open(f'{CACHE}/accent', 'w') as f:
                f.write(m['accent'])
        elif kind == 'model':
            self.set_model(m['tab'], m['model'], m['effort'])
        elif kind == 'usage':
            self.show_usage()  # what is known now, then a fresh answer
            self.refresh_usage()
        elif kind == 'browse':
            self.browse()
        elif kind == 'key' and m['action'] in KEYS:
            binding = m['binding']
            if not binding or Gtk.accelerator_parse(binding.replace('<Mod5>', ''))[0]:
                set_key(m['action'], binding)
            self.ui(type='keys', **get_keys())
        elif kind == 'stop' and m['tab'] in self.chats:
            self.chats[m['tab']].stop()
        elif kind == 'close':
            self.busy.discard(m['tab'])
            self.sessions.pop(m['tab'], None)
            self.picks.pop(m['tab'], None)
            c = self.chats.pop(m['tab'], None)
            if c:
                c.closed = True
                c.p.terminate()
        elif kind == 'send':
            self.tab = m['tab']
            self.said(m['text'], m.get('images', []), m.get('source'), m.get('dictated', ''))
        elif kind == 'tab':
            self.tab = m['tab']
        elif kind == 'done':
            self.voice.done = time.time()
        elif kind == 'mic':
            self.set_mic(m['on'])
        elif kind == 'hide':
            self.hide()
        elif kind == 'answer' and m['tab'] in self.chats:
            self.chats[m['tab']].answer(m['id'], m['allow'])

    def refresh_usage(self):
        live = [c for c in self.chats.values() if c.p.poll() is None]
        if live:
            live[0].control(subtype='get_usage')
        else:
            threading.Thread(target=self.query_usage, daemon=True).start()
        return True

    def query_usage(self):
        """Ask Claude Code for the plan usage without sending any prompt."""
        req = {'type': 'control_request', 'request_id': 'u', 'request': {'subtype': 'get_usage'}}
        p = subprocess.Popen([CLAUDE, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose',
                              '--no-session-persistence', '--strict-mcp-config'],
                             cwd=WORK, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        timer = threading.Timer(60, p.kill)
        timer.start()
        try:
            p.stdin.write(json.dumps(req) + '\n')
            p.stdin.flush()
            for line in p.stdout:
                m = json.loads(line)
                if m.get('type') == 'control_response':
                    limits = (m['response'].get('response') or {}).get('rate_limits')
                    if limits:
                        self.save_usage(limits)
                    break
            p.stdin.close()
            p.wait()
        finally:
            timer.cancel()

    def show_usage(self):
        self.ui(type='usage', limits=self.limits)
        return False

    def save_usage(self, limits):
        self.limits = {k: {'used': v.get('utilization'), 'resets': v.get('resets_at')}
                       for k in ('five_hour', 'seven_day') if (v := limits.get(k))}
        GLib.idle_add(self.show_usage)  # may be called from the query thread
        five = limits.get('five_hour') or {}
        used = five.get('utilization')
        if used is not None:
            with open(f'{CACHE}/resets', 'w') as f:  # before usage, which the shell watches
                f.write(five.get('resets_at') or '')
            with open(f'{CACHE}/usage', 'w') as f:
                f.write(str(used))


if __name__ == '__main__':
    if '--unbind' in sys.argv:
        for action in KEYS:
            set_key(action, '')
        sys.exit(0)
    sys.exit(App().run(sys.argv))
