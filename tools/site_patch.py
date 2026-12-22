#!/usr/bin/env python3
"""Apply the desktop app's data to a checkout of the website repo (shubietah/shubietah). Run by the website repo's "Battery BMS app sync" workflow.

  python3 tools/site_patch.py <site checkout> <block.js from export_web.py --js> <version>

Changes only: the /*BMS_APP_BEGIN*/../*BMS_APP_END*/ block in kb-ref/studio-bms.js, the bms entry in tool_versions.js,
the version badge of the Battery BMS Analyzer card (id "bms") in site_config.js, and the cache-busting V in
kb-ref/fwstudio.js (only when the block changed)."""
import re
import sys
import time


def main(site, block_file, version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("bad version %r" % version)
    block = open(block_file, encoding="utf-8").read().strip()
    if not (block.startswith("/*BMS_APP_BEGIN*/") and block.endswith("/*BMS_APP_END*/")):
        raise SystemExit("block.js is not an export_web.py --js block")
    p = site + "/kb-ref/studio-bms.js"
    s = open(p, encoding="utf-8").read()
    a, b = s.find("/*BMS_APP_BEGIN*/"), s.find("/*BMS_APP_END*/")
    if a < 0 or b < a:
        raise SystemExit("studio-bms.js has no BMS_APP block")
    new = s[:a] + block + s[b + len("/*BMS_APP_END*/"):]
    new = new.replace('"no documented reset here"', '"reference only"')
    changed = new != s
    if changed:
        open(p, "w", encoding="utf-8").write(new)
    p = site + "/tool_versions.js"
    s = open(p, encoding="utf-8").read()
    s2, n = re.subn(r'(\bbms:\s*")[^"]*(")', r"\g<1>%s\g<2>" % version, s, count=1)
    if n != 1:
        raise SystemExit("tool_versions.js has no bms entry")
    if s2 != s:
        open(p, "w", encoding="utf-8").write(s2)
    p = site + "/site_config.js"
    s = open(p, encoding="utf-8").read()
    s3, n = re.subn(r'("id": "bms",(?:\n[^\n]*){0,6}?\n\s*"ver": ")[^"]*(")', r"\g<1>%s\g<2>" % version, s, count=1)
    if n != 1:
        raise SystemExit("site_config.js has no Battery BMS Analyzer card (id bms) with a ver")
    if s3 != s:
        open(p, "w", encoding="utf-8").write(s3)
        changed_cfg = True
    else:
        changed_cfg = False
    if changed:
        p = site + "/kb-ref/fwstudio.js"
        s = open(p, encoding="utf-8").read()
        s2, n = re.subn(r'\bconst V="\d+"', 'const V="%s"' % time.strftime("%y%m%d%H", time.gmtime()), s, count=1)
        if n != 1:
            raise SystemExit("fwstudio.js has no cache version V")
        open(p, "w", encoding="utf-8").write(s2)
    print("site patched" if changed or changed_cfg or s2 != s else "site already up to date")


if __name__ == "__main__":
    main(*sys.argv[1:4])
