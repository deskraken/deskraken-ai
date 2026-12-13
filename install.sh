#!/usr/bin/env bash
# Instalador de Deskraken AI para Termux, Kali/NetHunter, Debian/Ubuntu y cualquier Linux.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
DK_HOME="${DESKRAKEN_HOME:-$HOME/.deskraken}"
VENV="$DK_HOME/venv"

echo "🐙 Instalando Deskraken AI..."

if [ -n "$PREFIX" ] && echo "$PREFIX" | grep -q "com.termux"; then
  echo "→ Termux detectado"
  command -v python >/dev/null 2>&1 || pkg install -y python
  BIN="$PREFIX/bin"
else
  if ! command -v python3 >/dev/null 2>&1; then
    echo "→ Instalando Python..."
    sudo apt-get update && sudo apt-get install -y python3 python3-venv
  fi
  python3 -m venv --help >/dev/null 2>&1 || sudo apt-get install -y python3-venv
  BIN="$HOME/.local/bin"
fi

PY="$(command -v python3 || command -v python)"
mkdir -p "$DK_HOME" "$BIN"
"$PY" -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet "$DIR"

for name in deskraken dk deskraken-ai; do
  cat > "$BIN/$name" <<LAUNCH
#!/usr/bin/env bash
exec "$VENV/bin/python" -m deskraken "\$@"
LAUNCH
  chmod +x "$BIN/$name"
done

echo "✓ Listo. Escribe: deskraken-ai   (o los atajos: deskraken / dk)"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "⚠ Añade esto a tu ~/.bashrc o ~/.zshrc:  export PATH=\"$BIN:\$PATH\"" ;;
esac
