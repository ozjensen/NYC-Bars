#!/bin/bash
# Builds the folder that is published as the owner's private preview: a copy of site/ plus two
# preview-only files (a bar at the foot of the page to switch looks and open other sets).
# Usage: research/preview/make_preview.sh <output folder>
# Nothing here ships: site/ is never changed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
site="$here/../../site"
out="${1:?give an output folder}"
have="$(sha256sum "$site/js/theme.js" | cut -d' ' -f1)"
want="$(cat "$here/theme_base.sha256")"
if [ "$have" != "$want" ]; then
  echo "site/js/theme.js has changed since the preview copy was made: bring research/preview/theme.js" >&2
  echo "up to date with it, then write the new hash to research/preview/theme_base.sha256." >&2
  exit 1
fi
rm -rf "$out"
cp -r "$site" "$out"
cp "$here/preview.js" "$out/js/preview.js"
cp "$here/theme.js" "$out/js/theme.js"
python3 - "$out/index.html" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1]); s = p.read_text()
tag = '  <script src="js/preview.js" defer></script>\n'
assert s.count("</body>") == 1 and "js/preview.js" not in s
p.write_text(s.replace("</body>", tag + "</body>"))
PY
echo "preview folder: $out ($(find "$out" -type f | wc -l) files)"
