#!/usr/bin/env python3
"""
AI Cost Radar — Zero-Dependency Programmatic SEO Static Site Generator.
Fetches live global LLM API pricing, detects new model launches & price drops,
and compiles 500+ interactive SEO calculator pages, comparison hubs, sitemaps,
JSON-LD rich schemas, and affiliate/AdSense monetization slots.
"""
from __future__ import annotations

import datetime as dt
import html
import itertools
import json
import os
import re
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "monetization.json"
DATA_DIR = ROOT / "data"
DIST_DIR = ROOT / "dist"
API_URL = "https://openrouter.ai/api/v1/models"

PRIORITY_VENDORS = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google",
    "deepseek": "DeepSeek",
    "qwen": "Qwen",
    "meta-llama": "Meta Llama",
    "meta": "Meta",
    "mistralai": "Mistral AI",
    "x-ai": "xAI",
    "minimax": "MiniMax",
    "cohere": "Cohere",
    "moonshotai": "Moonshot Kimi",
    "z-ai": "Zhipu GLM",
    "amazon": "Amazon Nova",
    "microsoft": "Microsoft",
    "nvidia": "NVIDIA",
}

OPEN_WEIGHT_VENDORS = {
    "deepseek",
    "qwen",
    "meta-llama",
    "meta",
    "mistralai",
    "microsoft",
    "nvidia",
    "moonshotai",
    "z-ai",
    "google",
}


def slugify(value: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return re.sub(r"-{2,}", "-", s)


def fmt_price(per_m: float, lang: str = "en") -> str:
    if per_m == 0:
        return "$0.00 (免费)" if lang == "zh" else "$0.00 (Free)"
    if per_m < 0.01:
        return f"${per_m:.4f}"
    if per_m < 1.0:
        return f"${per_m:.3f}".rstrip("0").rstrip(".")
    return f"${per_m:.2f}"


def fmt_ctx(ctx: int) -> str:
    if not ctx or ctx <= 0:
        return "N/A"
    if ctx >= 1_000_000:
        val = ctx / 1_000_000 if ctx % 1_000_000 == 0 else ctx / 1_048_576
        return f"{val:.1f}M".replace(".0M", "M")
    if ctx >= 1000:
        return f"{round(ctx / 1024)}K"
    return str(ctx)


def detect_params_b(model_id: str, name: str, desc: str) -> float | None:
    text = f"{model_id} {name}"
    match = re.search(r"(?:^|[^a-z0-9])(\d+(?:\.\d+)?)b(?:[^a-z0-9]|$)", text.lower())
    if match:
        val = float(match.group(1))
        if 0.5 <= val <= 2000:
            return val
    match_desc = re.search(r"(\d+(?:\.\d+)?)\s*billion[- ]parameter", desc.lower())
    if match_desc:
        val = float(match_desc.group(1))
        if 0.5 <= val <= 2000:
            return val
    return None


def estimate_vram(params_b: float | None, vendor: str) -> dict | None:
    if not params_b and vendor not in OPEN_WEIGHT_VENDORS:
        return None
    if not params_b:
        return None
    q4 = round(params_b * 0.62 + 1.5, 1)
    q8 = round(params_b * 1.12 + 2.0, 1)
    fp16 = round(params_b * 2.15 + 2.5, 1)
    if q4 <= 16:
        tier = "Runs smoothly on 16GB–24GB Unified Memory (Mac Mini M4) or single RTX 4070/4090."
        tier_zh = "可在 16GB–24GB 统一内存（如 Mac mini M4）或单张 RTX 4070 / 4090 显卡上流畅本地部署运行。"
    elif q4 <= 48:
        tier = "Fits on 48GB–64GB Mac Studio / MacBook Pro or dual 24GB GPUs / single A6000."
        tier_zh = "适合 48GB–64GB Mac Studio / MacBook Pro，或双卡 24GB 显卡 / 单张 A6000 工作站本地部署。"
    else:
        tier = "Requires multi-GPU server (2×–8× A100/H100) or high-memory Mac Studio Ultra."
        tier_zh = "需多卡 GPU 服务器（2×–8× A100 / H100）或大内存 Mac Studio Ultra 部署，中小团队建议直接租用云端 GPU 或调用 API。"
    return {
        "params_b": params_b,
        "q4_gb": q4,
        "q8_gb": q8,
        "fp16_gb": fp16,
        "hardware_note": tier,
        "hardware_note_zh": tier_zh,
    }


def fetch_raw_models() -> list[dict]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    snapshot_file = DATA_DIR / "raw_openrouter.json"
    req = urllib.request.Request(
        API_URL,
        headers={"User-Agent": "AICostRadar-SSG/1.0 (+https://ai-cost-radar.pages.dev)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            models = payload.get("data", [])
            if models:
                snapshot_file.write_text(json.dumps(models, indent=2), encoding="utf-8")
                return models
    except Exception as exc:
        print(f"[WARN] Live fetch fallback triggered: {exc}")
    if snapshot_file.exists():
        return json.loads(snapshot_file.read_text(encoding="utf-8"))
    raise RuntimeError("Cannot fetch model data and no cached snapshot exists.")


def normalize_models(raw_models: list[dict]) -> list[dict]:
    cleaned: list[dict] = []
    seen_slugs: set[str] = set()

    for item in raw_models:
        mid = item.get("id", "").strip()
        if not mid or mid in {"openrouter/auto", "openrouter/bodybuilder"}:
            continue
        pricing = item.get("pricing") or {}
        try:
            p_in = float(pricing.get("prompt", "0") or 0) * 1_000_000
            p_out = float(pricing.get("completion", "0") or 0) * 1_000_000
            p_cache = float(pricing.get("input_cache_read", "0") or 0) * 1_000_000
        except (TypeError, ValueError):
            continue

        if p_in < 0 or p_out < 0:
            continue

        vendor_key = mid.split("/")[0].lower() if "/" in mid else "other"
        vendor_name = PRIORITY_VENDORS.get(
            vendor_key, vendor_key.replace("-", " ").title()
        )
        raw_name = item.get("name", mid).strip()
        short_name = raw_name.split(":", 1)[1].strip() if ":" in raw_name else raw_name

        slug = slugify(mid.replace(":", "-"))
        if not slug or slug in seen_slugs:
            continue
        seen_slugs.add(slug)

        ctx = int(item.get("context_length") or 0)
        arch = item.get("architecture") or {}
        modality = arch.get("modality") or "text->text"
        desc = (item.get("description") or "").strip()
        clean_desc = re.sub(r"\s+", " ", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", desc))
        if len(clean_desc) > 320:
            clean_desc = clean_desc[:317].rsplit(" ", 1)[0] + "..."

        is_free = (p_in == 0.0 and p_out == 0.0)
        blended = round(p_in * 0.75 + p_out * 0.25, 6)
        params_b = detect_params_b(mid, raw_name, desc)
        vram = estimate_vram(params_b, vendor_key)

        priority_score = (
            (100 if vendor_key in PRIORITY_VENDORS else 20)
            + (15 if not mid.endswith((":free", ":tee", ":extended")) else 0)
            + (10 if ctx >= 128000 else 0)
            + (int(item.get("created") or 0) / 1e8)
        )

        cleaned.append(
            {
                "id": mid,
                "slug": slug,
                "name": raw_name,
                "short_name": short_name,
                "vendor_key": vendor_key,
                "vendor_name": vendor_name,
                "context_length": ctx,
                "context_label": fmt_ctx(ctx),
                "modality": modality,
                "input_per_m": round(p_in, 6),
                "output_per_m": round(p_out, 6),
                "cache_per_m": round(p_cache, 6),
                "blended_per_m": blended,
                "is_free": is_free,
                "description": clean_desc
                or f"{raw_name} by {vendor_name} with {fmt_ctx(ctx)} token context window.",
                "created": int(item.get("created") or 0),
                "vram": vram,
                "priority_score": round(priority_score, 4),
            }
        )

    cleaned.sort(key=lambda m: (-m["priority_score"], m["blended_per_m"]))
    return cleaned


def compute_changelog(models: list[dict], site_url: str) -> dict:
    prev_path = DATA_DIR / "models_normalized.json"
    prev_map: dict[str, dict] = {}
    if prev_path.exists():
        try:
            for m in json.loads(prev_path.read_text(encoding="utf-8")):
                prev_map[m["slug"]] = m
        except Exception:
            prev_map = {}

    added: list[dict] = []
    price_changes: list[dict] = []
    new_urls: list[str] = []

    for m in models:
        old = prev_map.get(m["slug"])
        if not old:
            if prev_map:
                added.append({"slug": m["slug"], "name": m["name"], "input_per_m": m["input_per_m"], "output_per_m": m["output_per_m"]})
                new_urls.append(f"{site_url}/model/{m['slug']}/")
                new_urls.append(f"{site_url}/zh/model/{m['slug']}/")
        else:
            if abs(old["input_per_m"] - m["input_per_m"]) > 1e-6 or abs(old["output_per_m"] - m["output_per_m"]) > 1e-6:
                price_changes.append(
                    {
                        "slug": m["slug"],
                        "name": m["name"],
                        "old_in": old["input_per_m"],
                        "new_in": m["input_per_m"],
                        "old_out": old["output_per_m"],
                        "new_out": m["output_per_m"],
                    }
                )

    prev_path.write_text(json.dumps(models, indent=2), encoding="utf-8")
    return {
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "added_models": added[:30],
        "price_changes": price_changes[:30],
        "new_urls": new_urls,
    }


def select_comparison_pairs(models: list[dict]) -> list[tuple[dict, dict]]:
    """Pick ~120 high-search-intent head-to-head model comparison pairs."""
    paid_primary = [
        m
        for m in models
        if not m["is_free"]
        and ":" not in m["id"]
        and m["vendor_key"] in PRIORITY_VENDORS
    ]
    per_vendor: dict[str, list[dict]] = {}
    for m in paid_primary:
        bucket = per_vendor.setdefault(m["vendor_key"], [])
        if len(bucket) < 3:
            bucket.append(m)

    candidates: list[dict] = []
    for v_models in per_vendor.values():
        candidates.extend(v_models)
    candidates = candidates[:18]

    pairs: list[tuple[dict, dict]] = []
    for a, b in itertools.combinations(candidates, 2):
        if a["vendor_key"] == b["vendor_key"] and len(pairs) > 80:
            continue
        pairs.append((a, b))
        if len(pairs) >= 120:
            break
    return pairs


def render_adsense_head(config: dict) -> str:
    cid = (config.get("adsense_client_id") or "").strip()
    if not cid:
        return ""
    esc = html.escape(cid)
    return (
        f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={esc}" '
        f'crossorigin="anonymous"></script>'
    )


def render_ad_slot(config: dict, slot_key: str) -> str:
    cid = (config.get("adsense_client_id") or "").strip()
    slot = (config.get(slot_key) or "").strip()
    if not cid or not slot:
        return ""
    return f"""
    <div class="ad-container" aria-label="Sponsored Advertisement">
      <ins class="adsbygoogle"
           style="display:block"
           data-ad-client="{html.escape(cid)}"
           data-ad-slot="{html.escape(slot)}"
           data-ad-format="auto"
           data-full-width-responsive="true"></ins>
      <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
    </div>
    """


def render_affiliate_cards(config: dict, highlight_local: bool = False, lang: str = "en") -> str:
    if lang == "zh":
        affs = config.get("affiliates_zh") or config.get("affiliates") or {}
        order = (
            ["jd_hardware", "tencent_cloud", "aliyun_ai"]
            if highlight_local
            else ["tencent_cloud", "aliyun_ai", "jd_hardware"]
        )
        sec_title = "降低每月大模型算力与服务器成本"
        disc_html = '精选云算力与硬件特惠 · <a href="/zh/terms/#affiliate-disclosure">合作声明</a>'
    else:
        affs = config.get("affiliates") or {}
        order = (
            ["local_hardware", "ai_vps", "developer_cloud"]
            if highlight_local
            else ["ai_vps", "developer_cloud", "local_hardware"]
        )
        sec_title = "Cut Your Monthly AI Infrastructure Bill"
        disc_html = 'Partner Recommendations · <a href="/terms/#affiliate-disclosure">Disclosure</a>'

    cards: list[str] = []
    for key in order:
        item = affs.get(key)
        if not item or not item.get("enabled"):
            continue
        cards.append(
            f"""
            <a class="aff-card" href="{html.escape(item['url'])}" target="_blank" rel="sponsored noopener noreferrer">
              <span class="aff-badge">{html.escape(item.get('badge', 'Recommended'))}</span>
              <h3>{html.escape(item['headline'])}</h3>
              <p>{html.escape(item['description'])}</p>
              <span class="aff-cta">{html.escape(item.get('cta_text', 'Learn More →'))}</span>
            </a>
            """
        )
    if not cards:
        return ""
    return f"""
    <section class="section aff-section">
      <div class="section-head">
        <h2>{sec_title}</h2>
        <span class="disclosure-pill">{disc_html}</span>
      </div>
      <div class="aff-grid">
        {''.join(cards)}
      </div>
    </section>
    """


def render_layout(
    *,
    title: str,
    description: str,
    canonical_path: str,
    body_html: str,
    config: dict,
    updated_at: str,
    json_ld: list[dict] | None = None,
    lang: str = "en",
) -> str:
    site_name = config.get("site_name", "AI Cost Radar")
    site_url = (os.environ.get("SITE_URL") or config.get("site_url", "https://hffhhf.github.io/ai-cost-radar")).rstrip("/")
    canonical = f"{site_url}{canonical_path}"
    if lang == "zh":
        en_path = "/" if canonical_path == "/zh/" else canonical_path[3:]
        zh_path = canonical_path
        html_lang = "zh-CN"
        home_href = "/zh/"
        nav_html = (
            f'<a href="/zh/">全部模型</a>'
            f'<a href="/zh/free-models/">免费大模型 API</a>'
            f'<a href="/zh/#comparisons">1v1 价格对比</a>'
            f'<a class="lang-switch" href="{en_path}">English</a>'
        )
        footer_tagline = "每日自动同步全球大模型 API Token 价格与本地部署显存回本计算器。"
        footer_note = f"最新实时价格同步：{html.escape(updated_at)} · 站内部分云服务与硬件链接为合作伙伴推广链接，不会增加你的购买成本。"
        footer_links = (
            f'<a href="/zh/">价格计算器</a>'
            f'<a href="/zh/free-models/">免费 API</a>'
            f'<a href="/zh/privacy/">隐私政策</a>'
            f'<a href="/zh/terms/">条款与声明</a>'
            f'<a href="{en_path}">English</a>'
            f'<a href="/sitemap.xml">Sitemap</a>'
        )
    else:
        en_path = canonical_path
        zh_path = "/zh/" if canonical_path == "/" else f"/zh{canonical_path}"
        html_lang = "en"
        home_href = "/"
        nav_html = (
            f'<a href="/">All Models</a>'
            f'<a href="/free-models/">Free LLM APIs</a>'
            f'<a href="/#comparisons">1v1 Comparisons</a>'
            f'<a class="lang-switch" href="{zh_path}">中文版</a>'
        )
        footer_tagline = "Automated daily LLM API token pricing &amp; self-host VRAM break-even calculators."
        footer_note = f"Last live data sync: {html.escape(updated_at)} · Some links on this site are affiliate partner links that support free daily updates at no extra cost to you."
        footer_links = (
            f'<a href="/">Calculator</a>'
            f'<a href="/free-models/">Free APIs</a>'
            f'<a href="/privacy/">Privacy Policy</a>'
            f'<a href="/terms/">Terms &amp; Disclosure</a>'
            f'<a href="{zh_path}">中文版</a>'
            f'<a href="/sitemap.xml">Sitemap</a>'
        )

    depth = len([seg for seg in canonical_path.strip("/").split("/") if seg])
    rel_prefix = "." if depth == 0 else "/".join([".."] * depth)
    ld_scripts = ""
    if json_ld:
        ld_scripts = "\n".join(
            f'<script type="application/ld+json">{json.dumps(obj, ensure_ascii=False)}</script>'
            for obj in json_ld
        )

    raw_html = f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <link rel="canonical" href="{html.escape(canonical)}">
  <link rel="alternate" hreflang="en" href="{html.escape(site_url + en_path)}">
  <link rel="alternate" hreflang="zh-CN" href="{html.escape(site_url + zh_path)}">
  <link rel="alternate" hreflang="x-default" href="{html.escape(site_url + en_path)}">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:url" content="{html.escape(canonical)}">
  <meta property="og:site_name" content="{html.escape(site_name)}">
  <meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">
  <link rel="stylesheet" href="/assets/style.css">
  {render_adsense_head(config)}
  {ld_scripts}
</head>
<body>
  <header class="topbar">
    <div class="container topbar-inner">
      <a class="brand" href="{home_href}">
        <span class="brand-dot"></span>
        <strong>{html.escape(site_name)}</strong>
      </a>
      <nav class="nav">
        {nav_html}
      </nav>
    </div>
  </header>

  <main class="container">
    {render_ad_slot(config, "adsense_slot_top")}
    {body_html}
    {render_ad_slot(config, "adsense_slot_bottom")}
  </main>

  <footer class="footer">
    <div class="container footer-inner">
      <div>
        <strong>{html.escape(site_name)}</strong> — {footer_tagline}
        <div class="muted">{footer_note}</div>
      </div>
      <div class="footer-links">
        {footer_links}
      </div>
    </div>
  </footer>
  <script src="/assets/calculator.js" defer></script>
</body>
</html>
"""
    return re.sub(
        r'\b(href|src)="/(?!/)(.*?)"',
        lambda m: f'{m.group(1)}="{rel_prefix}/{m.group(2)}"',
        raw_html,
    )


def write_assets() -> None:
    assets_dir = DIST_DIR / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    css = """
:root {
  --bg: #0b1020;
  --surface: #121931;
  --surface-2: #182242;
  --border: #26335d;
  --text: #eef2ff;
  --muted: #9aa8d1;
  --accent: #38bdf8;
  --accent-2: #22c55e;
  --warn: #fbbf24;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.container { max-width: 1160px; margin: 0 auto; padding: 0 20px; }
.topbar {
  position: sticky; top: 0; z-index: 20;
  background: rgba(11, 16, 32, 0.92);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border);
}
.topbar-inner { display: flex; align-items: center; justify-content: space-between; height: 60px; }
.brand { display: inline-flex; align-items: center; gap: 10px; color: var(--text); font-size: 1.1rem; text-decoration: none !important; }
.brand-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent-2); box-shadow: 0 0 10px var(--accent-2); }
.nav { display: flex; align-items: center; gap: 18px; font-size: 0.94rem; }
.nav a { color: var(--muted); }
.nav a:hover { color: var(--text); text-decoration: none; }
.nav a.lang-switch { border: 1px solid var(--border); padding: 3px 10px; border-radius: 999px; color: var(--accent); font-weight: 600; font-size: 0.84rem; }
.nav a.lang-switch:hover { border-color: var(--accent); }
.hero { padding: 36px 0 22px; }
.pill {
  display: inline-block; padding: 4px 12px; border-radius: 999px;
  background: rgba(56, 189, 248, 0.14); color: var(--accent);
  font-size: 0.8rem; font-weight: 600; margin-bottom: 10px;
}
.hero h1 { margin: 0 0 10px; font-size: clamp(1.75rem, 3.2vw, 2.5rem); line-height: 1.22; }
.hero p { margin: 0; color: var(--muted); max-width: 780px; font-size: 1.03rem; }
.section { margin: 28px 0; }
.section-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 14px; }
.section-head h2 { margin: 0; font-size: 1.32rem; }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 22px;
}
.calc-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; }
.field label { display: block; font-size: 0.84rem; color: var(--muted); margin-bottom: 6px; }
.field input, .field select {
  width: 100%; padding: 10px 12px; border-radius: 9px;
  border: 1px solid var(--border); background: var(--bg); color: var(--text);
  font-size: 0.98rem;
}
.presets { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
.preset-btn {
  background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
  padding: 6px 12px; border-radius: 8px; cursor: pointer; font-size: 0.84rem;
}
.preset-btn:hover { border-color: var(--accent); }
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin-top: 18px; }
.kpi { background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }
.kpi .kpi-label { font-size: 0.8rem; color: var(--muted); }
.kpi .kpi-val { font-size: 1.55rem; font-weight: 700; margin-top: 4px; color: var(--accent); }
.kpi .kpi-val.green { color: var(--accent-2); }
.table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 14px; background: var(--surface); }
table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
th, td { padding: 12px 14px; text-align: left; border-bottom: 1px solid var(--border); }
th { background: var(--surface-2); color: var(--muted); font-weight: 600; white-space: nowrap; }
tr:hover td { background: rgba(56, 189, 248, 0.05); }
.badge-free { background: rgba(34, 197, 94, 0.16); color: var(--accent-2); padding: 2px 8px; border-radius: 99px; font-size: 0.76rem; font-weight: 600; }
.aff-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }
.aff-card {
  display: flex; flex-direction: column; justify-content: space-between;
  background: linear-gradient(155deg, #152246, #111830);
  border: 1px solid #2e437c; border-radius: 14px; padding: 20px;
  color: var(--text); text-decoration: none !important; transition: transform 0.15s, border-color 0.15s;
}
.aff-card:hover { transform: translateY(-2px); border-color: var(--accent); }
.aff-badge { align-self: flex-start; font-size: 0.74rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; padding: 3px 9px; border-radius: 99px; background: rgba(34, 197, 94, 0.18); color: var(--accent-2); margin-bottom: 10px; }
.aff-card h3 { margin: 0 0 8px; font-size: 1.06rem; line-height: 1.35; }
.aff-card p { margin: 0 0 14px; font-size: 0.88rem; color: var(--muted); }
.aff-cta { font-weight: 600; font-size: 0.9rem; color: var(--accent); }
.disclosure-pill { font-size: 0.8rem; color: var(--muted); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { background: var(--surface); border: 1px solid var(--border); padding: 6px 12px; border-radius: 999px; font-size: 0.85rem; color: var(--text); }
.chip:hover { border-color: var(--accent); text-decoration: none; }
.faq-item { border-bottom: 1px solid var(--border); padding: 14px 0; }
.faq-item:last-child { border-bottom: 0; }
.faq-item h3 { margin: 0 0 6px; font-size: 1rem; }
.faq-item p { margin: 0; color: var(--muted); font-size: 0.93rem; }
.muted { color: var(--muted); font-size: 0.85rem; }
.search-bar { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 14px; }
.search-bar input { flex: 1; min-width: 220px; padding: 11px 14px; border-radius: 10px; border: 1px solid var(--border); background: var(--surface); color: var(--text); font-size: 0.96rem; }
.footer { border-top: 1px solid var(--border); margin-top: 48px; padding: 28px 0 38px; font-size: 0.88rem; }
.footer-inner { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 18px; }
.footer-links { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; }
@media (max-width: 640px) {
  .topbar-inner { height: auto; padding: 12px 0; flex-direction: column; gap: 8px; }
}
""".strip()
    (assets_dir / "style.css").write_text(css + "\n", encoding="utf-8")

    js = """
(function () {
  function fmtUSD(n) {
    if (n === 0) return "$0.00";
    if (n < 0.01) return "$" + n.toFixed(4);
    if (n < 10) return "$" + n.toFixed(2);
    return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function updateSingleCalc() {
    var box = document.getElementById("single-calc");
    if (!box) return;
    var pIn = parseFloat(box.dataset.in || "0");
    var pOut = parseFloat(box.dataset.out || "0");
    var reqDay = parseFloat(document.getElementById("sc-reqs").value || "0");
    var tokIn = parseFloat(document.getElementById("sc-in").value || "0");
    var tokOut = parseFloat(document.getElementById("sc-out").value || "0");

    var dailyCost = (reqDay * tokIn / 1e6) * pIn + (reqDay * tokOut / 1e6) * pOut;
    var monthlyCost = dailyCost * 30;
    var per1k = ((1000 * tokIn / 1e6) * pIn) + ((1000 * tokOut / 1e6) * pOut);

    document.getElementById("sc-res-month").textContent = fmtUSD(monthlyCost);
    document.getElementById("sc-res-day").textContent = fmtUSD(dailyCost);
    document.getElementById("sc-res-1k").textContent = fmtUSD(per1k);
  }

  function updateCompareCalc() {
    var box = document.getElementById("compare-calc");
    if (!box) return;
    var aIn = parseFloat(box.dataset.ain || "0");
    var aOut = parseFloat(box.dataset.aout || "0");
    var bIn = parseFloat(box.dataset.bin || "0");
    var bOut = parseFloat(box.dataset.bout || "0");
    var nameA = box.dataset.aname || "Model A";
    var nameB = box.dataset.bname || "Model B";

    var reqDay = parseFloat(document.getElementById("cc-reqs").value || "0");
    var tokIn = parseFloat(document.getElementById("cc-in").value || "0");
    var tokOut = parseFloat(document.getElementById("cc-out").value || "0");

    var mA = ((reqDay * tokIn / 1e6) * aIn + (reqDay * tokOut / 1e6) * aOut) * 30;
    var mB = ((reqDay * tokIn / 1e6) * bIn + (reqDay * tokOut / 1e6) * bOut) * 30;

    document.getElementById("cc-res-a").textContent = fmtUSD(mA);
    document.getElementById("cc-res-b").textContent = fmtUSD(mB);
    var diff = Math.abs(mA - mB);
    var winner = mA < mB ? nameA : (mB < mA ? nameB : "Tie");
    var isZh = document.documentElement.lang && document.documentElement.lang.indexOf("zh") === 0;
    if (isZh) {
      document.getElementById("cc-res-save").textContent = winner === "Tie" ? "$0.00（价格持平）" : ("选 " + winner + " 每月省 " + fmtUSD(diff));
    } else {
      document.getElementById("cc-res-save").textContent = winner === "Tie" ? "$0.00" : (fmtUSD(diff) + "/mo with " + winner);
    }
  }

  function updateGlobalCalc() {
    var table = document.getElementById("models-table");
    if (!table) return;
    var reqDayEl = document.getElementById("gc-reqs");
    var tokInEl = document.getElementById("gc-in");
    var tokOutEl = document.getElementById("gc-out");
    var searchEl = document.getElementById("model-search");
    var reqDay = reqDayEl ? parseFloat(reqDayEl.value || "1000") : 1000;
    var tokIn = tokInEl ? parseFloat(tokInEl.value || "1200") : 1200;
    var tokOut = tokOutEl ? parseFloat(tokOutEl.value || "400") : 400;
    var q = searchEl ? searchEl.value.trim().toLowerCase() : "";

    var rows = table.querySelectorAll("tbody tr");
    rows.forEach(function (tr) {
      var pIn = parseFloat(tr.dataset.in || "0");
      var pOut = parseFloat(tr.dataset.out || "0");
      var monthly = ((reqDay * tokIn / 1e6) * pIn + (reqDay * tokOut / 1e6) * pOut) * 30;
      var cell = tr.querySelector(".est-month");
      if (cell) cell.textContent = fmtUSD(monthly);
      if (q) {
        var hay = (tr.dataset.search || "").toLowerCase();
        tr.style.display = hay.indexOf(q) !== -1 ? "" : "none";
      } else {
        tr.style.display = "";
      }
    });
  }

  document.addEventListener("input", function (e) {
    if (e.target.closest("#single-calc")) updateSingleCalc();
    if (e.target.closest("#compare-calc")) updateCompareCalc();
    if (e.target.closest("#global-calc") || e.target.id === "model-search") updateGlobalCalc();
  });

  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".preset-btn");
    if (!btn) return;
    var prefix = btn.dataset.prefix;
    document.getElementById(prefix + "-reqs").value = btn.dataset.reqs;
    document.getElementById(prefix + "-in").value = btn.dataset.in;
    document.getElementById(prefix + "-out").value = btn.dataset.out;
    updateSingleCalc();
    updateCompareCalc();
    updateGlobalCalc();
  });

  updateSingleCalc();
  updateCompareCalc();
  updateGlobalCalc();
})();
""".strip()
    (assets_dir / "calculator.js").write_text(js + "\n", encoding="utf-8")


def build_model_page(
    model: dict,
    alternatives: list[dict],
    comparisons: list[tuple[dict, dict]],
    config: dict,
    updated_at: str,
    lang: str = "en",
) -> str:
    slug = model["slug"]
    prefix = "/zh" if lang == "zh" else ""
    out_dir = (DIST_DIR / "zh" / "model" / slug) if lang == "zh" else (DIST_DIR / "model" / slug)
    out_dir.mkdir(parents=True, exist_ok=True)

    p_in = model["input_per_m"]
    p_out = model["output_per_m"]
    vram = model["vram"]

    rel_comp_links: list[str] = []
    for a, b in comparisons:
        if a["slug"] == slug or b["slug"] == slug:
            comp_slug = f"{a['slug']}-vs-{b['slug']}"
            rel_comp_links.append(
                f'<a class="chip" href="{prefix}/compare/{comp_slug}/">{html.escape(a["short_name"])} vs {html.escape(b["short_name"])}</a>'
            )
            if len(rel_comp_links) >= 10:
                break

    alt_rows = []
    for alt in alternatives[:8]:
        alt_rows.append(
            f"""
            <tr>
              <td><a href="{prefix}/model/{alt['slug']}/"><strong>{html.escape(alt['short_name'])}</strong></a><div class="muted">{html.escape(alt['vendor_name'])}</div></td>
              <td>{alt['context_label']}</td>
              <td>{fmt_price(alt['input_per_m'], lang)}</td>
              <td>{fmt_price(alt['output_per_m'], lang)}</td>
            </tr>
            """
        )

    cost_10k_chat = ((10_000 * 1200 / 1e6) * p_in) + ((10_000 * 400 / 1e6) * p_out)

    if lang == "zh":
        title = f"{model['short_name']} API 价格计算器与每月 Token 费用估算 ({model['vendor_name']})"
        desc = (
            f"实时计算 {model['name']} API 调用成本：输入 {fmt_price(p_in, 'zh')}/百万 Tokens，"
            f"输出 {fmt_price(p_out, 'zh')}/百万 Tokens，支持 {model['context_label']} 上下文窗口与本地部署显存测算。"
        )
        vram_html = ""
        if vram:
            vram_html = f"""
            <section class="section card">
              <h2>本地部署 {html.escape(model['short_name'])} 需要多少显存？(VRAM 硬件估算)</h2>
              <p class="muted">基于 {vram['params_b']:g}B 参数规模估算的 GPU 显存 / Mac 统一内存占用（已包含 KV-Cache 开销）：</p>
              <div class="kpi-grid">
                <div class="kpi"><div class="kpi-label">4-Bit 量化 (Q4_K_M 推荐)</div><div class="kpi-val green">~{vram['q4_gb']} GB</div></div>
                <div class="kpi"><div class="kpi-label">8-Bit 量化 (Q8_0 高精度)</div><div class="kpi-val">~{vram['q8_gb']} GB</div></div>
                <div class="kpi"><div class="kpi-label">FP16 半精度原版</div><div class="kpi-val">~{vram['fp16_gb']} GB</div></div>
              </div>
              <p style="margin-top:14px;margin-bottom:0;"><strong>硬件配置建议：</strong> {html.escape(vram.get('hardware_note_zh', vram['hardware_note']))}</p>
            </section>
            """
        faq_q1 = f"{model['name']} 每百万 Token 的 API 价格是多少？"
        faq_a1 = (
            f"{model['name']} 的实时 API 定价为：输入 {fmt_price(p_in, 'zh')} / 100万 Tokens，"
            f"输出 {fmt_price(p_out, 'zh')} / 100万 Tokens，最大支持 {model['context_label']} 上下文窗口。"
        )
        faq_q2 = f"调用 10,000 次 {model['short_name']} 大概需要花多少钱？"
        faq_a2 = (
            f"按常规 AI 对话场景（单次平均输入 1,200 Tokens、输出 400 Tokens）测算，"
            f"连续调用 10,000 次 {model['short_name']} 的总成本约为 ${cost_10k_chat:.2f} 美元。"
        )
        body = f"""
        <section class="hero">
          <span class="pill">{html.escape(model['vendor_name'])} · {html.escape(model['context_label'])} 上下文 · 每日实时同步</span>
          <h1>{html.escape(model['short_name'])} API 价格与每月 Token 账单计算器</h1>
          <p>官方模型 ID：<code>{html.escape(model['id'])}</code> · 模态：{html.escape(model['modality'])}。在下方输入你的日均请求量，秒算每月真实 API 账单与私有化回本周期。</p>
        </section>

        <section class="section card" id="single-calc" data-in="{p_in}" data-out="{p_out}">
          <div class="section-head">
            <h2>在线 Token 费用模拟器</h2>
            <span class="muted">输入单价：<strong>{fmt_price(p_in, 'zh')}/1M</strong> · 输出单价：<strong>{fmt_price(p_out, 'zh')}/1M</strong></span>
          </div>
          <div class="presets">
            <button type="button" class="preset-btn" data-prefix="sc" data-reqs="500" data-in="1000" data-out="350">独立开发小应用 (500次/天)</button>
            <button type="button" class="preset-btn" data-prefix="sc" data-reqs="2500" data-in="4500" data-out="600">RAG 企业知识库 (2500次/天)</button>
            <button type="button" class="preset-btn" data-prefix="sc" data-reqs="1000" data-in="12000" data-out="1500">AI 编程 Agent (1000次/天)</button>
          </div>
          <div class="calc-grid">
            <div class="field">
              <label for="sc-reqs">每日请求次数 (Requests/Day)</label>
              <input id="sc-reqs" type="number" min="1" step="100" value="1000">
            </div>
            <div class="field">
              <label for="sc-in">单次平均输入 Tokens</label>
              <input id="sc-in" type="number" min="1" step="100" value="1200">
            </div>
            <div class="field">
              <label for="sc-out">单次平均输出 Tokens</label>
              <input id="sc-out" type="number" min="1" step="50" value="400">
            </div>
          </div>
          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">预估每月总账单 (30天)</div><div class="kpi-val green" id="sc-res-month">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">每日 API 开销</div><div class="kpi-val" id="sc-res-day">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">每 1,000 次调用成本</div><div class="kpi-val" id="sc-res-1k">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">最大上下文窗口</div><div class="kpi-val">{html.escape(model['context_label'])}</div></div>
          </div>
        </section>

        {vram_html}

        {render_affiliate_cards(config, highlight_local=bool(vram), lang="zh")}

        {f'<section class="section"><h2>1v1 模型价格正面对决</h2><div class="chips">{"".join(rel_comp_links)}</div></section>' if rel_comp_links else ''}

        <section class="section">
          <div class="section-head">
            <h2>{html.escape(model['short_name'])} 同价位平替模型对比</h2>
            <a href="/zh/providers/{slugify(model['vendor_key'])}/">查看 {html.escape(model['vendor_name'])} 全部模型 →</a>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>模型名称</th><th>上下文</th><th>输入 / 1M</th><th>输出 / 1M</th></tr></thead>
              <tbody>{''.join(alt_rows)}</tbody>
            </table>
          </div>
        </section>

        <section class="section card">
          <h2>常见问题解答 (FAQ)</h2>
          <div class="faq-item"><h3>{html.escape(faq_q1)}</h3><p>{html.escape(faq_a1)}</p></div>
          <div class="faq-item"><h3>{html.escape(faq_q2)}</h3><p>{html.escape(faq_a2)}</p></div>
        </section>
        """
    else:
        title = f"{model['short_name']} API Pricing & Token Cost Calculator ({model['vendor_name']})"
        desc = (
            f"Calculate exact monthly API costs for {model['name']}: "
            f"{fmt_price(p_in)}/1M input tokens, {fmt_price(p_out)}/1M output tokens, "
            f"{model['context_label']} context window. Updated daily."
        )
        vram_html = ""
        if vram:
            vram_html = f"""
            <section class="section card">
              <h2>Can You Run {html.escape(model['short_name'])} Locally? (VRAM Requirements)</h2>
              <p class="muted">Estimated GPU / Unified Memory footprint for {vram['params_b']:g}B parameters including KV-cache overhead:</p>
              <div class="kpi-grid">
                <div class="kpi"><div class="kpi-label">4-Bit Quantized (Q4_K_M)</div><div class="kpi-val green">~{vram['q4_gb']} GB</div></div>
                <div class="kpi"><div class="kpi-label">8-Bit Quantized (Q8_0)</div><div class="kpi-val">~{vram['q8_gb']} GB</div></div>
                <div class="kpi"><div class="kpi-label">Full Half-Precision (FP16)</div><div class="kpi-val">~{vram['fp16_gb']} GB</div></div>
              </div>
              <p style="margin-top:14px;margin-bottom:0;"><strong>Hardware Verdict:</strong> {html.escape(vram['hardware_note'])}</p>
            </section>
            """
        faq_q1 = f"How much does {model['name']} cost per 1 million tokens?"
        faq_a1 = (
            f"{model['name']} costs {fmt_price(p_in)} per 1M input prompt tokens and "
            f"{fmt_price(p_out)} per 1M output completion tokens, with a {model['context_label']} token context window."
        )
        faq_q2 = f"What is the monthly cost for 10,000 requests on {model['short_name']}?"
        faq_a2 = (
            f"For a typical chatbot workload averaging 1,200 input tokens and 400 output tokens per turn, "
            f"10,000 requests on {model['short_name']} cost approximately ${cost_10k_chat:.2f}."
        )
        body = f"""
        <section class="hero">
          <span class="pill">{html.escape(model['vendor_name'])} · {html.escape(model['context_label'])} Context · Live Pricing</span>
          <h1>{html.escape(model['short_name'])} API Pricing &amp; Monthly Cost Calculator</h1>
          <p>{html.escape(model['description'])}</p>
        </section>

        <section class="section card" id="single-calc" data-in="{p_in}" data-out="{p_out}">
          <div class="section-head">
            <h2>Interactive Token Bill Estimator</h2>
            <span class="muted">Input: <strong>{fmt_price(p_in)}/1M</strong> · Output: <strong>{fmt_price(p_out)}/1M</strong></span>
          </div>
          <div class="presets">
            <button type="button" class="preset-btn" data-prefix="sc" data-reqs="500" data-in="1000" data-out="350">Indie SaaS Chatbot (500 req/day)</button>
            <button type="button" class="preset-btn" data-prefix="sc" data-reqs="2500" data-in="4500" data-out="600">RAG Knowledge Base (2.5K req/day)</button>
            <button type="button" class="preset-btn" data-prefix="sc" data-reqs="1000" data-in="12000" data-out="1500">AI Coding Agent (1K req/day)</button>
          </div>
          <div class="calc-grid">
            <div class="field">
              <label for="sc-reqs">Requests per Day</label>
              <input id="sc-reqs" type="number" min="1" step="100" value="1000">
            </div>
            <div class="field">
              <label for="sc-in">Avg Input Tokens / Request</label>
              <input id="sc-in" type="number" min="1" step="100" value="1200">
            </div>
            <div class="field">
              <label for="sc-out">Avg Output Tokens / Request</label>
              <input id="sc-out" type="number" min="1" step="50" value="400">
            </div>
          </div>
          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">Estimated Monthly Bill (30d)</div><div class="kpi-val green" id="sc-res-month">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">Daily API Spend</div><div class="kpi-val" id="sc-res-day">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">Cost per 1,000 Requests</div><div class="kpi-val" id="sc-res-1k">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">Max Context Window</div><div class="kpi-val">{html.escape(model['context_label'])}</div></div>
          </div>
        </section>

        {vram_html}

        {render_affiliate_cards(config, highlight_local=bool(vram), lang="en")}

        {f'<section class="section"><h2>Head-to-Head Price Comparisons</h2><div class="chips">{"".join(rel_comp_links)}</div></section>' if rel_comp_links else ''}

        <section class="section">
          <div class="section-head">
            <h2>Closest Alternatives to {html.escape(model['short_name'])}</h2>
            <a href="/providers/{slugify(model['vendor_key'])}/">More from {html.escape(model['vendor_name'])} →</a>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Model</th><th>Context</th><th>Input / 1M</th><th>Output / 1M</th></tr></thead>
              <tbody>{''.join(alt_rows)}</tbody>
            </table>
          </div>
        </section>

        <section class="section card">
          <h2>Frequently Asked Questions</h2>
          <div class="faq-item"><h3>{html.escape(faq_q1)}</h3><p>{html.escape(faq_a1)}</p></div>
          <div class="faq-item"><h3>{html.escape(faq_q2)}</h3><p>{html.escape(faq_a2)}</p></div>
        </section>
        """

    schemas = [
        {
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            "name": f"{model['short_name']} {'API 价格计算器' if lang == 'zh' else 'API Cost Calculator'}",
            "applicationCategory": "DeveloperApplication",
            "operatingSystem": "Web",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
            "description": desc,
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": faq_q1, "acceptedAnswer": {"@type": "Answer", "text": faq_a1}},
                {"@type": "Question", "name": faq_q2, "acceptedAnswer": {"@type": "Answer", "text": faq_a2}},
            ],
        },
    ]

    canonical_path = f"{prefix}/model/{slug}/"
    page_html = render_layout(
        title=title,
        description=desc,
        canonical_path=canonical_path,
        body_html=body,
        config=config,
        updated_at=updated_at,
        json_ld=schemas,
        lang=lang,
    )
    (out_dir / "index.html").write_text(page_html, encoding="utf-8")
    return canonical_path


def build_compare_page(a: dict, b: dict, config: dict, updated_at: str, lang: str = "en") -> str:
    comp_slug = f"{a['slug']}-vs-{b['slug']}"
    prefix = "/zh" if lang == "zh" else ""
    out_dir = (DIST_DIR / "zh" / "compare" / comp_slug) if lang == "zh" else (DIST_DIR / "compare" / comp_slug)
    out_dir.mkdir(parents=True, exist_ok=True)

    cheaper = a if a["blended_per_m"] <= b["blended_per_m"] else b
    pricier = b if cheaper is a else a
    ratio = (
        round(pricier["blended_per_m"] / cheaper["blended_per_m"], 1)
        if cheaper["blended_per_m"] > 0
        else 0
    )

    if lang == "zh":
        ratio_sentence = (
            f"在常规混合输入/输出场景下，{cheaper['short_name']} 的综合 Token 成本比 {pricier['short_name']} 便宜约 {ratio} 倍。"
            if ratio >= 1.2
            else f"{a['short_name']} 与 {b['short_name']} 的综合 Token 定价非常接近。"
        )
        title = f"{a['short_name']} vs {b['short_name']} API 价格对比：哪个更便宜？"
        desc = (
            f"在线对比 {a['name']} ({fmt_price(a['input_per_m'], 'zh')}/{fmt_price(a['output_per_m'], 'zh')}) 与 "
            f"{b['name']} ({fmt_price(b['input_per_m'], 'zh')}/{fmt_price(b['output_per_m'], 'zh')}) 每百万 Token 价格与上下文窗口。{ratio_sentence}"
        )
        body = f"""
        <section class="hero">
          <span class="pill">1v1 大模型成本横评 · 每日自动更新</span>
          <h1>{html.escape(a['short_name'])} vs {html.escape(b['short_name'])} API 价格与月度账单对比</h1>
          <p>{html.escape(ratio_sentence)} 拖动或输入你的每日调用量，直观查看每月能省下多少预算。</p>
        </section>

        <section class="section card" id="compare-calc"
                 data-ain="{a['input_per_m']}" data-aout="{a['output_per_m']}" data-aname="{html.escape(a['short_name'])}"
                 data-bin="{b['input_per_m']}" data-bout="{b['output_per_m']}" data-bname="{html.escape(b['short_name'])}">
          <h2>双模型每月开销实时PK模拟器</h2>
          <div class="presets">
            <button type="button" class="preset-btn" data-prefix="cc" data-reqs="1000" data-in="1200" data-out="400">中小型应用 (1K次/天)</button>
            <button type="button" class="preset-btn" data-prefix="cc" data-reqs="10000" data-in="2500" data-out="500">成长型业务 (1万次/天)</button>
            <button type="button" class="preset-btn" data-prefix="cc" data-reqs="50000" data-in="4000" data-out="800">高并发生产环境 (5万次/天)</button>
          </div>
          <div class="calc-grid">
            <div class="field"><label for="cc-reqs">每日请求次数</label><input id="cc-reqs" type="number" value="2000"></div>
            <div class="field"><label for="cc-in">单次平均输入 Tokens</label><input id="cc-in" type="number" value="1500"></div>
            <div class="field"><label for="cc-out">单次平均输出 Tokens</label><input id="cc-out" type="number" value="500"></div>
          </div>
          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">{html.escape(a['short_name'])} (月账单)</div><div class="kpi-val" id="cc-res-a">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">{html.escape(b['short_name'])} (月账单)</div><div class="kpi-val" id="cc-res-b">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">每月净省金额</div><div class="kpi-val green" id="cc-res-save">$0.00</div></div>
          </div>
        </section>

        <section class="section">
          <h2>核心参数与 Token 费率明细表</h2>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>对比维度</th><th><a href="/zh/model/{a['slug']}/">{html.escape(a['short_name'])}</a></th><th><a href="/zh/model/{b['slug']}/">{html.escape(b['short_name'])}</a></th></tr>
              </thead>
              <tbody>
                <tr><td>所属厂商</td><td>{html.escape(a['vendor_name'])}</td><td>{html.escape(b['vendor_name'])}</td></tr>
                <tr><td>输入价格 (每 100万 Tokens)</td><td>{fmt_price(a['input_per_m'], 'zh')}</td><td>{fmt_price(b['input_per_m'], 'zh')}</td></tr>
                <tr><td>输出价格 (每 100万 Tokens)</td><td>{fmt_price(a['output_per_m'], 'zh')}</td><td>{fmt_price(b['output_per_m'], 'zh')}</td></tr>
                <tr><td>最大上下文窗口</td><td>{a['context_label']}</td><td>{b['context_label']}</td></tr>
                <tr><td>支持模态</td><td>{html.escape(a['modality'])}</td><td>{html.escape(b['modality'])}</td></tr>
              </tbody>
            </table>
          </div>
        </section>

        {render_affiliate_cards(config, lang="zh")}
        """
    else:
        ratio_sentence = (
            f"{cheaper['short_name']} is roughly {ratio}x cheaper on blended token usage than {pricier['short_name']}."
            if ratio >= 1.2
            else f"{a['short_name']} and {b['short_name']} have competitive token pricing."
        )
        title = f"{a['short_name']} vs {b['short_name']}: API Pricing & Context Comparison"
        desc = (
            f"Compare {a['name']} ({fmt_price(a['input_per_m'])}/{fmt_price(a['output_per_m'])} per 1M) vs "
            f"{b['name']} ({fmt_price(b['input_per_m'])}/{fmt_price(b['output_per_m'])} per 1M). {ratio_sentence}"
        )
        body = f"""
        <section class="hero">
          <span class="pill">1v1 LLM Cost Benchmark · Updated Daily</span>
          <h1>{html.escape(a['short_name'])} vs {html.escape(b['short_name'])} API Cost Calculator</h1>
          <p>{html.escape(ratio_sentence)} Adjust your daily traffic below to see exact monthly savings.</p>
        </section>

        <section class="section card" id="compare-calc"
                 data-ain="{a['input_per_m']}" data-aout="{a['output_per_m']}" data-aname="{html.escape(a['short_name'])}"
                 data-bin="{b['input_per_m']}" data-bout="{b['output_per_m']}" data-bname="{html.escape(b['short_name'])}">
          <h2>Side-by-Side Monthly Spend Simulator</h2>
          <div class="presets">
            <button type="button" class="preset-btn" data-prefix="cc" data-reqs="1000" data-in="1200" data-out="400">1K Req/Day App</button>
            <button type="button" class="preset-btn" data-prefix="cc" data-reqs="10000" data-in="2500" data-out="500">10K Req/Day Scale</button>
            <button type="button" class="preset-btn" data-prefix="cc" data-reqs="50000" data-in="4000" data-out="800">50K Req/Day Production</button>
          </div>
          <div class="calc-grid">
            <div class="field"><label for="cc-reqs">Requests per Day</label><input id="cc-reqs" type="number" value="2000"></div>
            <div class="field"><label for="cc-in">Avg Input Tokens</label><input id="cc-in" type="number" value="1500"></div>
            <div class="field"><label for="cc-out">Avg Output Tokens</label><input id="cc-out" type="number" value="500"></div>
          </div>
          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">{html.escape(a['short_name'])} (Monthly)</div><div class="kpi-val" id="cc-res-a">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">{html.escape(b['short_name'])} (Monthly)</div><div class="kpi-val" id="cc-res-b">$0.00</div></div>
            <div class="kpi"><div class="kpi-label">Net Monthly Savings</div><div class="kpi-val green" id="cc-res-save">$0.00</div></div>
          </div>
        </section>

        <section class="section">
          <h2>Spec &amp; Token Rate Breakdown</h2>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Metric</th><th><a href="/model/{a['slug']}/">{html.escape(a['short_name'])}</a></th><th><a href="/model/{b['slug']}/">{html.escape(b['short_name'])}</a></th></tr>
              </thead>
              <tbody>
                <tr><td>Provider</td><td>{html.escape(a['vendor_name'])}</td><td>{html.escape(b['vendor_name'])}</td></tr>
                <tr><td>Input Price (per 1M tokens)</td><td>{fmt_price(a['input_per_m'])}</td><td>{fmt_price(b['input_per_m'])}</td></tr>
                <tr><td>Output Price (per 1M tokens)</td><td>{fmt_price(a['output_per_m'])}</td><td>{fmt_price(b['output_per_m'])}</td></tr>
                <tr><td>Max Context Window</td><td>{a['context_label']}</td><td>{b['context_label']}</td></tr>
                <tr><td>Modality</td><td>{html.escape(a['modality'])}</td><td>{html.escape(b['modality'])}</td></tr>
              </tbody>
            </table>
          </div>
        </section>

        {render_affiliate_cards(config, lang="en")}
        """

    canonical_path = f"{prefix}/compare/{comp_slug}/"
    page_html = render_layout(
        title=title,
        description=desc,
        canonical_path=canonical_path,
        body_html=body,
        config=config,
        updated_at=updated_at,
        lang=lang,
    )
    (out_dir / "index.html").write_text(page_html, encoding="utf-8")
    return canonical_path


def build_hub_pages(
    models: list[dict],
    comparisons: list[tuple[dict, dict]],
    changelog: dict,
    config: dict,
    updated_at: str,
    lang: str = "en",
) -> list[str]:
    prefix = "/zh" if lang == "zh" else ""
    base_dir = (DIST_DIR / "zh") if lang == "zh" else DIST_DIR
    base_dir.mkdir(parents=True, exist_ok=True)
    home_path = "/zh/" if lang == "zh" else "/"
    urls = [home_path, f"{prefix}/free-models/", f"{prefix}/privacy/", f"{prefix}/terms/"]

    # 1. Free LLM APIs hub
    free_list = [m for m in models if m["is_free"]]
    free_badge = "免费" if lang == "zh" else "FREE"
    free_rows = "".join(
        f"""
        <tr>
          <td><a href="{prefix}/model/{m['slug']}/"><strong>{html.escape(m['short_name'])}</strong></a> <span class="badge-free">{free_badge}</span><div class="muted">{html.escape(m['vendor_name'])}</div></td>
          <td>{m['context_label']}</td>
          <td>{html.escape(m['modality'])}</td>
          <td>$0.00 / 1M</td>
        </tr>
        """
        for m in free_list
    )
    if lang == "zh":
        free_title = f"免费大模型 API 接口大全（实时收录 {len(free_list)} 个 0 元调用模型）"
        free_desc = f"每日自动核验的 {len(free_list)} 个 $0/百万 Token 免费大模型 API 清单，含上下文窗口参数与私有化部署指南。"
        free_body = f"""
        <section class="hero">
          <span class="pill">{len(free_list)} 个可用零成本模型接口 · 每日自动核验</span>
          <h1>免费大模型 API 接口大全 ({dt.datetime.now().year})</h1>
          <p>实时汇总全球 $0.00/Token 可免费调用的大语言模型 API，适合独立开发原型验证、AI 智能体与个人项目。</p>
        </section>
        <section class="section">
          <div class="table-wrap">
            <table>
              <thead><tr><th>模型名称</th><th>上下文窗口</th><th>支持模态</th><th>API 价格</th></tr></thead>
              <tbody>{free_rows}</tbody>
            </table>
          </div>
        </section>
        {render_affiliate_cards(config, lang="zh")}
        """
    else:
        free_title = f"Free LLM APIs List ({len(free_list)} Zero-Cost AI Models Updated Daily)"
        free_desc = f"Browse {len(free_list)} free LLM APIs with $0/1M token pricing, context window specs, and local hosting guides."
        free_body = f"""
        <section class="hero">
          <span class="pill">{len(free_list)} Active Zero-Cost Endpoints · Synced Daily</span>
          <h1>Free LLM APIs Directory ({dt.datetime.now().year})</h1>
          <p>Live auto-verified list of $0.00/token large language model APIs for prototyping, AI agents, and side projects.</p>
        </section>
        <section class="section">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Model</th><th>Context Window</th><th>Modality</th><th>API Price</th></tr></thead>
              <tbody>{free_rows}</tbody>
            </table>
          </div>
        </section>
        {render_affiliate_cards(config, lang="en")}
        """
    (base_dir / "free-models").mkdir(parents=True, exist_ok=True)
    (base_dir / "free-models" / "index.html").write_text(
        render_layout(
            title=free_title,
            description=free_desc,
            canonical_path=f"{prefix}/free-models/",
            body_html=free_body,
            config=config,
            updated_at=updated_at,
            lang=lang,
        ),
        encoding="utf-8",
    )

    # 2. Provider hubs
    by_vendor: dict[str, list[dict]] = {}
    for m in models:
        by_vendor.setdefault(m["vendor_key"], []).append(m)

    provider_chips: list[str] = []
    for v_key, v_models in sorted(by_vendor.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(v_models) < 2 and v_key not in PRIORITY_VENDORS:
            continue
        v_slug = slugify(v_key)
        v_name = v_models[0]["vendor_name"]
        p_path = f"{prefix}/providers/{v_slug}/"
        urls.append(p_path)
        provider_chips.append(
            f'<a class="chip" href="{p_path}">{html.escape(v_name)} ({len(v_models)})</a>'
        )

        rows = "".join(
            f"""
            <tr>
              <td><a href="{prefix}/model/{m['slug']}/"><strong>{html.escape(m['short_name'])}</strong></a></td>
              <td>{m['context_label']}</td>
              <td>{fmt_price(m['input_per_m'], lang)}</td>
              <td>{fmt_price(m['output_per_m'], lang)}</td>
            </tr>
            """
            for m in v_models
        )
        if lang == "zh":
            p_title = f"{v_name} API 价格表 — 全系列 {len(v_models)} 款大模型收费对比计算器"
            p_desc = f"{v_name} 官方及云端全部 {len(v_models)} 款大模型每百万输入/输出 Token 实时价格对比表，每日自动同步更新。"
            p_body = f"""
            <section class="hero">
              <span class="pill">厂商定价专区 · 共收录 {len(v_models)} 款模型</span>
              <h1>{html.escape(v_name)} API 价格表与上下文参数对比</h1>
              <p>一站式对比 {html.escape(v_name)} 旗下全部 {len(v_models)} 款大模型的输入/输出 Token 费率与最大上下文窗口。</p>
            </section>
            <section class="section">
              <div class="table-wrap">
                <table>
                  <thead><tr><th>模型名称</th><th>上下文</th><th>输入 / 1M</th><th>输出 / 1M</th></tr></thead>
                  <tbody>{rows}</tbody>
                </table>
              </div>
            </section>
            {render_affiliate_cards(config, lang="zh")}
            """
        else:
            p_title = f"{v_name} API Pricing Calculator — All {len(v_models)} Models Compared"
            p_desc = f"Complete {v_name} LLM API pricing table per 1M input and output tokens, updated daily."
            p_body = f"""
            <section class="hero">
              <span class="pill">Provider Pricing Hub · {len(v_models)} Models</span>
              <h1>{html.escape(v_name)} API Pricing &amp; Context Windows</h1>
              <p>Compare live input/output token rates across all {len(v_models)} {html.escape(v_name)} models.</p>
            </section>
            <section class="section">
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Model</th><th>Context</th><th>Input / 1M</th><th>Output / 1M</th></tr></thead>
                  <tbody>{rows}</tbody>
                </table>
              </div>
            </section>
            {render_affiliate_cards(config, lang="en")}
            """
        out_p = base_dir / "providers" / v_slug
        out_p.mkdir(parents=True, exist_ok=True)
        (out_p / "index.html").write_text(
            render_layout(
                title=p_title,
                description=p_desc,
                canonical_path=p_path,
                body_html=p_body,
                config=config,
                updated_at=updated_at,
                lang=lang,
            ),
            encoding="utf-8",
        )

    # 3. Homepage Master Calculator & Directory
    all_rows = "".join(
        f"""
        <tr data-in="{m['input_per_m']}" data-out="{m['output_per_m']}" data-search="{html.escape(m['name'] + ' ' + m['vendor_name'] + ' ' + m['id'])}">
          <td>
            <a href="{prefix}/model/{m['slug']}/"><strong>{html.escape(m['short_name'])}</strong></a>
            {f' <span class="badge-free">{free_badge}</span>' if m['is_free'] else ''}
            <div class="muted">{html.escape(m['vendor_name'])}</div>
          </td>
          <td>{m['context_label']}</td>
          <td>{fmt_price(m['input_per_m'], lang)}</td>
          <td>{fmt_price(m['output_per_m'], lang)}</td>
          <td class="est-month"><strong>$0.00</strong></td>
        </tr>
        """
        for m in models[:180]
    )

    comp_chips = "".join(
        f'<a class="chip" href="{prefix}/compare/{a["slug"]}-vs-{b["slug"]}/">{html.escape(a["short_name"])} vs {html.escape(b["short_name"])}</a>'
        for a, b in comparisons[:36]
    )

    if lang == "zh":
        home_title = f"{config.get('site_name', 'AI Cost Radar')} 中文版 — 全球大模型 API 价格计算器与本地部署显存测算"
        home_desc = f"实时对比 DeepSeek、通义千问 Qwen、OpenAI、Claude、Gemini 等 {len(models)} 款大模型 API 价格，一键测算每月 Token 费用与本地显存回本周期。"
        home_body = f"""
        <section class="hero">
          <span class="pill">每日全自动同步 · 已收录 {len(models)} 款大模型 · {len(free_list)} 款免费 API</span>
          <h1>大模型 API 价格排行榜与每月 Token 成本计算器</h1>
          <p>实时横评 DeepSeek、Qwen（通义千问）、豆包/GLM/Kimi、OpenAI、Claude、Gemini 等 {len(by_vendor)}+ 家厂商最新 Token 费率，一秒算出云端调用与私有化部署哪家最省钱。</p>
        </section>

        <section class="section card" id="global-calc">
          <div class="section-head">
            <h2>你的业务调用量模拟器（实时联动下方排行榜）</h2>
            <div class="presets" style="margin:0;">
              <button type="button" class="preset-btn" data-prefix="gc" data-reqs="1000" data-in="1200" data-out="400">独立应用 (1K次/天)</button>
              <button type="button" class="preset-btn" data-prefix="gc" data-reqs="10000" data-in="3000" data-out="600">知识库检索 (1万次/天)</button>
              <button type="button" class="preset-btn" data-prefix="gc" data-reqs="2500" data-in="15000" data-out="1500">重度 Agent (2500次/天)</button>
            </div>
          </div>
          <div class="calc-grid">
            <div class="field"><label for="gc-reqs">每日请求次数</label><input id="gc-reqs" type="number" value="1000"></div>
            <div class="field"><label for="gc-in">单次平均输入 Tokens</label><input id="gc-in" type="number" value="1200"></div>
            <div class="field"><label for="gc-out">单次平均输出 Tokens</label><input id="gc-out" type="number" value="400"></div>
          </div>
        </section>

        {render_affiliate_cards(config, lang="zh")}

        <section class="section">
          <div class="section-head">
            <h2>全球主流大模型实时价格排行榜</h2>
            <span class="muted">默认展示热门前 180 款（共收录 {len(models)} 款，支持下方即时搜索或按厂商筛选）</span>
          </div>
          <div class="search-bar">
            <input id="model-search" type="search" placeholder="输入模型或厂商名称即时筛选（如 DeepSeek, Qwen, Claude, Gemini, MiniMax）...">
          </div>
          <div class="table-wrap">
            <table id="models-table">
              <thead>
                <tr>
                  <th>模型名称</th>
                  <th>上下文窗口</th>
                  <th>输入 / 1M</th>
                  <th>输出 / 1M</th>
                  <th>你的 30 天预估账单</th>
                </tr>
              </thead>
              <tbody>{all_rows}</tbody>
            </table>
          </div>
        </section>

        <section class="section" id="providers">
          <h2>按大模型厂商浏览</h2>
          <div class="chips">{''.join(provider_chips)}</div>
        </section>

        <section class="section" id="comparisons">
          <h2>热门大模型 1v1 价格对决</h2>
          <div class="chips">{comp_chips}</div>
        </section>
        """
    else:
        home_title = f"{config.get('site_name', 'AI Cost Radar')} — Live LLM API Pricing & Token Cost Calculator"
        home_desc = f"Compare live API token pricing across {len(models)} AI models. Estimate monthly LLM bills, VRAM requirements, and self-hosting savings."
        home_body = f"""
        <section class="hero">
          <span class="pill">Live Automated Sync · {len(models)} Models Tracked · {len(free_list)} Free APIs</span>
          <h1>LLM API Pricing &amp; Monthly Token Cost Calculator</h1>
          <p>Compare real-time input/output token prices across OpenAI, Anthropic, Google Gemini, DeepSeek, Qwen, Meta &amp; {len(by_vendor)}+ providers—and calculate exactly when self-hosting saves money.</p>
        </section>

        <section class="section card" id="global-calc">
          <div class="section-head">
            <h2>Your Workload Cost Simulator (Updates Table Live)</h2>
            <div class="presets" style="margin:0;">
              <button type="button" class="preset-btn" data-prefix="gc" data-reqs="1000" data-in="1200" data-out="400">SaaS App (1K/day)</button>
              <button type="button" class="preset-btn" data-prefix="gc" data-reqs="10000" data-in="3000" data-out="600">RAG Scale (10K/day)</button>
              <button type="button" class="preset-btn" data-prefix="gc" data-reqs="2500" data-in="15000" data-out="1500">Agent Heavy (2.5K/day)</button>
            </div>
          </div>
          <div class="calc-grid">
            <div class="field"><label for="gc-reqs">Requests / Day</label><input id="gc-reqs" type="number" value="1000"></div>
            <div class="field"><label for="gc-in">Avg Input Tokens / Req</label><input id="gc-in" type="number" value="1200"></div>
            <div class="field"><label for="gc-out">Avg Output Tokens / Req</label><input id="gc-out" type="number" value="400"></div>
          </div>
        </section>

        {render_affiliate_cards(config, lang="en")}

        <section class="section">
          <div class="section-head">
            <h2>Live Model Pricing Leaderboard</h2>
            <span class="muted">Showing top 180 of {len(models)} indexed models (use search or provider hubs below)</span>
          </div>
          <div class="search-bar">
            <input id="model-search" type="search" placeholder="Filter by model or vendor (e.g. Gemini, Claude, DeepSeek, Qwen, Free)...">
          </div>
          <div class="table-wrap">
            <table id="models-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Context</th>
                  <th>Input / 1M</th>
                  <th>Output / 1M</th>
                  <th>Your 30-Day Bill</th>
                </tr>
              </thead>
              <tbody>{all_rows}</tbody>
            </table>
          </div>
        </section>

        <section class="section" id="providers">
          <h2>Browse by AI Lab / Provider</h2>
          <div class="chips">{''.join(provider_chips)}</div>
        </section>

        <section class="section" id="comparisons">
          <h2>Popular Head-to-Head Cost Comparisons</h2>
          <div class="chips">{comp_chips}</div>
        </section>
        """
    (base_dir / "index.html").write_text(
        render_layout(
            title=home_title,
            description=home_desc,
            canonical_path=home_path,
            body_html=home_body,
            config=config,
            updated_at=updated_at,
            json_ld=[
                {
                    "@context": "https://schema.org",
                    "@type": "WebApplication",
                    "name": config.get("site_name", "AI Cost Radar"),
                    "applicationCategory": "DeveloperApplication",
                    "operatingSystem": "All",
                    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                }
            ],
            lang=lang,
        ),
        encoding="utf-8",
    )

    # 4. Compliance Pages (Privacy Policy + Terms & Affiliate Disclosure)
    site_name = html.escape(config.get("site_name", "AI Cost Radar"))
    email = html.escape(config.get("contact_email", "hello@example.com"))
    if lang == "zh":
        privacy_title = f"隐私政策 — {config.get('site_name', 'AI Cost Radar')}"
        privacy_desc = "AI Cost Radar 隐私政策、Cookie 说明与广告合作披露。"
        privacy_body = f"""
        <section class="hero"><h1>隐私政策 (Privacy Policy)</h1><p>生效日期：{updated_at}</p></section>
        <section class="section card">
          <h2>1. 数据处理说明</h2>
          <p>{site_name} 提供免费的纯前端大模型 API 成本计算与显存估算工具。你在页面中输入的调用量参数均仅在本地浏览器内存中实时计算，绝不会上传或保存在我们的服务器。</p>
          <h2>2. Cookie 与第三方广告</h2>
          <p>本站可能会展示第三方广告（如 Google AdSense）及合作伙伴推广链接。第三方服务商可能会使用 Cookie 提供相关推荐，你可随时在浏览器设置中管理或停用 Cookie。</p>
          <h2>3. 合作伙伴推广链接</h2>
          <p>当你点击站内部分云服务商（如腾讯云、阿里云等）或硬件推荐链接时，目标官网可能会通过推广标识统计有效订单，但不会增加你的任何购买费用。</p>
          <h2>4. 联系方式</h2>
          <p>如有任何隐私或数据问题，请联系：{email}</p>
        </section>
        """
        terms_title = f"使用条款与推广合作声明 — {config.get('site_name', 'AI Cost Radar')}"
        terms_desc = "使用条款、API 价格免责声明与合作伙伴返佣披露。"
        terms_body = f"""
        <section class="hero"><h1>使用条款与推广合作声明</h1><p>最后更新：{updated_at}</p></section>
        <section class="section card" id="affiliate-disclosure">
          <h2>合作伙伴返佣声明 (Affiliate Disclosure)</h2>
          <p>{site_name} 参与了国内外主流云计算平台（包括但不限于腾讯云推广者、阿里云云大使、Hostinger、DigitalOcean 等）及电商硬件联盟项目。当你通过本站链接前往官方平台领取优惠并完成购买时，我们可能会获得官方发放的推广佣金，且你享受的价格与官方活动价完全一致（甚至享有专属新客优惠券）。该收入用于维持本站每日全自动免费数据更新。</p>
          <h2>价格准确性免责声明</h2>
          <p>本站所有模型价格每 24 小时从公开 API 数据源自动同步一次，仅供成本估算参考。在正式投入大规模生产环境前，请以各云厂商或模型官方控制台最新计费文档为准。</p>
        </section>
        """
    else:
        privacy_title = f"Privacy Policy — {config.get('site_name', 'AI Cost Radar')}"
        privacy_desc = "Privacy Policy, cookie notice, and advertising disclosure."
        privacy_body = f"""
        <section class="hero"><h1>Privacy Policy</h1><p>Effective Date: {updated_at}</p></section>
        <section class="section card">
          <h2>1. Overview</h2>
          <p>{site_name} provides free browser-based calculators for AI API pricing and hardware estimation. All calculator inputs run locally in your browser and are never stored on our servers.</p>
          <h2>2. Cookies &amp; Third-Party Advertising</h2>
          <p>We may display third-party advertisements (such as Google AdSense) and outbound partner links. Third-party vendors, including Google, use cookies to serve ads based on prior visits. Users may opt out of personalized advertising by visiting Google Ads Settings.</p>
          <h2>3. Affiliate Tracking Links</h2>
          <p>When you click certain partner recommendations on {site_name}, the destination merchant may set a referral cookie to attribute qualifying purchases at no additional cost to you.</p>
          <h2>4. Contact</h2>
          <p>For privacy inquiries, contact: {email}</p>
        </section>
        """
        terms_title = f"Terms of Use & Affiliate Disclosure — {config.get('site_name', 'AI Cost Radar')}"
        terms_desc = "Terms of service, pricing disclaimer, and FTC affiliate disclosure."
        terms_body = f"""
        <section class="hero"><h1>Terms of Use &amp; Affiliate Disclosure</h1><p>Last Updated: {updated_at}</p></section>
        <section class="section card" id="affiliate-disclosure">
          <h2>FTC Affiliate Disclosure</h2>
          <p>{site_name} participates in affiliate marketing programs with cloud infrastructure, VPS hosting, and hardware providers. If you click on a partner link and make a purchase, we may receive a referral commission at zero extra cost to you. These commissions keep our daily automated pricing tracker 100% free.</p>
          <h2>Pricing Accuracy Disclaimer</h2>
          <p>Model pricing data is synchronized automatically every 24 hours from public API feeds. Always verify final billing rates on your chosen provider's official billing dashboard before running large production workloads.</p>
        </section>
        """
    (base_dir / "privacy").mkdir(parents=True, exist_ok=True)
    (base_dir / "privacy" / "index.html").write_text(
        render_layout(
            title=privacy_title,
            description=privacy_desc,
            canonical_path=f"{prefix}/privacy/",
            body_html=privacy_body,
            config=config,
            updated_at=updated_at,
            lang=lang,
        ),
        encoding="utf-8",
    )

    (base_dir / "terms").mkdir(parents=True, exist_ok=True)
    (base_dir / "terms" / "index.html").write_text(
        render_layout(
            title=terms_title,
            description=terms_desc,
            canonical_path=f"{prefix}/terms/",
            body_html=terms_body,
            config=config,
            updated_at=updated_at,
            lang=lang,
        ),
        encoding="utf-8",
    )

    return urls


def write_seo_files(all_paths: list[str], config: dict) -> None:
    site_url = (os.environ.get("SITE_URL") or config.get("site_url", "https://ai-cost-radar.pages.dev")).rstrip("/")
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    url_entries = "\n".join(
        f"  <url><loc>{html.escape(site_url + p)}</loc><lastmod>{today}</lastmod></url>"
        for p in sorted(set(all_paths))
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{url_entries}\n"
        "</urlset>\n"
    )
    (DIST_DIR / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (DIST_DIR / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n", encoding="utf-8"
    )
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")

    key = (config.get("indexnow_key") or "").strip()
    if key:
        (DIST_DIR / f"{key}.txt").write_text(key, encoding="utf-8")

    cid = (config.get("adsense_client_id") or "").strip()
    if cid.startswith("ca-pub-"):
        pub_id = cid.replace("ca-", "")
        (DIST_DIR / "ads.txt").write_text(
            f"google.com, {pub_id}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8"
        )


def main() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    site_url = (os.environ.get("SITE_URL") or config.get("site_url", "https://ai-cost-radar.pages.dev")).rstrip("/")

    raw = fetch_raw_models()
    models = normalize_models(raw)
    changelog = compute_changelog(models, site_url)
    updated_at = changelog["updated_at"]

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    write_assets()

    comparisons = select_comparison_pairs(models)
    all_paths: list[str] = []
    hub_paths_total = 0

    for idx, m in enumerate(models):
        alts = [x for x in models if x["slug"] != m["slug"] and abs(x["blended_per_m"] - m["blended_per_m"]) <= max(0.5, m["blended_per_m"] * 1.5)]
        if len(alts) < 6:
            alts = [x for x in models if x["slug"] != m["slug"]][:8]
        for lang in ("en", "zh"):
            all_paths.append(build_model_page(m, alts, comparisons, config, updated_at, lang=lang))

    for a, b in comparisons:
        for lang in ("en", "zh"):
            all_paths.append(build_compare_page(a, b, config, updated_at, lang=lang))

    for lang in ("en", "zh"):
        hub_paths = build_hub_pages(models, comparisons, changelog, config, updated_at, lang=lang)
        all_paths.extend(hub_paths)
        hub_paths_total += len(hub_paths)

    write_seo_files(all_paths, config)

    changelog.update(
        {
            "total_models": len(models),
            "free_models": sum(1 for m in models if m["is_free"]),
            "model_pages": len(models) * 2,
            "compare_pages": len(comparisons) * 2,
            "hub_pages": hub_paths_total,
            "total_pages": len(set(all_paths)),
        }
    )
    (DATA_DIR / "changelog.json").write_text(
        json.dumps(changelog, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"[OK] Built {changelog['total_pages']} Bilingual Programmatic SEO pages "
        f"({len(models) * 2} model pages, {len(comparisons) * 2} 1v1 comparisons, {hub_paths_total} hubs)."
    )


if __name__ == "__main__":
    main()
