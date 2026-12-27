# Claude Assistant

A small popup under the GNOME top bar that talks to [Claude Code](https://claude.com/claude-code), with voice dictation and a plan usage ring.

Unofficial project, not affiliated with or endorsed by Anthropic.

<p>
  <img src="docs/screenshot.png" width="360" alt="A conversation in the popup, with live dictation">
  <img src="docs/settings.png" width="360" alt="The settings view">
</p>

## Features

- Talk or type. Speech is sent after a short pause, and it keeps listening while Claude works.
- Up to 8 conversations; swipe or use the keyboard to switch.
- Approve or deny actions right in the popup.
- A ring in the top bar shows your 5-hour plan usage and opens the popup.
- Model, effort, color, font, text size and shortcuts are set in the popup.

## Requirements

- GNOME Shell 51 on Wayland (developed on Fedora 45; other versions are untested)
- Claude Code, installed and logged in with a Claude.ai account (voice dictation needs it)
- python3-gobject, GTK 4, WebKitGTK 6.0, tmux, PipeWire (`pw-record`), Ptyxis

## Install

    git clone <repository-url> claude-assistant
    cd claude-assistant
    ./install.sh            # voice language from your locale
    ./install.sh turkish    # or choose one

Then log out and back in. Click the ring to open the popup. The first time, approve the folder trust question in the terminal that opens.

Uninstall with `./uninstall.sh`. This also removes your settings and prompt.

## Usage

| Action | How |
|---|---|
| Open / hide | Click the ring, or set a global shortcut in the settings |
| New / delete conversation | `+` / `×`, or Alt+C / Alt+X |
| Previous / next conversation | Alt+← / Alt+→, or a horizontal swipe |
| Stop a running answer | Esc (closes the popup when idle) |
| Change model or effort | Settings, or type `/m opus`, `/e low` (a prefix is enough) |

Window shortcuts can be changed in the settings, where a microphone shortcut can also be set. Deleting the last conversation closes the popup.

GNOME uses Alt+Space for the window menu by default; clear that shortcut first if you want it for open / hide.

## How voice works

A hidden Claude Code session runs in tmux with all tools disabled, used only for its `/voice` dictation. The popup reads the transcript off its screen. A separate `pw-record` stream measures loudness for the microphone button; that audio is discarded.

The microphone is on while the popup is open.

## Permissions

Claude Code runs on your computer with your user's rights, in `auto` permission mode: many actions run without asking.

By default the popup asks before a `pkexec` command when Claude Code requests approval for it. If you want a single plain `pkexec` command to skip that and rely only on the system password dialog:

    touch ~/.config/claude-assistant/auto-pkexec

Do not enable this if your system lets you run `pkexec` without a password.

Assistant instructions are in `~/.config/claude-assistant/prompt.md`.

## License

MIT
