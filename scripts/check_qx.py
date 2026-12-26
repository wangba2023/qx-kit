#!/usr/bin/env python3
"""Quantumult X 清单语法自检。

QuanX 认的类型只有下面这些，Surge 的 domain-keyword / domain-suffix /
ip6-cidr / host-wildcard 混进来会让整份清单报 Invalid Line 而失效。
"""
import pathlib
import re
import sys

# QuanX 的 filter_remote 实测不认 ip-cidr6（会整份 Invalid Line），别写进清单
VALID = {
    "host", "host-suffix", "host-keyword",
    "ip-cidr", "geoip", "ip-asn",
    "user-agent", "url-regex", "final",
}
# 少见的兼容写法，QuanX 也吃，但不建议用
ALIAS = {"ip6-cidr": "ip-cidr", "ip-cidr6": "ip-cidr"}
NEED_TARGET = {"ip-cidr", "ip-cidr6", "geoip", "ip-asn", "url-regex", "final"}

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
# App 分片单独成目录，逐份校验；数量多，静默通过，只在出错时点名
APP_SNIPPET = ROOT / "dist" / "apps"
XM_SNIPPET = ROOT / "dist" / "scripts"
APP_LIST = ROOT / "lists" / "apps"
TARGETS = (sorted((ROOT / "dist").glob("*.snippet"))
           + sorted((ROOT / "dist").glob("*.list"))
           + sorted((ROOT / "lists").glob("*.list"))
           + sorted((ROOT / "adblock").glob("*.list"))
           + sorted(APP_SNIPPET.glob("*.snippet"))
           + sorted(APP_LIST.glob("*.list"))
           + sorted(XM_SNIPPET.glob("*.snippet")))
# 这些不是规则清单：一个是远程资源描述，其余是重写/主机名模块
SKIP = {"sources.normalized.list", "rewrite.snippet", "rewrites.snippet",
        "hostname.snippet", "hostnames.snippet", "meta.snippet"}
RULE_SECTION = ("filter_local", "filter_remote")

META = re.compile(r"^#!|^#|^;|^\s*$")


PURE_LIST = ("filters.snippet", "adblock-mini.list", "adblock-standard.list",
             "adblock-full.list", "adblock-keywords.list",
             "bank-direct.list", "bank-filter.list", "DouYin.list", "soul.list", "didi.list",
             "china-mobile.list", "xiaomao-adaway.list", "xiaomao-xhs.list",
             "chxm-fake.list", "chxm-fanqiead.list")


REWRITE_ONLY = ("merged.snippet", "bank.snippet", "soul.snippet", "didi.snippet",
                "china-mobile.snippet")


def check_rewrite(path: pathlib.Path):
    """重写资源只检查两件事：不能有段落头、模块头必须是紧凑写法"""
    bad = []
    for no, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.strip()
        if re.match(r"^\[.+\]$", line):
            bad.append((no, line, "重写资源里不能有段落头，QuanX 会整份判 Invalid Line"))
        elif re.match(r"^#!\w+\s+=", line):
            bad.append((no, line, "模块头用了 Surge 写法（#!name = ），会被当 Surge 模块并自动开解析器"))
    return bad


def check(path: pathlib.Path):
    bad = []
    pure = path.name in PURE_LIST or path.parent == APP_LIST
    section = None
    for no, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.strip()
        m = re.match(r"^\[(.+)\]$", line)
        if m:
            if pure:
                bad.append((no, line, "纯清单里不能出现段落头，QuanX 会整份判 Invalid Line"))
                continue
            section = m.group(1).strip().lower()
            continue
        if not line or META.match(line):
            # QuanX 只认紧凑写法 #!name=xxx；带空格的 #!name = xxx 会被当成 Surge 模块，
            # 进而自动开启「资源解析器」
            if re.match(r"^#!\w+\s+=", line):
                bad.append((no, line, "模块头用了 Surge 写法（#!name = ），会被当 Surge 模块并自动开解析器"))
            continue
        # 带段落头的完整模块只校验过滤段落；裸清单（无段落头）全部校验
        if section is not None and section not in RULE_SECTION:
            continue
        parts = [p.strip() for p in line.split(",")]
        typ = parts[0].lower()
        if typ in ALIAS:
            bad.append((no, line, f"类型不合法：{parts[0]}，QuanX 应为 {ALIAS[typ]}"))
            continue
        if line.startswith(("^", "http")):
            continue  # 重写规则（裸 snippet 里没有段落头）
        if typ not in VALID:
            bad.append((no, line, f"类型不合法：{parts[0]}"))
            continue
        if len(parts) < 2 or not parts[1]:
            bad.append((no, line, "缺少规则值"))
            continue
        if typ in NEED_TARGET and (len(parts) < 3 or not parts[2]):
            bad.append((no, line, "缺少策略（policy）"))
        if typ in ("ip-cidr", "ip-cidr6") and "/" not in parts[1]:
            bad.append((no, line, "IP 规则缺少掩码，QuanX 会整份判 Invalid Line"))
        if typ == "ip-cidr6" and not parts[1].endswith(("/128", "/64", "/48", "/32")):
            bad.append((no, line, "ip-cidr6 的掩码异常"))
        if typ == "ip-cidr6" and parts[1].endswith("/32"):
            bad.append((no, line, "ip-cidr6 用了 /32，应为 /128"))
    return bad


def main():
    total = 0
    apps_bad = apps_total = 0
    for f in TARGETS:
        if f.name in SKIP:
            continue
        is_app = f.parent in (APP_SNIPPET, APP_LIST, XM_SNIPPET)
        bad = check_rewrite(f) if (f.name in REWRITE_ONLY or f.parent in (APP_SNIPPET, XM_SNIPPET)) else check(f)
        if is_app:
            apps_total += 1
            apps_bad += len(bad)
        if bad:
            total += len(bad)
            print(f"\n✗ {f.relative_to(ROOT)}  共 {len(bad)} 处不合法")
            for no, line, why in bad[:8]:
                print(f"   L{no}  {line[:78]}\n        {why}")
            if len(bad) > 8:
                print(f"   … 另外 {len(bad) - 8} 处")
        elif not is_app:
            print(f"✓ {f.relative_to(ROOT)}")
    print(f"\nApp 分片：{apps_total} 份，{apps_bad} 处不合法")
    if total:
        print(f"合计 {total} 处不合法，QuanX 会整份拒收，请先修。")
        return 1
    print("全部清单符合 QuanX 语法。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
