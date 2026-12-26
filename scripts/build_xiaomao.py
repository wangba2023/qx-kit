#!/usr/bin/env python3
"""接入 XiaoMao 脚本库（QxScript）的去广告分流清单。

小毛库主体是 1181 个 App 的 JS 脚本（改写响应体解锁 VIP），那部分需要
script + MITM，不能降级成 reject 规则，所以这里只接它的「分流清单」：
  filter/AdAway.list        ~9.6k 条 HOST/HOST-SUFFIX 级广告拦截
  filter/AdBlock.list       补充拦截（携程/萤石等）
  filter/XiaoHongShu-adBlock.list  小红书专项（整段 IP 拦截，单列一份）

上游写法是大写 Surge 风格（HOST,xx,REJECT），还混着 QuanX 不认的
HOST-WILDCARD / IP6-CIDR / USER-AGENT，这里统一清洗。
"""
import gzip
import io
import pathlib
import re
import sys
import urllib.request
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "lists"
DATA = ROOT / "data"
BASE = "https://raw.githubusercontent.com/xiaomaoJT/QxScript/main/filter/"
UA = {"User-Agent": "Mozilla/5.0 (qx-kit builder)"}

TYPE_MAP = {
    "host": "host",
    "host-suffix": "host-suffix",
    "host-keyword": "host-keyword",
    "ip-cidr": "ip-cidr",
    "domain": "host",
    "domain-suffix": "host-suffix",
    "domain-keyword": "host-keyword",
}
# QuanX 不认，或需要策略组/脚本才能生效，直接丢
DROP = {"host-wildcard", "ip6-cidr", "ip-cidr6", "user-agent", "process-name",
        "url-regex", "geoip", "final"}

HEADER = """# qx-kit · XiaoMao 去广告合集
# 源：https://github.com/xiaomaoJT/QxScript  filter/AdAway.list + AdBlock.list
# 上游为大写 Surge 写法，已归一化为 QuanX 小写格式；HOST-WILDCARD / IP6-CIDR /
# USER-AGENT 等 QuanX 不认的类型已剔除。共 {n} 条，每次流水线重建。
"""

XHS_HEADER = """# qx-kit · 小红书广告分流（XiaoMao）
# 源：https://github.com/xiaomaoJT/QxScript  filter/XiaoHongShu-adBlock.list
# 注意：含整段 IP 拦截，开启后可能出现「网络不太顺畅，再瞅瞅」，重复刷新 1-3 次即可。
# 共 {n} 条。
"""


def fetch(name: str) -> str:
    url = BASE + name
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


def clean(line: str):
    """返回归一化后的一行，或 None 表示丢弃。"""
    s = line.strip()
    if not s or s.startswith("#") or s.startswith(";") or s.startswith("//"):
        return None
    parts = [p.strip() for p in s.split(",")]
    if len(parts) < 3:
        return None
    typ = parts[0].lower()
    if typ in DROP:
        return None
    typ = TYPE_MAP.get(typ)
    if not typ:
        return None
    val = parts[1].strip(" '\"")
    if not val or " " in val or "*" in val or not re.match(r"^[\w.\-:/\[\]]+$", val):
        return None
    if typ == "ip-cidr":
        if "/" not in val:
            val += "/32"
        if not re.match(r"^[\d.]+/\d{1,2}$", val):
            return None
        return f"ip-cidr, {val}, reject, no-resolve"
    if typ == "host-keyword" and len(val) < 3:
        return None
    return f"{typ}, {val.lower() if typ.startswith('host') else val}, reject"


def build_merged() -> list[str]:
    seen, out, stat = set(), [], Counter()
    for name in ("AdAway.list", "AdBlock.list"):
        for raw in fetch(name).splitlines():
            row = clean(raw)
            if not row:
                continue
            key = row.split(",")[1].strip().lower()
            if key in seen:
                stat["dup"] += 1
                continue
            seen.add(key)
            out.append(row)
    out.sort(key=lambda r: (r.split(",")[0], r.split(",")[1]))
    return out


def build_xhs() -> list[str]:
    out, seen = [], set()
    for raw in fetch("XiaoHongShu-adBlock.list").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = [p.strip() for p in s.split(",")]
        if len(parts) < 3:
            continue
        typ = parts[0].lower()
        if typ not in ("host", "host-suffix", "host-keyword", "ip-cidr"):
            continue
        val = parts[1]
        pol = parts[2].lower()
        if typ == "ip-cidr":
            if "/" not in val:
                val += "/32"
            row = f"ip-cidr, {val}, {pol}, no-resolve"
        else:
            row = f"{typ}, {val.lower()}, {pol}"
        if row in seen:
            continue
        seen.add(row)
        out.append(row)
    # 直连兜底放最后（小红书 edith 接口直连是上游写法，保留）
    out.sort(key=lambda r: (0 if "reject" in r else 1, r))
    return out


def main() -> int:
    OUT.mkdir(exist_ok=True)
    DATA.mkdir(exist_ok=True)

    merged = build_merged()
    if len(merged) < 1000:
        print(f"✗ 只抓到 {len(merged)} 条，上游可能改路径了，放弃写入")
        return 1
    (OUT / "xiaomao-adaway.list").write_text(
        HEADER.format(n=len(merged)) + "\n".join(merged) + "\n", encoding="utf-8")

    xhs = build_xhs()
    if xhs:
        (OUT / "xiaomao-xhs.list").write_text(
            XHS_HEADER.format(n=len(xhs)) + "\n".join(xhs) + "\n", encoding="utf-8")

    hosts = sorted({r.split(",")[1].strip().lower() for r in merged
                    if r.startswith("host")})
    (DATA / "xiaomao-domains.txt").write_text("\n".join(hosts) + "\n", encoding="utf-8")

    kinds = Counter(r.split(",")[0] for r in merged)
    print(f"XiaoMao 去广告合集：{len(merged)} 条 {dict(kinds)}")
    print(f"小红书专项：{len(xhs)} 条；主机名 {len(hosts)} 个")
    print("输出：lists/xiaomao-adaway.list、lists/xiaomao-xhs.list、data/xiaomao-domains.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
