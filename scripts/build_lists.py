#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按用途整理分流规则，输出 lists/split/*.list

QX 的 filter_remote 要的是纯规则行，策略名写在第三个字段：
    HOST-SUFFIX,netflix.com,proxy

上游 blackmatrix7 是按 App 拆的（667 个目录），每条都带自己的 App 名当策略，
装到 QX 里根本找不到那个策略组。这里按用途重新归类，并把策略统一成
proxy / direct / reject —— 这三个是 QX 认的内置策略，装完就能跑；
想落到自己的策略组，导入时加 force-policy 覆盖即可。

广告类不在这里做：Advertising 单文件 12MB、EasyPrivacy 1.8MB，
而且 dist/filters.snippet 和 adblock/ 那几档已经覆盖，再收一遍纯属重复。
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
OUT_DIR = ROOT / "lists" / "split"

RAW = "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/QuantumultX"
UA = "qx-kit-listbuilder/1.0 (+https://github.com/wangba2023/qx-kit)"

# (slug, 中文名, 统一策略, 说明, [上游 App 目录])
CATEGORIES = [
    ("stream", "流媒体", "proxy", "追剧听歌，走出境节点",
     ["Netflix", "Disney", "HBO", "HBOAsia", "HBOHK", "HBOUSA", "Hulu", "HuluJP",
      "HuluUSA", "AmazonPrimeVideo", "PrimeVideo", "YouTube", "YouTubeMusic",
      "Spotify", "TikTok", "Twitch", "BiliBiliIntl", "iQIYIIntl", "AppleTV"]),
    ("ai", "AI 服务", "proxy", "OpenAI / Claude / Gemini 这些",
     ["OpenAI", "Anthropic", "Claude", "Gemini", "Copilot"]),
    ("social", "社交", "proxy", "Telegram、X、Meta 系",
     ["Telegram", "TelegramNL", "TelegramSG", "TelegramUS", "Twitter", "Facebook",
      "Instagram", "Reddit", "Discord", "Whatsapp", "Line"]),
    ("dev", "开发工具", "proxy", "GitHub、Docker 拉镜像",
     ["GitHub", "Docker"]),
    ("game", "游戏", "direct", "Steam、主机商店，直连更省流量",
     ["Steam", "SteamCN", "Epic", "PlayStation", "Xbox", "Nintendo", "Blizzard"]),
    ("pay", "支付金融", "direct", "PayPal、Stripe，别让支付走代理",
     ["PayPal", "Stripe"]),
    ("apple", "苹果服务", "direct", "App Store、系统更新、iCloud",
     ["Apple", "AppleDev", "AppleFirmware", "AppleHardware", "iCloud", "iCloudPrivateRelay"]),
    ("ms", "微软", "direct", "微软商店与 Edge",
     ["Microsoft", "MicrosoftEdge"]),
    ("google", "谷歌", "proxy", "搜索、地球、FCM 推送",
     ["Google", "GoogleEarth", "GoogleFCM", "GoogleSearch"]),
    ("pan", "网盘", "proxy", "Google Drive、OneDrive、Dropbox",
     ["GoogleDrive", "OneDrive", "Dropbox"]),
    ("cnvideo", "国内视频", "direct", "B站、爱奇艺、腾讯、优酷、咪咕",
     ["BiliBili", "iQIYI", "TencentVideo", "Youku", "Migu"]),
    ("media", "自建影音", "direct", "Emby 这类自建媒体库",
     ["Emby"]),
]


def fetch_text(url: str, tries: int = 3) -> str:
    last = ""
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
    print(f"! {url[:70]} → {last}", file=sys.stderr)
    return ""


def parse_rules(text: str):
    """把上游规则行拆成 (类型, 值)。第三段以后是上游自己的策略名，丢掉。"""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = [p.strip() for p in s.split(",")]
        if len(parts) < 2:
            continue
        typ, val = parts[0].upper(), parts[1]
        if not typ or not val:
            continue
        # QX 不认的类型直接跳过，免得整份文件被判 Invalid Line
        if typ not in {
            "HOST", "HOST-SUFFIX", "HOST-KEYWORD", "HOST-WILDCARD",
            "IP-CIDR", "IP6-CIDR", "IP-ASN", "GEOIP", "USER-AGENT", "URL-REGEX",
        }:
            continue
        out.append((typ, val))
    return out


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []

    for slug, title, policy, note, apps in CATEGORIES:
        got: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()  # 只在类别内去重：每个文件要能单独用
        missing = []
        for app in apps:
            text = fetch_text(f"{RAW}/{app}/{app}.list")
            if not text:
                missing.append(app)
                continue
            rules = parse_rules(text)
            if not rules:
                missing.append(app)
                continue
            for rule in rules:
                if rule in seen:
                    continue
                seen.add(rule)
                got.append(rule)
        if not got:
            rows.append((slug, title, policy, note, 0, len(apps), missing))
            continue

        body = [
            f"# qx-kit 分流 · {title}",
            f"# {note}",
            f"# {len(got)} 条，来自 {len(apps) - len(missing)} 个上游（blackmatrix7/ios_rule_script）",
            f"# 策略统一写 {policy}；想落到自己的策略组，导入时加 force-policy=你的组名",
            "# 由 scripts/build_lists.py 生成，请勿手工编辑",
            "",
        ]
        body += [f"{typ},{val},{policy}" for typ, val in got]
        path = OUT_DIR / f"{slug}.list"
        path.write_text("\n".join(body) + "\n", encoding="utf-8")
        rows.append((slug, title, policy, note, len(got), len(apps), missing))

    print(f"{'类别':<10}{'条数':>7}  {'策略':<8}{'上游'}")
    total = 0
    for slug, title, policy, note, n, want, missing in rows:
        total += n
        flag = f"  缺 {missing}" if missing else ""
        print(f"{title:<10}{n:>7}  {policy:<8}{want - len(missing)}/{want}{flag}")
    print(f"\n合计 {total:,} 条，输出 {len([r for r in rows if r[4]])} 个文件到 lists/split/")

    if total < 500:
        print("! 条数异常偏少，上游可能改版", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
