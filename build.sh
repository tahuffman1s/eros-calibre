#!/bin/sh
# Builds the calibre plugin zip: build/calibre-plugin/eros-ereader-<version>.zip
# (the build folder is not committed). Install it in calibre with
#   Preferences > Plugins > Load plugin from file
# or:  calibre-customize -a build/calibre-plugin/eros-ereader-<version>.zip
#   tools/calibre-plugin/build.sh [output-dir]
# The zip is reproducible: fixed file times and order.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/build}
mkdir -p "$out"
out=$(cd "$out" && pwd)
ver=$(python3 -I -c '
import re, sys
m = re.search(r"^\s*version = \((\d+), (\d+), (\d+)\)", open(sys.argv[1]).read(), re.M)
print(".".join(m.groups()))' "$here/__init__.py")
zip=$out/eros-ereader-$ver.zip
python3 -I - "$here" "$zip" <<'PY'
import sys, zipfile
here, dest = sys.argv[1:3]
files = ["__init__.py", "plugin-import-name-eros_ereader.txt"]
with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
    for name in files:
        zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, open(f"{here}/{name}", "rb").read())
PY
echo "$zip"
