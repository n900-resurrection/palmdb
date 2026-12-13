#!/bin/bash
# Draw the icons of palmdb with ImageMagick: icon.png (256 px) and icons/48.png, icons/64.png (a handheld with a download arrow on the dark rounded square).
# The PNGs are committed; run this only to change the design. Run on the host (see mk/app.mk).
set -euo pipefail
cd "$(dirname "$0")"
convert() { command convert +set date:create +set date:modify -define png:exclude-chunk=date,time "$@"; }
mkdir -p icons
convert -size 256x256 xc:none -fill '#26323f' -draw 'roundrectangle 8,8 247,247 44,44' \
  -fill '#e8eef5' -draw 'roundrectangle 62,30 194,226 22,22' -fill '#26323f' -draw 'roundrectangle 76,48 180,182 6,6' \
  -draw 'circle 128,204 128,213' \
  -fill '#f28c1e' -draw 'rectangle 114,66 142,120' -draw 'polygon 86,116 170,116 128,162' \
  icon.png
for s in 64 48; do convert icon.png -resize ${s}x${s} icons/$s.png; done
