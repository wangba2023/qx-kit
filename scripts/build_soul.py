#!/usr/bin/env python3
"""Soul 规则聚合：把全网来源里所有 Soul 相关规则抓下来，与人工校准规则合并，
输出 QuanX 可直接引用的三份文件。

    python3 scripts/build_soul.py           # 抓取 + 生成
    python3 scripts/build_soul.py --offline # 只用缓存，不联网

产物：
    lists/soul.list      分流清单（直连 / 拦截 / 代理兜底）
    dist/soul.snippet    重写清单（纯规则，不带 [rewrite_local] / [mitm] 段落头）
    data/hosts/soul-hosts.txt  MITM 主机名（由 merge_qx.py 并进 dist/hostname.txt）
"""

import argparse
import hashlib
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
CACHE = ROOT / "cache" / "soul"
SOURCES = ROOT / "data" / "special" / "soul" / "sources.list"
UA = "Quantumult%20X/1.4.1"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

# QuanX 重写类型（jsonjq / echo-response 是 QuanX 原生写法，别照 Surge 处理）
QX_RW_TYPES = {
    "reject", "reject-200", "reject-img", "reject-dict", "reject-array", "reject-regexp",
    "302", "307", "jsonjq-response-body", "jsonjq-request-body",
    "request-header", "response-header", "request-body", "response-body",
    "script-request-header", "script-request-body", "script-response-header",
    "script-response-body", "script-analyze-echo-response",
}
# Surge / Loon / Stash 的动作 -> QuanX 类型
ACTION_MAP = {
    "reject": "reject", "reject-dict": "reject-dict", "reject-array": "reject-array",
    "reject-img": "reject-img", "reject-tinygif": "reject-img", "reject-200": "reject-200",
    "reject-no-drop": "reject", "302": "302", "307": "307",
}
RULE_MAP = {
    "DOMAIN": "host", "HOST": "host",
    "DOMAIN-SUFFIX": "host-suffix", "HOST-SUFFIX": "host-suffix",
    "DOMAIN-KEYWORD": "host-keyword", "HOST-KEYWORD": "host-keyword",
    "IP-CIDR": "ip-cidr", "IP6-CIDR": None, "IP-CIDR6": None,
}
POLICY_MAP = {
    "REJECT": "reject", "REJECT-DROP": "reject", "REJECT-TINYGIF": "reject",
    "DIRECT": "direct", "PROXY": "PROXY",
}
SOUL_HINT = re.compile(r"soulapp|soul-ad|soul\.", re.I)


def fetch(url: str, offline: bool) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(url.encode()).hexdigest()[:12] + "_" + re.sub(r"\W+", "_", url.split("/")[-1])[:40]
    f = CACHE / key
    if offline and f.exists():
        return f.read_text(encoding="utf-8", errors="replace")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=40) as r:
            text = r.read().decode("utf-8", errors="replace")
        f.write_text(text, encoding="utf-8")
        return text
    except Exception as e:                                    # noqa: BLE001
        if f.exists():
            print(f"  ! 抓取失败，用缓存：{url} ({e})")
            return f.read_text(encoding="utf-8", errors="replace")
        print(f"  ! 抓取失败且无缓存，跳过：{url} ({e})")
        return ""


def normalize_rule(line: str, trusted: bool = False):
    """统一成 QuanX 分流写法，无法确定策略的返回 None"""
    s = line.strip().strip('"').strip("'")
    s = s.lstrip("-").strip()                                  # YAML 列表项
    s = re.sub(r"\s*#.*$", "", s).strip()
    if not s or s.startswith("#") or s.startswith("//"):
        return None
    if not trusted and not SOUL_HINT.search(s):
        return None

    # hosts 形式：127.0.0.1 xxx.soulapp.cn
    m = re.match(r"^(?:0\.0\.0\.0|127\.0\.0\.1)\s+([\w.\-]+)$", s)
    if m:
        return ("reject", "host", m.group(1).lower(), None)

    parts = [p.strip() for p in s.split(",")]
    rtype = parts[0].upper().replace("_", "-")
    if rtype not in RULE_MAP:
        return None
    qx = RULE_MAP[rtype]
    if qx is None:
        return None                                           # IPv6 规则 QuanX 引用不认
    if len(parts) < 2:
        return None
    value = parts[1].lower()
    if not re.match(r"^[\w.*\-]+$", value) and qx != "ip-cidr":
        return None
    policy = POLICY_MAP.get(parts[2].upper()) if len(parts) > 2 and parts[2] else "PROXY"
    if not policy:
        return None
    extra = None
    if qx == "ip-cidr":
        if "/" not in value:
            value += "/32"
        ip = value.split("/")[0]
        if not re.match(r"^\d{1,3}(\.\d{1,3}){3}$", ip):
            return None
        extra = "no-resolve"
    return (policy, qx, value, extra)


def normalize_rewrite(line: str):
    """统一成 QuanX 重写写法"""
    raw = line.strip()
    body = re.sub(r"^\s*-\s*", "", raw)                        # YAML 列表项
    body = re.sub(r"\s*//\s*$", "", body).strip()
    if not body or body.startswith("#") or body.startswith("//"):
        return None
    if not SOUL_HINT.search(body):
        return None

    # Stash / Loon 写法：^pattern - reject-dict
    m = re.match(r"^(\S+)\s+-\s+(\S+)(?:\s+(.*))?$", body)
    if m:
        typ = ACTION_MAP.get(m.group(2).lower())
        if typ:
            return (m.group(1), typ, (m.group(3) or "").strip())
        return None

    # QuanX 写法：pattern url <type> [target]，或 JSON 里 "pattern": "url type target"
    t = re.sub(r'^"|",?$', "", body).split(None, 2)
    if len(t) >= 3 and t[1].lower() == "url":
        typ = t[2].split()[0].lower()
        if typ in QX_RW_TYPES:
            return (t[0], typ, t[2][len(typ):].strip())
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="只用缓存")
    args = ap.parse_args()

    urls = [l.strip() for l in SOURCES.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]

    rules, rewrites, hosts = {}, {}, {}
    for u in urls:
        print(f"· {u}")
        text = fetch(u, args.offline)
        if not text:
            continue
        for line in text.splitlines():
            r = normalize_rule(line)
            if r:
                rules[(r[1], r[2])] = r
            w = normalize_rewrite(line)
            if w and w[0].startswith(("^", "http")):
                rewrites[(w[0], w[1])] = w
            m = re.match(r"^\s*-\s*([\w.*\-]+\.soulapp\.cn)\s*$", line)
            if m:
                hosts[m.group(1).lower().replace("api*.", "*.")] = 1
            m = re.match(r"^\s*hostname\s*=\s*(.+)$", line, re.I)
            if m:
                for h in m.group(1).split(","):
                    h = h.strip()
                    if h and SOUL_HINT.search(h):
                        hosts[h] = 1

    # 人工校准的规则优先（覆盖抓取结果）
    def load(fp: Path):
        return [l for l in fp.read_text(encoding="utf-8").splitlines()]

    for l in load(ROOT / "data" / "special" / "soul" / "curated.list"):
        r = normalize_rule(l, trusted=True)
        if r:
            rules[(r[1], r[2])] = r
    for l in load(ROOT / "data" / "special" / "soul" / "curated.snippet"):
        w = normalize_rewrite(l)
        if w:
            rewrites[(w[0], w[1])] = w
    for l in load(ROOT / "data" / "special" / "soul" / "curated.hosts"):
        h = l.strip()
        if h and not h.startswith("#"):
            hosts[h.lower()] = 1

    # ---------- 分流清单 ----------
    order = {"direct": 0, "reject": 1, "PROXY": 2}
    rows = sorted(rules.values(), key=lambda r: (order.get(r[0], 9), r[1], r[2]))
    direct = [r for r in rows if r[0] == "direct"]
    reject = [r for r in rows if r[0] == "reject"]
    proxy = [r for r in rows if r[0] == "PROXY"]

    out = [
        "#!name=Soul 分流（自动生成）",
        f"#!desc=Soul 直连 {len(direct)} 条 / 拦截 {len(reject)} 条 / 代理 {len(proxy)} 条；"
        f"由 scripts/build_soul.py 聚合全网来源，生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "# 顺序有意义：先直连、再拦截，最后才是 host-keyword 代理兜底，否则兜底会把拦截项吃掉。",
        "# 策略名 PROXY 是 QuanX 内置代理组，改名要按你自己的策略组来。",
        "",
        "# ---- 直连：图片 CDN、属地接口 ----",
    ]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in direct]
    out += ["", "# ---- 拦截：广告域名与广告 IP ----"]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in reject]
    out += ["", "# ---- 代理兜底：其余 Soul 域名与服务器 IP（换出口 IP 用，策略名 PROXY 可按自己配置改） ----"]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in proxy]
    (ROOT / "lists" / "soul.list").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---------- 重写清单 ----------
    rw = sorted(rewrites.values(), key=lambda w: (w[1], w[0]))
    head = [
        "#!name=Soul 净化",
        f"#!desc={len(rw)} 条重写：开屏广告、推荐流广告位、礼物榜、版本弹窗等；"
        f"生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "#!author=qx-kit build_soul.py",
        "# 不要带 [rewrite_local] / [mitm] 段落头；主机名在 dist/hostname.txt 里统一粘。",
        "",
    ]
    body = [f"{p} url {t}" + (f" {g}" if g else "") for p, t, g in rw]
    (ROOT / "dist" / "soul.snippet").write_text("\n".join(head + body) + "\n", encoding="utf-8")

    # ---------- MITM 主机名 ----------
    (ROOT / "data").mkdir(exist_ok=True)
    hs = sorted(hosts)
    (ROOT / "data" / "hosts" / "soul-hosts.txt").write_text(
        "# Soul 的 MITM 主机名（构建中间产物，由 merge_qx.py 并进 dist/hostname.txt）\n"
        "hostname = " + ", ".join(hs) + "\n", encoding="utf-8")

    print(f"\nSoul 规则：直连 {len(direct)} / 拦截 {len(reject)} / 代理 {len(proxy)}，"
          f"重写 {len(rw)}，主机名 {len(hs)}")
    print(f"输出：lists/soul.list、dist/soul.snippet、data/hosts/soul-hosts.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
