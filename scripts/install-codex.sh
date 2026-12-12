#!/bin/sh
# Register an MCP directly; the marketplace plugin is an alternative.
set -eu
case "$(uname -s)" in
  Linux|Darwin) ;;
  *) printf '%s\n' 'Use a terminal inside WSL, Linux, or macOS.' >&2; exit 2;;
esac
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
[ "$#" -le 1 ] || { printf '%s\n' 'Usage: sh scripts/install-codex.sh [--colab]' >&2; exit 2; }
mode="${1:-local}"
case "$mode" in
  local) name=colab_render; programs="codex uv blender" ;;
  --colab) name=colab_render_cloud; programs="codex uv colab" ;;
  *) printf '%s\n' 'Usage: sh scripts/install-codex.sh [--colab]' >&2; exit 2 ;;
esac
for bin in $programs; do
  if ! command -v "$bin" >/dev/null 2>&1; then printf '%s\n' "Missing required program: $bin" >&2; exit 1; fi
done
if codex mcp get "$name" >/dev/null 2>&1; then
  printf '%s\n' "$name is already configured. Leaving your configuration unchanged."
elif [ "$mode" = --colab ]; then
  adc="${GOOGLE_APPLICATION_CREDENTIALS:-$HOME/.config/gcloud/application_default_credentials.json}"
  case "$adc" in /*) ;; *) printf '%s\n' 'Use an absolute path to your approved Google ADC file.' >&2; exit 2;; esac
  if [ ! -f "$adc" ] || [ ! -r "$adc" ]; then
    printf '%s\n' 'Google ADC is not configured. Complete Google consent on this host before registering the cloud tool.' >&2
    exit 1
  fi
  cli_dir=$(dirname -- "$(command -v colab)")
  codex mcp add "$name" --env RENDER_BACKEND=colab --env RENDER_ALLOW_COLAB=1 \
    --env RENDER_COLAB_AUTH=adc --env RENDER_COLAB_INSTALL_BLENDER=1 \
    --env "GOOGLE_APPLICATION_CREDENTIALS=$adc" --env "PATH=$cli_dir:$PATH" -- \
    "$(command -v uv)" run --no-project --with mcp==1.29.0 python "$ROOT/server.py"
else
  codex mcp add "$name" --env RENDER_BACKEND=local --env RENDER_ALLOW_COLAB=0 -- \
    "$(command -v uv)" run --no-project --with mcp==1.29.0 python "$ROOT/server.py"
fi
codex mcp get "$name"
