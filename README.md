# Claude Assistant

A small popup under the GNOME top bar that talks to [Claude Code](https://claude.com/claude-code), with voice dictation and a plan usage ring.

Unofficial project, not affiliated with or endorsed by Anthropic.

## Requirements

- GNOME Shell 51 on Wayland (developed on Fedora 45; other versions are untested)
- Claude Code, installed and logged in with a Claude.ai account (voice dictation needs it)
- python3-gobject, GTK 4, WebKitGTK 6.0, tmux, PipeWire (`pw-record`), Ptyxis

## Install

    git clone <repository-url> claude-asistan
    cd claude-asistan
    ./install.sh            # voice language from your locale
    ./install.sh turkish    # or choose one

Then log out and back in. Click the ring to open the popup; Ctrl+click pins it.
The first time, approve the folder trust question in the terminal that opens.

Uninstall with `./uninstall.sh`.

## Permissions

Claude Code runs on your computer with your user's rights, in `auto` permission mode: many actions run without asking.

By default the popup asks before a `pkexec` command when Claude Code requests approval for it. If you want a single plain `pkexec` command to skip that and rely only on the system password dialog:

    touch ~/.config/claude-asistan/auto-pkexec

Do not enable this if your system lets you run `pkexec` without a password.

Assistant instructions are in `~/.config/claude-asistan/prompt.md`.

## License

MIT
