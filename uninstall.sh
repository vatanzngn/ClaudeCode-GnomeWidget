#!/bin/sh
"$HOME/.local/bin/claude-asistan" --quit 2>/dev/null
gnome-extensions disable claude-asistan@claude-asistan 2>/dev/null
rm -rf "$HOME/.local/lib/claude-asistan" "$HOME/.local/share/gnome-shell/extensions/claude-asistan@claude-asistan" \
  "$HOME/.config/claude-asistan" "$HOME/.cache/claude-asistan" "$HOME/.local/share/claude-asistan" \
  "$HOME/.local/bin/claude-asistan" "$HOME/.local/share/applications/io.github.claude_asistan.desktop"
