#!/usr/bin/env python3
"""Central cloud fleet monitor for all 6 GitHub Pages sites."""
from __future__ import annotations

import datetime as dt
import os
import sys
import time
import urllib.error
import urllib.request

SITES = [
    {
        "name": "ai-cost-radar (EN)",
        "url": "https://hffhhf.github.io/ai-cost-radar/",
        "markers": ["AI Cost Radar"],
    },
    {
        "name": "ai-cost-radar (ZH)",
        "url": "https://hffhhf.github.io/ai-cost-radar/zh/",
        "markers": ["5iuouy4w", "redirect=5333", "eeb151ea7798c3db31bbceec86cdeec9"],
    },
    {
        "name": "project-01-freelance-quote-kit",
        "url": "https://hffhhf.github.io/project-01-freelance-quote-kit/",
        "markers": ["5iuouy4w", "redirect=2446", "redirect=5333", "eeb151ea7798c3db31bbceec86cdeec9"],
    },
    {
        "name": "project-02-salary-tax-optimizer",
        "url": "https://hffhhf.github.io/project-02-salary-tax-optimizer/",
        "markers": ["5iuouy4w", "redirect=2446", "redirect=5333", "eeb151ea7798c3db31bbceec86cdeec9"],
    },
    {
        "name": "project-03-privacy-image-studio",
        "url": "https://hffhhf.github.io/project-03-privacy-image-studio/",
        "markers": ["5iuouy4w", "redirect=2446", "redirect=5333", "eeb151ea7798c3db31bbceec86cdeec9"],
    },
    {
        "name": "project-04-dev-regex-cron-hub",
        "url": "https://hffhhf.github.io/project-04-dev-regex-cron-hub/",
        "markers": ["5iuouy4w", "redirect=2446", "redirect=5333", "eeb151ea7798c3db31bbceec86cdeec9"],
    },
    {
        "name": "project-05-micro-saas-landing-kits",
        "url": "https://hffhhf.github.io/project-05-micro-saas-landing-kits/",
        "markers": ["5iuouy4w", "redirect=2446", "redirect=5333", "eeb151ea7798c3db31bbceec86cdeec9"],
    },
]


def check_site(site: dict) -> tuple[bool, str, str, str]:
    req = urllib.request.Request(
        site["url"],
        headers={"User-Agent": "CloudFleetMonitor/1.0 (+https://github.com/hffhhf/ai-cost-radar)"},
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            ms = f"{int((time.monotonic() - t0) * 1000)}ms"
            missing = [m for m in site["markers"] if m not in body]
            if resp.status != 200:
                return False, str(resp.status), ms, f"HTTP {resp.status}"
            if missing:
                return False, str(resp.status), ms, f"Missing: {', '.join(missing)}"
            return True, str(resp.status), ms, "OK"
    except urllib.error.URLError as exc:
        return False, "ERR", "-", str(exc)


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows = [
        f"## Cloud Fleet Health Dashboard ({now})",
        "",
        "| Site | Status | Latency | Monetization & Links |",
        "| :--- | :---: | :---: | :--- |",
    ]
    failed = 0
    for site in SITES:
        ok, status, ms, detail = check_site(site)
        icon = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        rows.append(f"| [{site['name']}]({site['url']}) | {icon} (`{status}`) | `{ms}` | {detail} |")

    report = "\n".join(rows) + "\n"
    print(report)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(report)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
