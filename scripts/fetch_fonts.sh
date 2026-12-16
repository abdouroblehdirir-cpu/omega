#!/usr/bin/env bash
# Downloads the self-hosted font files used by OMEGA (all SIL Open Font License).
# Fonts are committed in src/assets/fonts for local development; this script lets a
# clean checkout / CI runner restore them before `npm run build`.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p src/assets/fonts
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
fetch_font() {
  local out="$1" url="$2"
  if [ -s "src/assets/fonts/$out" ]; then
    echo "font present: $out"
  else
    curl -fsSL -A "$UA" -o "src/assets/fonts/$out" "$url"
    echo "font fetched: $out"
  fi
}
fetch_font fraunces-latin.woff2 "https://fonts.gstatic.com/s/fraunces/v40/6NU78FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0KxC9TeA.woff2"
fetch_font fraunces-italic-latin.woff2 "https://fonts.gstatic.com/s/fraunces/v40/6NU58FyLNQOQZAnv9ZwNjucMHVn85Ni7emAe9lKqZTnbB-gzTK0K1ChjeveQ.woff2"
fetch_font manrope-latin.woff2 "https://fonts.gstatic.com/s/manrope/v23/xn7gYHE41ni1AdIRggexSg.woff2"
fetch_font jetbrainsmono-latin.woff2 "https://fonts.gstatic.com/s/jetbrainsmono/v24/tDbV2o-flEEny0FZhsfKu5WU4xD7OwE.woff2"
