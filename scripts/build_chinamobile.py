#!/usr/bin/env python3
"""中国移动规则聚合：抓全网中国移动（10086）去广告源，归一成 QuanX 写法，与人工校准规则合并。

    python3 scripts/build_chinamobile.py           # 抓取 + 生成
    python3 scripts/build_chinamobile.py --offline # 只用 cache/china-mobile 缓存

产物：
    lists/china-mobile.list      分流清单（广告拦截 + 自家域名直连）
    dist/china-mobile.snippet    重写清单（纯规则，不带 [rewrite_local] / [mitm] 段落头）
    data/hosts/china-mobile-hosts.txt  MITM 主机名（由 merge_qx.py 并进 dist/hostname.txt）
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
CACHE = ROOT / "cache" / "china-mobile"
SOURCES = ROOT / "data" / "special" / "china-mobile" / "sources.list"
UA = "Quantumult%20X/1.4.1"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

# 只认中国移动系；联通(10010/unicom)、电信(189/telecom) 不要混进来
HINT = re.compile(
    r"10086|chinamobile|migu|monternet|cmpassport|cmecloud|mmarket|andfx|cmcc|139\.com|coc\.10086",
    re.I,
)
EXCLUDE = re.compile(r"10010\.com|chinaunicom|189\.cn|chinatelecom", re.I)
# 和彩云 / 移动云盘不属于"中国移动 App"，且有重写依赖外部 JS，本模块不收
EXCLUDE_RW = re.compile(r"caiyun|mcloud|yun\.139|jzts\.cmpassport|139\.com", re.I)

# 源之间语义重复的写法：保留 curated 那版（host 组带 app、点已转义），其余丢掉
# 用「去掉反斜杠后的扁平文本」比较，否则 \. 会把同一件事判成两条
DROP_FLAT = (
    "(client.app.coc|h.app.coc|app)",
    "(explorePage/getAdverList|init/startInit)",
    "client.app.coc.10086.cn/biz-orange/DN/explorePage/getAdverList",
    "client.app.coc.10086.cn/biz-orange/DN/init/startInit",
)
DROP_RAW = ("welcome.do",)          # 点没转义的写法，与 welcome\.do 是同一个接口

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

    # blackmatrix7 之类用自定义策略名（ChinaMobile / 全球直连…）：落到 direct，
    # 因为本模块收录的全是移动自家域名，走代理只会变慢、更容易被判异地登录。
    policy = "direct"
    if len(parts) > 2 and parts[2]:
        policy = POLICY_MAP.get(parts[2].upper().split("-")[-1], "direct")
        if parts[2].upper().startswith("REJECT"):
            policy = "reject"
        elif parts[2].upper() == "PROXY":
            policy = "PROXY"
    extra = None
    if qx == "ip-cidr":
        if "/" not in value:
            value += "/32"
        if not re.match(r"^\d{1,3}(\.\d{1,3}){3}/\d{1,2}$", value):
            return None
        extra = "no-resolve"
    return (policy, qx, value, extra)


def clean_pattern(p: str) -> str:
    p = p.strip().strip('"').replace(":443", "")
    p = p.replace("https?+:", "https?:")            # gjwj666 里的笔误
    p = p.replace("[0-9]", "\\d").replace("\\d{1}", "\\d")
    if not p.startswith("^") and re.match(r"^https?", p):
        p = "^" + p
    if p.startswith("^https:\\/\\/"):
        p = "^https?:\\/\\/" + p[len("^https:\\/\\/"):]
    elif p.startswith("^http:\\/\\/"):
        p = "^https?:\\/\\/" + p[len("^http:\\/\\/"):]
    return p


def normalize_rewrite(line: str):
    """统一成 QuanX 重写写法 (pattern, type, target)"""
    raw = line.strip()
    body = re.sub(r"^\s*-\s*", "", raw).strip()
    if not body or body.startswith(("#", "//", ";")) or body.startswith("AND,"):
        return None
    probe = body.replace("\\", "")          # 源里的 \. 与 . 是同一个意思，比较前先抹平
    if EXCLUDE.search(probe) or EXCLUDE_RW.search(probe) or not HINT.search(probe):
        return None

    # Surge URL-REGEX,pattern,REJECT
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

    # Surge 模块的 [URL Rewrite] 段是两段式：pattern reject（没有横线）
    m = re.match(r"^(\S+)\s+(\S+)\s*$", body)
    if m and m.group(2).lower() in ACTION_MAP and not re.search(r"[,]", m.group(1)):
        return (clean_pattern(m.group(1)), ACTION_MAP[m.group(2).lower()], "")

    # QuanX 原生：pattern url <type> [target]
    t = re.sub(r'^"|",?$', "", body).split(None, 2)
    if len(t) >= 3 and t[1].lower() == "url":
        typ = t[2].split()[0].lower()
        if typ in QX_RW_TYPES:
            return (clean_pattern(t[0]), typ, t[2][len(typ):].strip())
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
            if w:
                flat = w[0].replace("\\", "")
                if any(d in flat for d in DROP_FLAT) or any(d in w[0] for d in DROP_RAW):
                    w = None
            if w and w[0].startswith(("^", "http")):
                rewrites.setdefault(w[0], w)
            # MITM 主机名：只收命中移动关键词的单个主机名，整行大合集不要（会污染）
            m = re.match(r"^\s*hostname\s*=\s*(.+)$", line, re.I)
            if m:
                payload = re.sub(r"^%APPEND%\s*", "", m.group(1).strip(), flags=re.I)
                for h in payload.split(","):
                    h = h.strip()
                    if not h or EXCLUDE.search(h) or EXCLUDE_RW.search(h) or not HINT.search(h):
                        continue
                    if not re.match(r"^[\w.*\-]+$", h):
                        continue
                    hosts[h.lower()] = 1

    for name, reader in (
        ("curated.list", lambda l: normalize_rule(l, trusted=True)),
        ("curated.snippet", normalize_rewrite),
    ):
        for l in (ROOT / "data" / "special" / "china-mobile" / name).read_text(encoding="utf-8").splitlines():
            r = reader(l)
            if not r:
                continue
            if name == "curated.list":
                rules[(r[1], r[2])] = r
            else:
                rewrites[r[0]] = r                        # 人工校准直接覆盖源里的同名 pattern

    for l in (ROOT / "data" / "special" / "china-mobile" / "curated.hosts").read_text(encoding="utf-8").splitlines():
        h = l.strip()
        if h and not h.startswith("#") and re.match(r"^[\w.*\-]+$", h):
            hosts[h.lower()] = 1

    # ---------- 分流清单 ----------
    reject = sorted([r for r in rules.values() if r[0] == "reject"], key=lambda r: (r[1], r[2]))
    direct = sorted([r for r in rules.values() if r[0] == "direct"], key=lambda r: (r[1], r[2]))
    other = sorted([r for r in rules.values() if r[0] not in ("reject", "direct")], key=lambda r: (r[1], r[2]))

    def fmt(r):
        p, t, v, e = r
        return f"{t}, {v}, {p}" + (f", {e}" if e else "")

    out = [
        "#!name=中国移动分流（自动生成）",
        f"#!desc=广告拦截 {len(reject)} 条 / 自家域名直连 {len(direct)} 条；"
        f"由 scripts/build_chinamobile.py 聚合全网来源，生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "# 移动自家域名（10086.cn / chinamobile.com / migu / 139）走代理会变慢，也更容易被判异地，",
        "# 所以直连；只把广告分发与统计域名拦掉。",
        "# 顺序：拦截在前、直连在后。直连是 host-suffix 泛匹配，放前面会把下面的具体 host 拦截吃掉。",
        "",
        "# ---- 拦截：广告分发与统计（必须在前） ----",
    ]
    out += [fmt(r) for r in reject]
    out += ["", "# ---- 直连：中国移动自家域名 ----"]
    out += [fmt(r) for r in direct]
    if other:
        out += ["", "# ---- 其它（源里指定的策略） ----"]
        out += [fmt(r) for r in other]
    (ROOT / "lists" / "china-mobile.list").write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---------- 重写清单 ----------
    rw = sorted(rewrites.values(), key=lambda w: (w[1], w[0]))
    head = [
        "#!name=中国移动净化",
        f"#!desc={len(rw)} 条重写：开屏广告、探索页广告位、首页弹窗、掉落广告、toast、直播悬浮球、"
        f"省级 App 首页容器；生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "#!author=qx-kit build_chinamobile.py",
        "# 不要带 [rewrite_local] / [mitm] 段落头；主机名在 dist/hostname.txt 里统一粘。",
        "# 装好后若广告还在，去 App 设置里清缓存或重装再试（移动 App 会本地缓存开屏物料）。",
        "",
    ]
    body = [f"{p} url {t}" + (f" {g}" if g else "") for p, t, g in rw]
    (ROOT / "dist" / "china-mobile.snippet").write_text("\n".join(head + body) + "\n", encoding="utf-8")

    # ---------- MITM 主机名 ----------
    (ROOT / "data").mkdir(exist_ok=True)
    hs = sorted(hosts)
    (ROOT / "data" / "hosts" / "china-mobile-hosts.txt").write_text(
        "# 中国移动的 MITM 主机名（构建中间产物，由 merge_qx.py 并进 dist/hostname.txt）\n"
        "hostname = " + ", ".join(hs) + "\n", encoding="utf-8")

    print(f"\n中国移动规则：拦截 {len(reject)} / 直连 {len(direct)}，重写 {len(rw)}，主机名 {len(hs)}")
    print("输出：lists/china-mobile.list、dist/china-mobile.snippet、data/hosts/china-mobile-hosts.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
