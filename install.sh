#!/bin/sh
# Installs for the current user only. No root, no packages.
# Usage: ./install.sh [voice-language]   e.g. ./install.sh turkish
set -e
src=$(cd "$(dirname "$0")" && pwd)
lib=$HOME/.local/lib/claude-assistant
uuid=claude-assistant@claude-assistant
ext=$HOME/.local/share/gnome-shell/extensions/$uuid
conf=$HOME/.config/claude-assistant
apps=$HOME/.local/share/applications

missing=
for cmd in claude python3 tmux pw-record pw-play gnome-extensions; do
    command -v "$cmd" >/dev/null || missing="$missing $cmd"
done
/usr/bin/python3 -c 'import gi
for n, v in (("Gtk", "4.0"), ("Gdk", "4.0"), ("Graphene", "1.0"), ("WebKit", "6.0")):
    gi.require_version(n, v)' 2>/dev/null || missing="$missing python3-gobject/gtk4/webkitgtk6.0"
if [ -n "$missing" ]; then
    echo "Missing requirements:$missing" >&2
    echo "Install the system packages with:" >&2
    ids=$(. /etc/os-release 2>/dev/null; echo "$ID $ID_LIKE")
    case " $ids " in
        *" fedora "*) echo "  sudo dnf install python3-gobject gtk4 webkitgtk6.0 tmux pipewire-utils" >&2 ;;
        *" debian "*|*" ubuntu "*) echo "  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-webkit-6.0 tmux pipewire-bin" >&2 ;;
        *" arch "*) echo "  sudo pacman -S python-gobject gtk4 webkitgtk-6.0 tmux pipewire" >&2 ;;
        *suse*) echo "  sudo zypper install python3-gobject typelib-1_0-Gtk-4_0 typelib-1_0-WebKit-6_0 tmux pipewire-tools" >&2 ;;
        *) echo "  PyGObject, GTK 4, WebKitGTK 6.0, tmux, PipeWire tools" >&2 ;;
    esac
    case $missing in *claude*) echo "Claude Code: https://claude.com/claude-code" >&2 ;; esac
    exit 1
fi

lang=$1
if [ -z "$lang" ]; then
    lang=${LANG%%[_.]*}
    case $lang in ''|C|POSIX) lang=en ;; esac
fi
case $lang in *[!A-Za-z-]*) echo "Invalid language: $lang" >&2; exit 1 ;; esac

mkdir -p "$lib" "$ext" "$conf" "$apps" "$HOME/.local/bin" "$HOME/.local/share/claude-assistant"
install -m644 "$src/app.py" "$src/ui.html" "$src/done.wav" "$lib/"
install -m644 "$src/extension/extension.js" "$src/extension/metadata.json" "$ext/"
printf '{ "language": "%s", "prefersReducedMotion": true, "voice": { "enabled": true, "mode": "tap" } }\n' "$lang" > "$conf/voice.json"
# Your edits to prompt.md survive reinstalls.
[ -e "$conf/prompt.md" ] || cat > "$conf/prompt.md" <<'P'
You are the assistant of this computer, shown in a small popup under the GNOME top bar. The user usually speaks by voice dictation, so expect transcription errors; ask when a request is ambiguous. Reply in the user's language, short, in plain text without markdown, except **bold** for the important parts.
Diagnose with read-only commands first. Explain any change or install before making it. If ~/.claude/osconfig.md exists, read it first, follow it, and log the change there. Run each root command as a single plain `pkexec ...` call, after saying what it does.
P
# The shell's PATH may not include the directory claude lives in.
printf '#!/bin/sh\nPATH="$PATH:%s"\nexec /usr/bin/python3 "%s/app.py" "$@"\n' "$(dirname "$(command -v claude)")" "$lib" > "$HOME/.local/bin/claude-assistant"
chmod +x "$HOME/.local/bin/claude-assistant"
cat > "$apps/io.github.claude_assistant.desktop" <<D
[Desktop Entry]
Type=Application
Name=Claude Assistant
Exec=$HOME/.local/bin/claude-assistant
Icon=audio-input-microphone
Terminal=false
D
# A new extension is only seen after logging in again, so enable it through settings.
/usr/bin/python3 - "$uuid" <<'P'
import sys
from gi.repository import Gio
s = Gio.Settings.new('org.gnome.shell')
on = s.get_strv('enabled-extensions')
if sys.argv[1] not in on:
    s.set_strv('enabled-extensions', on + [sys.argv[1]])
    Gio.Settings.sync()
P
echo "Installed. Log out and back in to get the top bar ring."
