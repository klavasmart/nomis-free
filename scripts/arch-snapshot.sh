#!/bin/sh
set -eu

# Bundles architecture-critical assets into a timestamped tarball snapshot.
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
DEFAULT_NAME="arch_snapshot_${TIMESTAMP}.tar.gz"
SNAP_DIR="$ROOT/snapshots"
DEST=${1:-}

if [ -z "$DEST" ]; then
    mkdir -p "$SNAP_DIR"
    DEST="$SNAP_DIR/$DEFAULT_NAME"
else
    DEST_PATH=$(dirname "$DEST")
    mkdir -p "$DEST_PATH"
fi

# Paths that define the architecture-critical surface.
PATHS="
bootstrap.sh
bin
agents
ark
cli
config
core
docs/ARCHITECTURE.md
docs/scripts_inventory.md
docs/HTTP_CONTRACT.md
interfaces
memory
observability
scripts
storage
tests
tools
web
"

LIST=$(mktemp "arch_snapshot_paths.XXXXXX")
trap 'rm -f "$LIST"' EXIT INT TERM

printf 'Creating snapshot %s\n' "$DEST"

printf '%s' "$PATHS" | while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    if [ -e "$ROOT/$rel" ]; then
        printf '%s\n' "$rel" >> "$LIST"
    else
        printf 'Skipping missing path: %s\n' "$rel" >&2
    fi
done

if [ ! -s "$LIST" ]; then
    printf 'No paths collected; aborting.\n' >&2
    exit 1
fi

cat "$LIST" | sed "s#^# - #" >&2

tar -czf "$DEST" -C "$ROOT" -T "$LIST"

printf 'Snapshot written to %s\n' "$DEST"
