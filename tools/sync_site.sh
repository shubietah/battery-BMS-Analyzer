#!/usr/bin/env bash
# After a release: put this app's chip table and version into the website (shubietah/shubietah) and merge it.
# Needs SITE_TOKEN = a fine-grained token with Contents + Pull requests read/write on shubietah/shubietah only
# (repository secret SITE_SYNC_TOKEN). Without it the step only warns, so releases never fail because of the site.
set -euo pipefail
if [ -z "${SITE_TOKEN:-}" ]; then
  echo "::warning::SITE_SYNC_TOKEN is not set: the website was not updated for this release"; exit 0
fi
here=$(cd "$(dirname "$0")/.." && pwd)
ver=$(tr -d '[:space:]' < "$here/VERSION")
work=$(mktemp -d)
python3 -I "$here/tools/export_web.py" --js > "$work/block.js"
git clone --quiet --depth 1 --filter=blob:none --sparse \
  "https://x-access-token:${SITE_TOKEN}@github.com/shubietah/shubietah.git" "$work/site"
cd "$work/site"
git sparse-checkout set kb-ref tools/tests tools/fwstudio
python3 -I "$here/tools/site_patch.py" "$work/site" "$work/block.js" "$ver"
if git diff --quiet; then echo "website already matches v$ver"; exit 0; fi
node tools/tests/bms_test.js          # the site's own BMS checks must pass before anything is pushed
branch="bms-app-sync/v$ver-$(date -u +%Y%m%d%H%M%S)"
git checkout --quiet -b "$branch"
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit --quiet -am "Battery BMS: chip table and version from desktop app v$ver"
git push --quiet origin "$branch"
export GH_TOKEN="$SITE_TOKEN"
body="Automatic sync from [battery-BMS-Analyzer v$ver](https://github.com/shubietah/battery-BMS-Analyzer/releases/tag/v$ver): the BMS_APP block in kb-ref/studio-bms.js (chip support table, desktop-app rows), tool_versions.js bms and the Firmware Studio cache version. Checked with node tools/tests/bms_test.js before the push."
pr=$(gh api repos/shubietah/shubietah/pulls -f title="Battery BMS: sync from desktop app v$ver" \
  -f head="$branch" -f base=main -f body="$body" --jq .number)
gh api -X PUT "repos/shubietah/shubietah/pulls/$pr/merge" -f merge_method=squash --jq .message
gh api -X DELETE "repos/shubietah/shubietah/git/refs/heads/$branch" || true
echo "website updated: https://github.com/shubietah/shubietah/pull/$pr"
