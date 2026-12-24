#!/usr/bin/env bash
# Prepares a release of the apps (desktop and Android share the version): sets the version
# everywhere, commits and tags.
# Pushing the tag starts .github/workflows/release-desktop.yml (see RELEASING.md).
# Usage: scripts/release.sh 0.2.0
set -euo pipefail

version="${1:-}"
if ! [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "Usage: scripts/release.sh X.Y.Z   (now: $(node -p "require('./desktop/src-tauri/tauri.conf.json').version"))" >&2
  exit 1
fi
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then
  echo "There are uncommitted changes: commit or stash them first." >&2
  exit 1
fi
if git rev-parse -q --verify "refs/tags/v$version" >/dev/null; then
  echo "The tag v$version already exists." >&2
  exit 1
fi

# The updater only installs a higher version than the one running.
VERSION="$version" node - <<'JS'
const fs = require('fs')
const v = process.env.VERSION
const edit = (file, from, to) => {
  const text = fs.readFileSync(file, 'utf8')
  if (!from.test(text)) throw new Error(`No version found in ${file}`)
  fs.writeFileSync(file, text.replace(from, to))
}
edit('desktop/src-tauri/tauri.conf.json', /("version":\s*")[^"]+(")/, `$1${v}$2`)
edit('desktop/package.json', /("version":\s*")[^"]+(")/, `$1${v}$2`)
edit('desktop/package-lock.json', /("name":\s*"english-tutor-desktop",\s*"version":\s*")[^"]+(")/g, `$1${v}$2`)
edit('desktop/src-tauri/Cargo.toml', /^(version\s*=\s*")[^"]+(")/m, `$1${v}$2`)
edit('desktop/src-tauri/Cargo.lock', /(name = "english-tutor-desktop"\r?\nversion = ")[^"]+(")/, `$1${v}$2`)
edit('android/src-tauri/tauri.conf.json', /("version":\s*")[^"]+(")/, `$1${v}$2`)
edit('android/package.json', /("version":\s*")[^"]+(")/, `$1${v}$2`)
edit('android/package-lock.json', /("name":\s*"english-tutor-android",\s*"version":\s*")[^"]+(")/g, `$1${v}$2`)
edit('android/src-tauri/Cargo.toml', /^(version\s*=\s*")[^"]+(")/m, `$1${v}$2`)
edit('android/src-tauri/Cargo.lock', /(name = "english-tutor-android"\r?\nversion = ")[^"]+(")/, `$1${v}$2`)
JS

git add desktop/src-tauri/tauri.conf.json desktop/package.json desktop/package-lock.json \
  desktop/src-tauri/Cargo.toml desktop/src-tauri/Cargo.lock \
  android/src-tauri/tauri.conf.json android/package.json android/package-lock.json \
  android/src-tauri/Cargo.toml android/src-tauri/Cargo.lock
git commit -m "release: apps v$version"
git tag -a "v$version" -m "English Tutor v$version"
echo
echo "Ready. Publish it with:"
echo "  git push origin HEAD v$version"
echo "Then, when the workflow finishes, review the draft in GitHub Releases and publish it."
