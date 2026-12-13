#!/usr/bin/env sh
# Rebuild project-tracker/dashboard.html after every commit, merge, pull and checkout.
# Run once per clone:  sh scripts/install-tracker-hooks.sh
# Appends to existing hooks instead of replacing them.
set -e
HOOKS="$(git rev-parse --git-path hooks)"
mkdir -p "$HOOKS"
for h in post-commit post-merge post-checkout post-rewrite; do
  f="$HOOKS/$h"
  if [ ! -f "$f" ]; then
    printf '#!/usr/bin/env sh\n' > "$f"
  fi
  if ! grep -q "project-tracker/build.py" "$f"; then
    printf '\n# project tracker\npython3 project-tracker/build.py >/dev/null 2>&1 || true\n' >> "$f"
  fi
  chmod +x "$f"
done
echo "Tracker hooks installed in $HOOKS"
