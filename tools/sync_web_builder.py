#!/usr/bin/env python3
"""Copy the pack templates into index.html so the browser builder stays in sync.

Run after editing anything in template/:  python3 tools/sync_web_builder.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "index.html"
BLOCKS = {
    "tpl-bp-manifest": ROOT / "template" / "BP" / "manifest.json",
    "tpl-rp-manifest": ROOT / "template" / "RP" / "manifest.json",
    "tpl-main-js": ROOT / "template" / "BP" / "scripts" / "main.js",
}


def main() -> None:
    html = BUILDER.read_text(encoding="utf-8")
    for block_id, source in BLOCKS.items():
        content = source.read_text(encoding="utf-8")
        # These sequences would end or confuse an HTML <script> block early.
        if re.search(r"</script|<!--", content, re.IGNORECASE):
            sys.exit(f"{source} contains '</script' or '<!--', which can't be embedded in index.html")
        pattern = re.compile(
            rf'(<script type="text/plain" id="{block_id}">\n).*?(</script>)', re.DOTALL
        )
        html, count = pattern.subn(lambda m: m.group(1) + content.rstrip("\n") + "\n" + m.group(2), html)
        if count != 1:
            sys.exit(f"Expected one block with id {block_id} in index.html, found {count}")
    BUILDER.write_text(html, encoding="utf-8")
    print(f"Updated {BUILDER.name} from template/")


if __name__ == "__main__":
    main()
