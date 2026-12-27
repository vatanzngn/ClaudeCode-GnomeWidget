#!/bin/sh
"$HOME/.local/bin/claude-assistant" --unbind 2>/dev/null
"$HOME/.local/bin/claude-assistant" --quit 2>/dev/null
gnome-extensions disable claude-assistant@claude-assistant 2>/dev/null
rm -rf "$HOME/.local/lib/claude-assistant" "$HOME/.local/share/gnome-shell/extensions/claude-assistant@claude-assistant" \
  "$HOME/.config/claude-assistant" "$HOME/.cache/claude-assistant" "$HOME/.local/share/claude-assistant" \
  "$HOME/.local/bin/claude-assistant" "$HOME/.local/share/applications/io.github.claude_assistant.desktop"
