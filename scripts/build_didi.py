#!/usr/bin/env python3
"""滴滴出行规则聚合：抓全网滴滴去广告源，归一成 QuanX 写法，与人工校准规则合并。

    python3 scripts/build_didi.py           # 抓取 + 生成
    python3 scripts/build_didi.py --offline # 只用 cache/didi 缓存

产物：
    lists/didi.list      分流清单（域名直连 + 开屏广告拦截）
    dist/didi.snippet    重写清单（纯规则，不带 [rewrite_local] / [mitm] 段落头）
    data/hosts/didi-hosts.txt  MITM 主机名（由 merge_qx.py 并进 dist/hostname.txt）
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
CACHE = ROOT / "cache" / "didi"
SOURCES = ROOT / "data" / "special" / "didi" / "sources.list"
UA = "Quantumult%20X/1.4.1"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

# 只认滴滴系；嘀嗒（didapinche）是另一家，不要混进来
HINT = re.compile(r"didi|xiaojukeji|xiaojuchefu|udache|kuaidadi|hongyibo|starimg", re.I)
EXCLUDE = re.compile(r"didapinche", re.I)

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
    if EXCLUDE.search(s):
        return None
    if not trusted and not HINT.search(s):
        return None

    parts = [p.strip() for p in s.split(",")]
    rtype = parts[0].upper().replace("_", "-")
    if rtype == "URL-REGEX":                                   # Surge 专属，交给重写处理
        return None
    if rtype not in RULE_MAP or len(parts) < 2:
        return None
    qx = RULE_MAP[rtype]
    if qx is None:
        return None
    value = parts[1].lower()
    if qx != "ip-cidr" and not re.match(r"^[\w.*\-]+$", value):
        return None
    policy = POLICY_MAP.get(parts[2].upper()) if len(parts) > 2 and parts[2] else "direct"
    if not policy:
        return None
    extra = None
    if qx == "ip-cidr":
        if "/" not in value:
            value += "/32"
        if not re.match(r"^\d{1,3}(\.\d{1,3}){3}/\d{1,2}$", value):
            return None
        extra = "no-resolve"
    return (policy, qx, value, extra)


def normalize_rewrite(line: str):
    """统一成 QuanX 重写写法 (pattern, type, target)"""
    raw = line.strip()
    body = re.sub(r"^\s*-\s*", "", raw).strip()
    if not body or body.startswith(("#", "//", ";")) or body.startswith("AND,"):
        return None
    if EXCLUDE.search(body) or not HINT.search(body):
        return None

    # Surge URL-REGEX,pattern,REJECT —— 同一件事，QuanX 用重写做
    m = re.match(r"^URL-REGEX\s*,\s*(.+?)\s*,\s*REJECT\s*$", body, re.I)
    if m:
        return (clean_pattern(m.group(1)), "reject-dict", "")
    m = re.match(r"^URL-REGEX\s*,\s*(.+?)\s*,\s*(REJECT-TINYGIF|REJECT)\s*$", body, re.I)
    if m:
        typ = "reject-img" if m.group(2).upper() == "REJECT-TINYGIF" else "reject-dict"
        return (clean_pattern(m.group(1)), typ, "")

    # Surge body rewrite：http-response-jq pattern 'jq'
    m = re.match(r"^http-(?:response|request)-jq\s+(\S+)\s+(.+)$", body, re.I)
    if m:
        return (clean_pattern(m.group(1)), "jsonjq-response-body", m.group(2).strip())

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
    p = p.replace("[0-9]", "\\d").replace("\\d{1}", "\\d")   # [0-9]{1} 与 \d 是同一个意思
    p = p.replace("^https?:\\/\\/", "^https?:\\/\\/")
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
            # MITM 主机名：只收含滴滴关键字的项；%APPEND% 的整行都收（那行是滴滴专属）
            m = re.match(r"^\s*hostname\s*=\s*(.+)$", line, re.I)
            if m:
                payload = m.group(1).strip()
                whole = payload.upper().startswith("%APPEND%") and HINT.search(payload)
                payload = re.sub(r"^%APPEND%\s*", "", payload, flags=re.I)
                for h in payload.split(","):
                    h = h.strip()
                    if not h or EXCLUDE.search(h):
                        continue
                    if not re.match(r"^[\w.*\-]+$", h):
                        continue
                    is_ip = bool(re.match(r"^[\d.]+\*?$|^\d+\.\d+\.\d+\.\*$", h))
                    if HINT.search(h) or (whole and is_ip):
                        hosts[h.lower()] = 1

    def load(fp: Path):
        return fp.read_text(encoding="utf-8").splitlines()

    for l in load(ROOT / "data" / "special" / "didi" / "curated.list"):
        r = normalize_rule(l, trusted=True)
        if r:
            rules[(r[1], r[2])] = r
    for l in load(ROOT / "data" / "special" / "didi" / "curated.snippet"):
        w = normalize_rewrite(l)
        if w:
            rewrites[w[0]] = w                          # 人工校准直接覆盖
    for l in load(ROOT / "data" / "special" / "didi" / "curated.hosts"):
        h = l.strip()
        if h and not h.startswith("#") and re.match(r"^[\w.*\-]+$", h):
            hosts[h.lower()] = 1

    # ---------- 分流清单 ----------
    order = {"reject": 0, "direct": 1, "PROXY": 2}
    rows = sorted(rules.values(), key=lambda r: (order.get(r[0], 9), r[1], r[2]))
    direct = [r for r in rows if r[0] == "direct"]
    reject = [r for r in rows if r[0] == "reject"]
    other = [r for r in rows if r[0] not in ("direct", "reject")]

    out = [
        "#!name=滴滴出行分流（自动生成）",
        f"#!desc=域名直连 {len(direct)} 条 / 广告拦截 {len(reject)} 条；"
        f"由 scripts/build_didi.py 聚合全网来源，生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "# 滴滴走代理会变卡、也更容易触发风控，所以自家域名默认直连；只把开屏与广告分发拦掉。",
        "# 顺序：拦截在前、直连在后。因为直连是 host-suffix 泛匹配，放前面会把下面的拦截吃掉。",
        "# 若首页图片不显示，删掉 curated.list 里 hd.xiaojukeji.com 那两行再更新。",
        "",
        "# ---- 拦截：开屏广告与广告分发（必须在前） ----",
    ]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in reject]
    out += ["", "# ---- 直连：滴滴 / 花小猪自家域名 ----"]
    out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in direct]
    if other:
        out += ["", "# ---- 其它（源里指定的策略） ----"]
        out += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in other]
    (ROOT / "lists" / "didi.list").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---------- 重写清单 ----------
    rw = sorted(rewrites.values(), key=lambda w: (w[1], w[0]))
    head = [
        "#!name=滴滴出行净化",
        f"#!desc={len(rw)} 条重写：开屏广告、首页卡片、底栏、代驾横幅、青桔图片；"
        f"生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "#!author=qx-kit build_didi.py",
        "# 不要带 [rewrite_local] / [mitm] 段落头；主机名在 dist/hostname.txt 里统一粘。",
        "",
    ]
    body = [f"{p} url {t}" + (f" {g}" if g else "") for p, t, g in rw]
    (ROOT / "dist" / "didi.snippet").write_text("\n".join(head + body) + "\n", encoding="utf-8")

    # ---------- MITM 主机名 ----------
    (ROOT / "data").mkdir(exist_ok=True)
    hs = sorted(hosts)
    (ROOT / "data" / "hosts" / "didi-hosts.txt").write_text(
        "# 滴滴的 MITM 主机名（构建中间产物，由 merge_qx.py 并进 dist/hostname.txt）\n"
        "hostname = " + ", ".join(hs) + "\n", encoding="utf-8")

    print(f"\n滴滴规则：直连 {len(direct)} / 拦截 {len(reject)}，重写 {len(rw)}，主机名 {len(hs)}")
    print("输出：lists/didi.list、dist/didi.snippet、data/hosts/didi-hosts.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
