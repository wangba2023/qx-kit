#!/usr/bin/env python3
"""App 去广告分片：把全网按 App 拆分的公开规则聚合、分类、去重，一个 App 一份产物。

    python3 scripts/build_apps.py             # 拉取上游（稀疏克隆）+ 生成
    python3 scripts/build_apps.py --offline    # 只扫 cache/vendor 里已有的副本

上游（都是按 App 一个文件的公开仓库）：
    fmz200/wool_scripts      QuantumultX/rewrite/split/<part>/<App>.snippet   732 份
    zirawell/Ad-Cleaner      Adblock/App/<A-Z>/<App>/rewrite/<app>.conf       499 份

产物：
    dist/apps/<slug>.snippet   该 App 的重写（可直接当 rewrite_remote）
    lists/apps/<slug>.list     该 App 的分流（可直接当 filter_remote）
    dist/index/apps-index.json       索引，给页面 / 其它脚本用
    dist/index/apps-index.md         人能读的目录表
    data/hosts/apps-hosts.txt        MITM 主机名（由 merge_qx.py 并进 dist/hostname.txt）

为什么值得拆：fmz200 的分片里混着分流行（host-suffix…），直接丢进 rewrite_remote
会被 QuanX 判 Invalid Line；这里按类型拆开，重写回重写、分流回分流。
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
VENDOR = ROOT / "cache" / "vendor"
OUT_SNIP = ROOT / "dist" / "apps"
OUT_LIST = ROOT / "lists" / "apps"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

SRC_FMZ = os.environ.get("SRC_FMZ", str(VENDOR / "fmz"))
SRC_ZR = os.environ.get("SRC_ZR", str(VENDOR / "zr"))
SRC_YF = os.environ.get("SRC_YF", str(VENDOR / "yf"))     # yfamilys.com 的 rewrite 库

REPOS = [
    ("fmz200/wool_scripts", SRC_FMZ, "QuantumultX/rewrite/split"),
    ("zirawell/Ad-Cleaner", SRC_ZR, "Adblock/App"),
]

# 非 App 的聚合分类，不进分片
SLUG_SKIP = {"functional", "adunion", "readme", "regex", "adguard", "index",
             "tencentads", "snssdk", "gdt", "bytedancead",
             "4in1", "yfamily", "mix",
             "adultra", "adultraplus", "startingad"}   # 启动页广告的分档，只留 ultra max 与 lite   # 多合一/站点自用聚合，不是单个 App   # 广告联盟/平台，不是 App

# 已有独立专项的 App，分片里不再重复出片（rules 也一起丢，避免同一接口躺在两个清单里）。
# 瑞幸在 data/special/luckin/，分流 lists/luckin.list、重写 dist/luckin.snippet。
DEDICATED_SKIP = {"luckincoffee"}
DEDICATED_RE = re.compile(r"lkcoffee|luckincoffeecdn", re.I)

# 只在规则数够多时才值得单独发一份，否则留在合并清单里就好
MIN_REWRITE = 2

# 通用类分片的中文名都叫「APP启动页」，不区分就没法选，这里按 slug 补个后缀
NAME_FIX = {
    "adultramax": "APP启动页 · 全量",
    "adlite": "APP启动页 · 轻量",
    "adblock": "NoAd 通用拦截",
}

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


def ensure_sources(offline: bool) -> None:
    """稀疏克隆：只取需要的目录，几百份小文件，比逐个 raw 快得多也不吃限流"""
    for repo, dst, sub in REPOS:
        if os.path.isdir(os.path.join(dst, sub)):
            continue
        if offline:
            print(f"  ! {repo} 没有本地副本（--offline 不拉取）")
            continue
        print(f"· 拉取 {repo}:{sub}")
        try:
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none",
                            "--sparse", f"https://github.com/{repo}", dst], check=True)
            subprocess.run(["git", "-C", dst, "sparse-checkout", "set", sub], check=True)
        except Exception as e:                                     # noqa: BLE001
            print(f"  ! 克隆失败：{e}")


def slug_of(path: str) -> str:
    base = os.path.basename(path).rsplit(".", 1)[0]
    return re.sub(r"[^a-z0-9]+", "", base.lower())


def cn_name_of(path: str, text: str) -> str:
    """fmz200 用 #!name=中文名；zirawell 用「# > 中文 - EN」或目录名"""
    m = re.search(r"^#!\s*name\s*=\s*(.+)$", text, re.M)
    if m:
        return m.group(1).strip()
    m = re.search(r"^#\s*>\s*([^\-]+?)\s*-", text, re.M)
    if m:
        return m.group(1).strip()
    parent = os.path.basename(os.path.dirname(path))
    if parent == "rewrite":
        parent = os.path.basename(os.path.dirname(os.path.dirname(path)))
    return parent


def normalize_rule(line: str):
    s = re.sub(r"\s*(#|//).*$", "", line).strip()
    if not s or s.startswith((";", "AND,")):
        return None
    parts = [p.strip() for p in s.split(",")]
    rtype = parts[0].upper().replace("_", "-")
    if rtype == "URL-REGEX" or rtype not in RULE_MAP or len(parts) < 2:
        return None
    qx = RULE_MAP[rtype]
    if qx is None:
        return None
    value = parts[1].lower()
    if qx != "ip-cidr" and not re.match(r"^[\w.*\-]+$", value):
        return None
    policy = "reject"
    if len(parts) > 2 and parts[2]:
        pol = parts[2].upper()
        policy = "reject" if pol.startswith("REJECT") else POLICY_MAP.get(pol, "direct")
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
    p = p.replace("https?+:", "https?:")
    p = p.replace("[0-9]", "\\d").replace("\\d{1}", "\\d")
    if not p.startswith("^") and re.match(r"^https?", p):
        p = "^" + p
    if p.startswith("^https:\\/\\/"):
        p = "^https?:\\/\\/" + p[len("^https:\\/\\/"):]
    elif p.startswith("^http:\\/\\/"):
        p = "^https?:\\/\\/" + p[len("^http:\\/\\/"):]
    return p


def normalize_rewrite(line: str):
    body = re.sub(r"^\s*-\s*", "", line).strip()
    if not body or body.startswith(("#", "//", ";", "AND,", "hostname")):
        return None

    m = re.match(r"^URL-REGEX\s*,\s*(.+?)\s*,\s*(REJECT-TINYGIF|REJECT)\s*$", body, re.I)
    if m:
        typ = "reject-img" if m.group(2).upper() == "REJECT-TINYGIF" else "reject-dict"
        return (clean_pattern(m.group(1)), typ, "")

    m = re.match(r"^http-(?:response|request)-jq\s+(\S+)\s+(.+)$", body, re.I)
    if m:
        return (clean_pattern(m.group(1)), "jsonjq-response-body", m.group(2).strip())

    m = re.match(r"^(\S+)\s+-\s+(\S+)(?:\s+(.*))?$", body)
    if m:
        typ = ACTION_MAP.get(m.group(2).lower())
        if typ:
            return (clean_pattern(m.group(1)), typ, (m.group(3) or "").strip())
        return None

    m = re.match(r"^(\S+)\s+(\S+)\s*$", body)
    if m and m.group(2).lower() in ACTION_MAP and "," not in m.group(1):
        return (clean_pattern(m.group(1)), ACTION_MAP[m.group(2).lower()], "")

    t = re.sub(r'^"|",?$', "", body).split(None, 2)
    if len(t) >= 3 and t[1].lower() == "url":
        typ = t[2].split()[0].lower()
        if typ in QX_RW_TYPES:
            return (clean_pattern(t[0]), typ, t[2][len(typ):].strip())
    return None


def iter_files():
    for f in glob.glob(os.path.join(SRC_FMZ, "QuantumultX/rewrite/split/*/*.snippet")):
        yield f, "fmz200"
    for f in glob.glob(os.path.join(SRC_ZR, "Adblock/App/*/*/rewrite/*.conf")):
        yield f, "zirawell"
    if os.path.isdir(SRC_YF):
        for f in glob.glob(os.path.join(SRC_YF, "*.conf")):
            yield f, "yfamilys"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="不拉取上游，只扫本地副本")
    args = ap.parse_args()

    ensure_sources(args.offline)

    apps = {}
    files = 0
    for path, origin in iter_files():
        slug = slug_of(path)
        if not slug or slug in SLUG_SKIP or slug in DEDICATED_SKIP:
            continue
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        files += 1
        a = apps.setdefault(slug, {"slug": slug, "name": "", "rw": {}, "rules": {}, "hosts": {}, "src": set()})
        if not a["name"]:
            a["name"] = cn_name_of(path, text)
        a["src"].add(origin)

        for line in text.splitlines():
            if DEDICATED_RE.search(line):
                continue
            w = normalize_rewrite(line)
            if w and w[0].startswith("^"):
                a["rw"].setdefault(w[0], w)
            r = normalize_rule(line)
            if r:
                a["rules"].setdefault((r[1], r[2]), r)
            m = re.match(r"^\s*hostname\s*=\s*(.+)$", line, re.I)
            if m:
                payload = re.sub(r"^%APPEND%\s*", "", m.group(1).strip(), flags=re.I)
                for h in payload.split(","):
                    h = h.strip()
                    if re.match(r"^[\w.*\-]+$", h):
                        a["hosts"][h.lower()] = 1

    # ---------- 同一个 App 的不同 slug 合并 ----------
    # 只认「中文名完全一致」的合并，不做截断——否则「皮皮搞笑」会和「最右」、
    # 「芒果TV」会和「小芒」被并成一个。通用名（手机银行/客户端/商城…）一律不合并。
    GENERIC = re.compile(r"银行$|客户端$|^app$|小程序$|商城$|企业版$|营业厅$|助手$|^服务$")

    def norm_name(n: str) -> str:
        n = re.sub(r"[（(].*?[)）]", "", n or "").strip()
        n = n.split("&")[0].strip() or n          # 「美团 & 美团外卖」归到美团
        n = re.sub(r"(去广告|净化|去推送|会员解锁|会员|解锁)+$", "", n).strip() or n
        if len(n) < 2 or GENERIC.search(n):
            return ""
        return n.lower()

    groups = {}
    for slug, a in apps.items():
        key = norm_name(a["name"])
        if key:
            groups.setdefault(key, []).append(slug)

    # 上一版 index 里已经存在的 slug 优先沿用。
    # 上游规则数每天都在涨落，只按「规则多」选主 slug 的话，kuwo ⇄ kuwomusic、
    # mgtv ⇄ mangotv 会天天改名，用户贴进 QuanX 的地址隔天就 404。
    # 稳定压过「规则最多」：历史地址能用，比这几条多出来的规则更重要。
    prev_by_key = {}
    _idx = ROOT / "dist" / "index" / "apps-index.json"
    if _idx.exists():
        try:
            for it in json.loads(_idx.read_text(encoding="utf-8")).get("apps", []):
                k = norm_name(it.get("name", "") or "")
                if k and it.get("slug"):
                    prev_by_key.setdefault(k, it["slug"])
        except Exception:
            pass

    merged_pairs = []
    for key, slugs in groups.items():
        if len(slugs) < 2:
            continue
        # 主 slug 优先选老源（fmz/zirawell）的名字：页面和用户已经引用过
        # dist/apps/<slug>.snippet，换成 yfamilys 的文件名会让旧地址 404
        def _score(s):
            a = apps[s]
            return (s == prev_by_key.get(key),
                    "yfamilys" not in a["src"] or len(a["src"]) > 1,
                    len(a["rw"]))
        main = max(slugs, key=_score)
        for s in slugs:
            if s == main:
                continue
            m, o = apps[main], apps.pop(s)
            m["rw"].update({k: v for k, v in o["rw"].items() if k not in m["rw"]})
            m["rules"].update({k: v for k, v in o["rules"].items() if k not in m["rules"]})
            m["hosts"].update(o["hosts"])
            m["src"] |= o["src"]
            merged_pairs.append(f"{s}→{main}")
    if merged_pairs:
        print(f"  合并同名 App {len(merged_pairs)} 组：{', '.join(merged_pairs[:8])}…")

    # ---------- 落盘 ----------
    for d in (OUT_SNIP, OUT_LIST):
        d.mkdir(parents=True, exist_ok=True)
    for old in list(OUT_SNIP.glob("*.snippet")) + list(OUT_LIST.glob("*.list")):
        old.unlink()

    index, hosts_all = [], {}
    for slug, a in apps.items():
        rw = sorted(a["rw"].values(), key=lambda w: (w[1], w[0]))
        rules = sorted(a["rules"].values(), key=lambda r: (0 if r[0] == "reject" else 1, r[1], r[2]))
        if len(rw) < MIN_REWRITE:
            continue
        name = re.sub(r"\s*[-—]?\s*(去广告|净化|去除广告|广告净化|广告).*$", "", a["name"] or "").strip() or slug
        name = NAME_FIX.get(slug, name)

        body = [
            f"#!name={name} 去广告",
            f"#!desc={len(rw)} 条重写 + {len(rules)} 条分流；来自 {'/'.join(sorted(a['src']))}，"
            f"由 build_apps.py 生成",
            "# 只含重写，可直接作 rewrite_remote；分流在同名 .list 里。",
            "",
        ]
        body += [f"{p} url {t}" + (f" {g}" if g else "") for p, t, g in rw]
        (OUT_SNIP / f"{slug}.snippet").write_text("\n".join(body) + "\n", encoding="utf-8")

        if rules:
            lst = [f"#!name={name} 分流（自动生成）", f"#!desc={len(rules)} 条，由 build_apps.py 生成", ""]
            lst += [f"{t}, {v}, {p}" + (f", {e}" if e else "") for p, t, v, e in rules]
            (OUT_LIST / f"{slug}.list").write_text("\n".join(lst) + "\n", encoding="utf-8")

        for h in a["hosts"]:
            hosts_all[h] = 1
        index.append({
            "slug": slug, "name": name,
            "rewrites": len(rw), "rules": len(rules),
            "hosts": len(a["hosts"]), "src": sorted(a["src"]),
            "snippet": f"dist/apps/{slug}.snippet",
            "list": f"lists/apps/{slug}.list" if rules else None,
        })

    index.sort(key=lambda x: (-x["rewrites"], x["slug"]))
    (ROOT / "dist" / "index" / "apps-index.json").write_text(
        json.dumps({"updated": f"{NOW:%Y-%m-%d %H:%M}", "count": len(index), "apps": index},
                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    md = [f"# App 去广告分片（{len(index)} 个）", "",
          f"自动生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)。地址前缀 "
          "`https://raw.githubusercontent.com/wangba2023/qx-kit/qx/`", "",
          "| App | slug | 重写 | 分流 | 来源 |", "| :--- | :--- | ---: | ---: | :--- |"]
    md += [f"| {x['name']} | `{x['slug']}` | {x['rewrites']} | {x['rules']} | {'/'.join(x['src'])} |"
           for x in index]
    (ROOT / "dist" / "index" / "apps-index.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    (ROOT / "data").mkdir(exist_ok=True)
    hs = sorted(hosts_all)
    (ROOT / "data" / "hosts" / "apps-hosts.txt").write_text(
        "# 各 App 分片的 MITM 主机名（构建中间产物，由 merge_qx.py 并进 dist/hostname.txt）\n"
        "hostname = " + ", ".join(hs) + "\n", encoding="utf-8")

    print(f"\n扫了 {files} 份上游文件 → {len(apps)} 个 App，出片 {len(index)} 个"
          f"（重写 ≥{MIN_REWRITE} 条），主机名 {len(hs)} 个")
    print("输出：dist/apps/、lists/apps/、dist/index/apps-index.{json,md}、data/hosts/apps-hosts.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
