#!/bin/bash
# Dotfiles installer — creates symlinks and sets up PATH
set -e

DOTFILES="$(cd "$(dirname "$0")" && pwd)"

echo "→ Linking wrappers into ~/.local/bin/"
mkdir -p "$HOME/.local/bin"

for f in "$DOTFILES/local/bin/"*; do
    name="$(basename "$f")"
    target="$HOME/.local/bin/$name"
    if [ -L "$target" ]; then
        rm "$target"
    fi
    ln -s "$f" "$target"
    echo "  linked: $target → $f"
done

echo ""
echo "→ Checking PATH in ~/.zshrc..."
ZSHRC="$HOME/.zshrc"
if ! grep -q 'local/bin' "$ZSHRC" 2>/dev/null; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$ZSHRC"
    echo "  added PATH export to ~/.zshrc"
else
    echo "  PATH already configured"
fi

echo ""
echo "✓ Done! Run: source ~/.zshrc"
