# Claude Assistant

A small popup under the GNOME top bar that talks to [Claude Code](https://claude.com/claude-code), with voice dictation and a plan usage ring.

Unofficial project, not affiliated with or endorsed by Anthropic.

<p><img src="docs/desktop.png" alt="The popup open under the top bar of a GNOME desktop"></p>

<p>
  <img src="docs/screenshot.png" width="340" alt="A conversation in the popup, with live dictation">
  <img src="docs/approve.png" width="340" alt="Approving a command in the popup">
</p>

**Lives in your top bar.** A small ring sits in the corner of the GNOME bar; click it, or press your own global shortcut (for example Alt+Space), and the popup unrolls right under it. Press again to put it away. Conversations, sending and the microphone can all be driven from the keyboard.

## Quick install

    git clone https://github.com/vatanzngn/ClaudeCode-GnomeWidget
    cd ClaudeCode-GnomeWidget
    ./install.sh

Then log out and back in, and click the ring in the top bar. If something is missing, the script prints the command that installs it. See [Requirements](#requirements).

## Settings and colors

15 color palettes; the top bar ring follows the one you pick.

<p>
  <img src="docs/theme-forest.png" width="200" alt="Forest palette">
  <img src="docs/theme-violet.png" width="200" alt="Violet palette">
  <img src="docs/theme-rose.png" width="200" alt="Rose palette">
  <img src="docs/theme-gold.png" width="200" alt="Gold palette">
</p>
<p><img src="docs/settings.png" width="340" alt="The settings view"></p>

## Features

- Talk or type. Speech is sent after a two second pause, or at once when you tap Alt (or set Send to "Enter only" in the settings, and nothing is sent until you press Enter). It keeps listening while Claude works, and chimes and the top bar ring glows when an answer is ready.
- Up to 8 conversations; swipe, scroll over the top bar or use the keyboard to switch.
- Approve or deny actions right in the popup.
- A ring in the top bar shows your 5-hour plan usage (hover for the number) and opens the popup. The settings show the 5-hour and weekly usage and when each resets.
- Each conversation has its own model and effort; a new one starts with Sonnet, High.
- Model, effort, color, font, text size, sound level, answer sound (Browse picks a file) and shortcuts are set in the popup. Models: Haiku, Sonnet, Opus.

## Requirements

- GNOME Shell 45 or newer, on Wayland. Developed and tested on GNOME 51 (Fedora 45); older versions and other distributions are untested, reports are welcome.
- [Claude Code](https://claude.com/claude-code), installed and logged in with a Claude.ai account (voice dictation needs it)
- PyGObject, GTK 4.12 or newer, WebKitGTK 6.0, tmux, PipeWire tools, and any common terminal

| Distribution | Packages |
|---|---|
| Fedora | `sudo dnf install python3-gobject gtk4 webkitgtk6.0 tmux pipewire-utils` |
| Debian, Ubuntu 24.04+ | `sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-webkit-6.0 tmux pipewire-bin` |
| Arch | `sudo pacman -S python-gobject gtk4 webkitgtk-6.0 tmux pipewire` |
| openSUSE Tumbleweed | `sudo zypper install python3-gobject typelib-1_0-Gtk-4_0 typelib-1_0-WebKit-6_0 tmux pipewire-tools` |

## Install options

The installer works for the current user only: no root, no packages.

    ./install.sh            # voice language from your locale
    ./install.sh turkish    # or choose one

The first time, approve the folder trust question in the terminal that opens. Update with `git pull && ./install.sh`. Uninstall with `./uninstall.sh`, which also removes your settings and prompt.

## Usage

| Action | How |
|---|---|
| Open / hide | Click the ring, or set a global shortcut in the settings |
| Open for typing, mic off | Set a global shortcut in the settings |
| New / delete conversation | `+` / `×`, or Alt+C / Alt+X |
| Previous / next conversation | Alt+← / Alt+→, a horizontal swipe, or the mouse wheel over the top bar |
| Send | Enter, anywhere in the popup |
| Stop a running answer | Esc |
| Attach a picture | `Ctrl+V` (a copied picture, screenshot or image file) |
| Change model or effort | Settings, or type `/m opus`, `/e low` (a prefix is enough) |

Window shortcuts can be changed in the settings, where a microphone shortcut can also be set. Deleting the last conversation closes the popup.

GNOME uses Alt+Space for the window menu by default; clear that shortcut first if you want it for open / hide.

## How voice works

A hidden Claude Code session runs in tmux with all tools disabled, used only for its `/voice` dictation. The popup reads the transcript off its screen. A separate `pw-record` stream measures loudness for the microphone button; that audio is discarded.

The microphone is on while the popup is open, except that it starts off, or turns off, when a video or music is playing. You can still turn it on by hand.

After 5 minutes hidden, the voice session and idle conversations are shut down to save memory. They start again when needed, and conversations resume where they were.

## Permissions

Claude Code runs on your computer with your user's rights, in `auto` permission mode: many actions run without asking.

By default the popup asks before a `pkexec` command when Claude Code requests approval for it. If you want a single plain `pkexec` command to skip that and rely only on the system password dialog:

    touch ~/.config/claude-assistant/auto-pkexec

Do not enable this if your system lets you run `pkexec` without a password.

Assistant instructions are in `~/.config/claude-assistant/prompt.md`.

## License

[GPL-3.0-or-later](LICENSE)
