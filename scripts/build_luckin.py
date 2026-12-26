#!/usr/bin/env python3
"""瑞幸咖啡规则聚合：抓上游去广告源，归一成 QuanX 写法，与人工校准规则合并。

    python3 scripts/build_luckin.py           # 抓取 + 生成
    python3 scripts/build_luckin.py --offline # 只用 cache/luckin 缓存

产物：
    lists/luckin.list      分流清单（广告域名 + 腾讯 HTTPDNS 节点整段拦截）
    dist/luckin.snippet    重写清单（纯规则，不带 [rewrite_local] / [mitm] 段落头）
    data/hosts/luckin-hosts.txt  MITM 主机名（由 merge_qx.py 并进 dist/hostname.txt）

为什么两件都要：瑞幸客户端不走系统 DNS，自带 HTTPDNS。只拦域名没用，
必须把 HTTPDNS 的应答节点 reject 掉，它退回普通 DNS 后 MITM 才能稳定命中接口。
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
CACHE = ROOT / "cache" / "luckin"
SPECIAL = ROOT / "data" / "special" / "luckin"
SOURCES = SPECIAL / "sources.list"
UA = "Quantumult%20X/1.4.1"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

# 只认瑞幸系，别把隔壁咖啡混进来
HINT = re.compile(r"lkcoffee|luckin|瑞幸", re.I)

QX_RW_TYPES = {
    "reject", "reject-200", "reject-img", "reject-dict", "reject-array", "reject-regexp",
    "302", "307", "jsonjq-response-body", "jsonjq-request-body",
    "request-header", "response-header", "request-body", "response-body",
    "script-request-header", "script-request-body", "script-response-header",
    "script-response-body", "script-analyze-echo-response",
}
ACTION_MAP = {
    "reject": "reject", "reject-dict": "reject-dict", "reject-array": "reject-array",
    "reject-img": "reject-img", "reject-tinygif": "reject-img",
    "reject-200": "reject-200", "reject-no-drop": "reject", "302": "302", "307": "307",
}
RULE_MAP = {
    "DOMAIN": "host", "HOST": "host",
    "DOMAIN-SUFFIX": "host-suffix", "HOST-SUFFIX": "host-suffix",
    "DOMAIN-KEYWORD": "host-keyword", "HOST-KEYWORD": "host-keyword",
    "IP-CIDR": "ip-cidr", "IP6-CIDR": None, "IP-CIDR6": None,
}
POLICY_MAP = {"REJECT": "reject", "REJECT-DROP": "reject", "REJECT-TINYGIF": "reject",
              "DIRECT": "direct", "PROXY": "PROXY"}


def fetch(url: str, offline: bool) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(url.encode()).hexdigest()[:12] + "_" + re.sub(r"\W+", "_", url.split("/")[-1])[:40]
    f = CACHE / key
    if offline and f.exists():
        return f.read_text(encoding="utf-8", errors="replace")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=45) as r:
            text = r.read().decode("utf-8", errors="replace")
        f.write_text(text, encoding="utf-8")
        return text
    except Exception as e:                                     # noqa: BLE001
        if f.exists():
            print(f"  ! 抓取失败，用缓存：{url} ({e})")
            return f.read_text(encoding="utf-8", errors="replace")
        print(f"  ! 抓取失败且无缓存，跳过：{url} ({e})")
        return ""


def normalize_rule(line: str, trusted: bool = False):
    """统一成 QuanX 分流写法 (policy, type, value, extra)"""
    s = line.strip().strip('"').strip("'").lstrip("-").strip()
    s = re.sub(r"\s*(#|//).*$", "", s).strip()
    if not s or s.startswith(("#", "//", ";")) or s.startswith("AND,"):
        return None
    parts = [p.strip() for p in s.split(",")]
    if not parts:
        return None
    rtype = parts[0].upper().replace("_", "-")
    if rtype in ("IP-CIDR", "IP-CIDR6"):
        # IP 段不带域名，没法用关键字过滤；只收人工校准里给的那几条
        if not trusted or len(parts) < 2:
            return None
    elif not trusted and not HINT.search(s):
        return None
    if rtype not in RULE_MAP or len(parts) < 2:
        return None
    qx = RULE_MAP[rtype]
    if qx is None:
        return None
    value = parts[1].lower()
    if qx != "ip-cidr" and not re.match(r"^[\w.*\-]+$", value):
        return None
    policy = POLICY_MAP.get(parts[2].upper()) if len(parts) > 2 and parts[2] else "reject"
    if not policy:
        return None
    extra = None
    if qx == "ip-cidr":
        if "/" not in value:
            value += "/32"
        if not re.match(r"^\d{1,3}(\.\d{1,3}){3}/\d{1,2}$", value):
            return None
    return (policy, qx, value, extra)


def normalize_rewrite(line: str):
    """统一成 QuanX 重写写法 (pattern, type, target)"""
    raw = line.strip()
    body = re.sub(r"^\s*-\s*", "", raw).strip()
    if not body or body.startswith(("#", "//", ";")) or body.startswith("AND,"):
        return None
    if not HINT.search(body):
        return None

    # Surge URL Rewrite：pattern - reject-dict [target]
    m = re.match(r"^(\S+)\s+-\s+(\S+)(?:\s+(.*))?$", body)
    if m:
        typ = ACTION_MAP.get(m.group(2).lower())
        if typ:
            return (clean_pattern(m.group(1)), typ, (m.group(3) or "").strip())
        return None

    # QuanX 原生：pattern url <type> [target]
    t = re.sub(r'^"|",?$', "", body).split(None, 2)
    if len(t) >= 3 and t[1].lower() == "url":
        typ = t[2].split()[0].lower()
        if typ in QX_RW_TYPES:
            return (clean_pattern(t[0]), typ, t[2][len(typ):].strip())
    return None


def clean_pattern(p: str) -> str:
    p = p.strip().strip('"').replace(":443", "")
    p = p.replace("[0-9]", "\\d").replace("\\d{1}", "\\d")
    if p.startswith("^https:\\/\\/"):
        p = "^https?:\\/\\/" + p[len("^https:\\/\\/"):]
    elif p.startswith("^http:\\/\\/"):
        p = "^https?:\\/\\/" + p[len("^http:\\/\\/"):]
    return p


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
                rewrites.setdefault(w[0], w)
            m = re.match(r"^\s*hostname\s*=\s*(.+)$", line, re.I)
            if m:
                payload = re.sub(r"^%APPEND%\s*", "", m.group(1).strip(), flags=re.I)
                for h in payload.split(","):
                    h = h.strip()
                    if h and re.match(r"^[\w.*\-]+$", h) and HINT.search(h):
                        hosts[h.lower()] = 1

    # 人工校准覆盖抓取结果
    for l in (SPECIAL / "curated.list").read_text(encoding="utf-8").splitlines():
        r = normalize_rule(l, trusted=True)
        if r:
            rules[(r[1], r[2])] = r
    for l in (SPECIAL / "curated.snippet").read_text(encoding="utf-8").splitlines():
        w = normalize_rewrite(l)
        if w:
            rewrites[w[0]] = w
    for l in (SPECIAL / "curated.hosts").read_text(encoding="utf-8").splitlines():
        h = l.strip()
        if h and not h.startswith("#") and re.match(r"^[\w.*\-]+$", h):
            hosts[h.lower()] = 1

    # ---------- 分流清单 ----------
    domain_rej = sorted((r for r in rules.values() if r[1] == "host" and r[0] == "reject"),
                        key=lambda r: r[2])
    ip_rej = sorted((r for r in rules.values() if r[1] == "ip-cidr" and r[0] == "reject"),
                    key=lambda r: r[2])
    rest = sorted((r for r in rules.values()
                   if r[0] != "reject" or r[1] not in ("host", "ip-cidr")),
                  key=lambda r: (r[0], r[1], r[2]))

    out = [
        "#!name=瑞幸咖啡分流（自动生成）",
        f"#!desc=广告域名 {len(domain_rej)} 条 / HTTPDNS 节点 {len(ip_rej)} 条；"
        f"由 scripts/build_luckin.py 聚合，生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "# 瑞幸走 HTTPDNS，域名拦截挡不住；必须把腾讯 HTTPDNS 的应答节点 reject，",
        "# 让客户端退回普通 DNS，dist/luckin.snippet 的 MITM 才能稳定命中。",
        "# 顺序：IP 在前、域名在后。IP 拦的是解析结果，先命中才能逼它换 DNS。",
        "",
        "# ---- HTTPDNS 应答节点（119.29.29.x / 119.28.28.x）----",
    ]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in ip_rej]
    out += ["", "# ---- 广告控制域名 ----"]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in domain_rej]
    if rest:
        out += ["", "# ---- 其它 ----"]
        out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in rest]
    (ROOT / "lists" / "luckin.list").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---------- 重写清单 ----------
    rw = sorted(rewrites.values(), key=lambda w: (w[1], w[0]))
    head = [
        "#!name=瑞幸咖啡去广告",
        f"#!desc={len(rw)} 条重写：开屏广告、首页/菜单页弹窗、我的页促销双卡与横幅、"
        f"分类间横幅、新人/AR 营销、任务推送条、跑马灯、底栏特惠角标；"
        f"生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "#!author=qx-kit build_luckin.py（上游：杏九 XinG9102）",
        "# 不要带 [rewrite_local] / [mitm] 段落头；主机名在 dist/hostname.txt 里统一粘。",
        "",
    ]
    body = [f"{p} url {t}" + (f" {g}" if g else "") for p, t, g in rw]
    (ROOT / "dist" / "luckin.snippet").write_text("\n".join(head + body) + "\n", encoding="utf-8")

    # ---------- MITM 主机名 ----------
    hs = sorted(hosts)
    (ROOT / "data" / "hosts" / "luckin-hosts.txt").write_text(
        "# 瑞幸的 MITM 主机名（构建中间产物，由 merge_qx.py 并进 dist/hostname.txt）\n"
        "hostname = " + ", ".join(hs) + "\n", encoding="utf-8")

    print(f"\n瑞幸规则：广告域名 {len(domain_rej)} / HTTPDNS {len(ip_rej)}，"
          f"重写 {len(rw)}，主机名 {len(hs)}")
    print("输出：lists/luckin.list、dist/luckin.snippet、data/hosts/luckin-hosts.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
