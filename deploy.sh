#!/usr/bin/env bash
set -euo pipefail

: "${AWS_PROFILE:?Set AWS_PROFILE to the publisher AWS profile}"
: "${CLOUDFRONT_DISTRIBUTION_ID:?Set CLOUDFRONT_DISTRIBUTION_ID to the trivia distribution ID}"
bucket="${S3_BUCKET:-northern-reel.tinkernorth.com}"
cd "$(dirname "$0")"
dist=dist
target="s3://$bucket"
short='public, max-age=300'
immutable='public, max-age=31536000, immutable'

# Only content-addressed objects receive the one-year cache lifetime.
python3 - "$dist" <<'PY'
import hashlib
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
for path in ("v1/catalog.json", "index.html", "privacy/index.html", "CREDITS.md"):
    if not (root / path).is_file():
        sys.exit(f"Build the bundle first. Missing {root / path}")
if not any((root / "v1/packs").glob("*.json")) or not any((root / "licenses").glob("*.txt")):
    sys.exit("Build the bundle first. Its packs or licences are missing.")
media = root / "v1/media"
if not media.is_dir() or media.is_symlink():
    sys.exit("The built media directory is missing or a symlink.")
for file in media.rglob("*"):
    if file.is_symlink():
        sys.exit(f"Cannot publish a symlink: {file}")
    if file.is_dir():
        continue
    match = re.fullmatch(r".+-([0-9a-f]{16})\.(webp|png|jpg|jpeg|ttf|otf|ogg)", file.name)
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    if not match or match[1] != digest[:16]:
        sys.exit(f"Media filename must carry its SHA-256 prefix and supported extension: {file}")
PY

sync_media() {
    aws s3 sync "$dist/v1/media/" "$target/v1/media/" --exclude '*' --include "*.$1" \
        --content-type "$2" --cache-control "$immutable" --size-only --no-follow-symlinks --only-show-errors
}
sync_media webp image/webp
sync_media png image/png
sync_media jpg image/jpeg
sync_media jpeg image/jpeg
sync_media ttf font/ttf
sync_media otf font/otf
sync_media ogg audio/ogg

# Retain old hashed files for clients finishing a pack from a cached document.
aws s3 cp "$dist/licenses/" "$target/licenses/" --recursive --exclude '*' --include '*.txt' \
    --content-type 'text/plain; charset=utf-8' --cache-control "$short" --no-follow-symlinks --only-show-errors
aws s3 cp "$dist/CREDITS.md" "$target/CREDITS.md" --content-type 'text/plain; charset=utf-8' \
    --cache-control "$short" --only-show-errors
for page in index.html privacy/index.html; do
    aws s3 cp "$dist/$page" "$target/$page" --content-type 'text/html; charset=utf-8' \
        --cache-control "$short" --only-show-errors
done
aws s3 cp "$dist/v1/packs/" "$target/v1/packs/" --recursive --exclude '*' --include '*.json' \
    --content-type application/json --cache-control "$short" --no-follow-symlinks --only-show-errors
aws s3 cp "$dist/v1/catalog.json" "$target/v1/catalog.json" --content-type application/json \
    --cache-control "$short" --only-show-errors

aws cloudfront create-invalidation --distribution-id "$CLOUDFRONT_DISTRIBUTION_ID" \
    --paths '/' '/index.html' '/privacy' '/privacy/*' '/v1/catalog.json' '/v1/packs/*' '/CREDITS.md' '/licenses/*' \
    --query 'Invalidation.Id' --output text
