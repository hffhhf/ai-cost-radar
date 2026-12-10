#!/usr/bin/env python3
"""
Automated Maintenance, Quality Gate & Search Engine IndexNow Submitter.
Designed to run unattended via GitHub Actions (daily cloud cron) AND
local Antigravity Scheduled Automations.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
DATA_DIR = ROOT / "data"
LOGS_DIR = ROOT / "logs"
CONFIG_PATH = ROOT / "config" / "monetization.json"


def ping_indexnow(config: dict, new_urls: list[str]) -> str:
    """Submit newly discovered SEO pages to Bing / Yandex / IndexNow search engines."""
    if not new_urls:
        return "无新增模型URL，跳过 IndexNow 推送"

    site_url = (os.environ.get("SITE_URL") or config.get("site_url", "")).rstrip("/")
    key = config.get("indexnow_key", "").strip()
    if not site_url or "pages.dev" in site_url and os.environ.get("ENABLE_INDEXNOW") != "1":
        return f"检测到 {len(new_urls)} 个新页面（绑定正式线上域名后自动激活 IndexNow 秒级收录推送）"
    if not key:
        return "未配置 indexnow_key，跳过推送"

    host = site_url.replace("https://", "").replace("http://", "").split("/")[0]
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{site_url}/{key}.txt",
        "urlList": new_urls[:500],
    }
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": f"AICostRadar-Bot/1.0 (+{site_url}/)",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return f"IndexNow 推送成功 (HTTP {resp.status})，共推送 {len(new_urls[:500])} 个新页面"
    except urllib.error.URLError as exc:
        return f"IndexNow 推送暂缓 ({exc})"


def audit_build(config: dict) -> tuple[bool, list[str], int]:
    """Verify generated HTML pages, sitemap integrity, and monetization tags."""
    issues: list[str] = []
    required_files = [
        DIST_DIR / "index.html",
        DIST_DIR / "free-models" / "index.html",
        DIST_DIR / "privacy" / "index.html",
        DIST_DIR / "terms" / "index.html",
        DIST_DIR / "zh" / "index.html",
        DIST_DIR / "zh" / "free-models" / "index.html",
        DIST_DIR / "zh" / "privacy" / "index.html",
        DIST_DIR / "zh" / "terms" / "index.html",
        DIST_DIR / "sitemap.xml",
        DIST_DIR / "robots.txt",
        DIST_DIR / "assets" / "style.css",
        DIST_DIR / "assets" / "calculator.js",
    ]
    for path in required_files:
        if not path.exists() or path.stat().st_size == 0:
            issues.append(f"缺少关键构建产物: {path.relative_to(ROOT)}")

    sitemap_count = 0
    sitemap_path = DIST_DIR / "sitemap.xml"
    if sitemap_path.exists():
        try:
            tree = ET.parse(sitemap_path)
            sitemap_count = len(tree.getroot())
            if sitemap_count < 50:
                issues.append(f"Sitemap 页面数异常偏少: {sitemap_count}")
        except ET.ParseError as exc:
            issues.append(f"sitemap.xml XML 解析失败: {exc}")

    html_files = list(DIST_DIR.rglob("*.html"))
    if len(html_files) < 50:
        issues.append(f"生成的 HTML 页面总数不足 ({len(html_files)})")

    return (len(issues) == 0), issues, len(html_files)


def check_monetization_readiness(config: dict) -> list[str]:
    notes: list[str] = []
    affs_zh = config.get("affiliates_zh", {})
    default_zh_urls = {
        "https://cloud.tencent.com/act/cps",
        "https://www.aliyun.com/benefit/ambassador",
        "https://search.jd.com/Search?keyword=Mac%20mini%20M4%2024G",
    }
    unlinked_zh = [
        v.get("name", k)
        for k, v in affs_zh.items()
        if v.get("enabled") and v.get("url") in default_zh_urls
    ]
    if unlinked_zh:
        notes.append(
            "国内人民币返佣链接待填入你的专属推广链接（腾讯云推广者 / 阿里云云大使扫码 1 分钟可拿）："
            + "、".join(unlinked_zh)
        )
    elif affs_zh:
        notes.append("国内人民币返佣推广位已全部绑定你的专属追踪链接")

    affs = config.get("affiliates", {})
    default_urls = {
        "https://www.hostinger.com/vps-hosting",
        "https://www.digitalocean.com/products/gpu-droplets",
        "https://www.amazon.com/s?k=mac+mini+m4+pro+24gb",
    }
    unlinked = [
        v.get("name", k)
        for k, v in affs.items()
        if v.get("enabled") and v.get("url") in default_urls
    ]
    if unlinked:
        notes.append(
            "海外美元联盟链接当前为官方默认页（后续可按需替换）："
            + "、".join(unlinked)
        )
    else:
        notes.append("海外美元联盟推广位均已配置专属追踪链接")

    if not config.get("adsense_client_id"):
        notes.append("Google AdSense 尚未填写 Publisher ID（前期靠联盟高佣金变现，流量起量后填入自动开启全站广告与 ads.txt）")
    else:
        notes.append(f"Google AdSense 已启用 ({config['adsense_client_id']})")
    return notes


def sync_from_remote_before_build() -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true" or not (ROOT / ".git").exists():
        return
    remotes = subprocess.run(
        ["git", "remote"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout.strip()
    if remotes:
        subprocess.run(
            ["git", "pull", "--rebase", "--autostash", "-X", "theirs", "origin", "main"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )


def try_git_auto_push() -> str:
    git_dir = ROOT / ".git"
    if not git_dir.exists():
        return "本地尚未关联远程 GitHub 仓库（关联后每次巡检将自动推送到云端触发免费部署）"
    try:
        remotes = subprocess.run(
            ["git", "remote"], cwd=ROOT, capture_output=True, text=True, check=False
        ).stdout.strip()
        if not remotes:
            return "本地 Git 已初始化，尚未绑定 GitHub 远程地址（绑定后自动同步）"
        subprocess.run(["git", "add", "data/", "logs/"], cwd=ROOT, check=False)
        diff = subprocess.run(["git", "diff", "--staged", "--quiet"], cwd=ROOT, check=False)
        if diff.returncode != 0:
            subprocess.run(
                ["git", "commit", "-m", "chore(auto): scheduled pricing & SEO sync"],
                cwd=ROOT,
                check=False,
            )
        push = subprocess.run(["git", "push"], cwd=ROOT, capture_output=True, text=True, check=False)
        if push.returncode != 0:
            subprocess.run(
                ["git", "pull", "--rebase", "--autostash", "-X", "ours", "origin", "main"],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            push = subprocess.run(["git", "push"], cwd=ROOT, capture_output=True, text=True, check=False)
        if push.returncode == 0:
            return "已自动同步最新价格快照至远程 GitHub 仓库"
        return f"本地已提交，远程推送异常: {push.stderr.strip()[:120]}"
    except Exception as exc:
        return f"Git 同步跳过: {exc}"


def main() -> int:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    sync_from_remote_before_build()
    build_script = ROOT / "scripts" / "build_site.py"
    proc = subprocess.run(
        [sys.executable, str(build_script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err_report = (
            f"# 自动巡检失败告警 ({dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')})\n\n"
            f"```\n{proc.stdout}\n{proc.stderr}\n```\n"
        )
        (LOGS_DIR / "latest_report.md").write_text(err_report, encoding="utf-8")
        print(err_report, file=sys.stderr)
        return 1

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    changelog_path = DATA_DIR / "changelog.json"
    changelog = (
        json.loads(changelog_path.read_text(encoding="utf-8"))
        if changelog_path.exists()
        else {}
    )

    ok, issues, html_count = audit_build(config)
    indexnow_status = ping_indexnow(config, changelog.get("new_urls", []))
    monetization_notes = check_monetization_readiness(config)
    git_status = try_git_auto_push() if os.environ.get("GITHUB_ACTIONS") != "true" else "运行于 GitHub Actions 云端流水线"

    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report_lines = [
        f"# AI Cost Radar 自动化运维报告",
        f"- **巡检时间**: {now_str}",
        f"- **健康状态**: {'正常 (PASS)' if ok else '存在告警 (WARN)'}",
        f"- **实时收录模型数**: {changelog.get('total_models', 0)} 个（免费模型 {changelog.get('free_models', 0)} 个）",
        f"- **自动生成 SEO 落地页总数**: {html_count} 页（单模型计算器 {changelog.get('model_pages', 0)} 页 / 1v1 对比页 {changelog.get('compare_pages', 0)} 页 / 厂商与专题聚合页 {changelog.get('hub_pages', 0)} 页）",
        f"- **本次新增模型数**: {len(changelog.get('added_models', []))} 个",
        f"- **本次价格变动模型数**: {len(changelog.get('price_changes', []))} 个",
        f"- **搜索引擎主动推送**: {indexnow_status}",
        f"- **云端同步状态**: {git_status}",
        "",
        "## 变现配置状态",
        *[f"- {note}" for note in monetization_notes],
    ]
    if issues:
        report_lines.extend(["", "## 待修复问题", *[f"- {item}" for item in issues]])

    report_text = "\n".join(report_lines) + "\n"
    (LOGS_DIR / "latest_report.md").write_text(report_text, encoding="utf-8")
    print(report_text)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
