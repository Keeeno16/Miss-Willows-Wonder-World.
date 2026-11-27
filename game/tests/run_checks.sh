#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
GODOT="${GODOT:-godot}"
check_tmp="$(mktemp -d)"
trap 'rm -rf "$check_tmp"' EXIT
# Keep test-only saves and editor state separate from the player's installation.
export XDG_DATA_HOME="$check_tmp/data"
export XDG_CONFIG_HOME="$check_tmp/config"
run_godot() {
  "$GODOT" "$@" > "$check_tmp/engine.log" 2>&1
  cat "$check_tmp/engine.log"
  if grep -Eq 'SCRIPT ERROR:|ERROR:' "$check_tmp/engine.log"; then return 1; fi
}
run_godot --headless --editor --path "$PWD" --import
run_godot --headless --audio-driver Dummy --path "$PWD" --script res://tests/regression.gd
run_godot --headless --audio-driver Dummy --path "$PWD" --script res://tests/mobile_regression.gd -- --mobile-preview
run_godot --headless --audio-driver Dummy --path "$PWD" --script res://tests/foundation_regression.gd -- --mobile-preview
run_godot --headless --audio-driver Dummy --path "$PWD" --script res://tests/content_regression.gd -- --mobile-preview
