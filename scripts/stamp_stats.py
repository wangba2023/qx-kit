#!/usr/bin/env python3
"""把页面上写死的统计数字，刷新成当前构建产物里的真实数字。

为什么要有这一步：docs/index.html 是静态页，顶部「App 分片 / 重写 / 过滤 / 主机名」
和每张卡片右上角的数字都是硬编码的。产物每天都在变，手改必然落后 ——
已经出现过页面显示 2,766 个主机名、实际 2,773 的情况。

策略：按 card 里的 `<p class="slug">` 认领文件，只替换该卡片内部的数字，
所以不会串到隔壁卡片；顶部四个总计按固定文案定位。幂等，可反复跑。

    python3 scripts/stamp_stats.py
    python3 scripts/stamp_stats.py --check   # 只报告差异，不写盘
"""

import argparse
import html as htmllib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
INDEX = ROOT / "docs" / "index.html"
README = ROOT / "README.md"
DIST = ROOT / "dist"
DATA = ROOT / "data"


def count_rules(p: Path) -> int:
    """有效规则行：非空、非注释"""
    if not p.exists():
        return 0
    return sum(1 for l in p.read_text(encoding="utf-8", errors="replace").splitlines()
               if l.strip() and not l.lstrip().startswith("#"))


def count_hosts(p: Path) -> int:
    if not p.exists():
        return 0
    hs = set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = re.sub(r"^\s*#.*$", "", line)
        line = re.sub(r"^\s*hostname\s*=?", "", line, flags=re.I)
        for h in re.split(r"[,\s]+", line):
            h = h.strip()
            if h and not h.startswith("#") and re.match(r"^[\w.*\-\[\]:]+$", h):
                hs.add(h)
    return len(hs)


def collect() -> dict:
    apps = len(list((DIST / "apps").glob("*.snippet"))) if (DIST / "apps").exists() else 0
    d = {
        "app": apps,
        "rw": count_rules(DIST / "merged.snippet"),
        "fl": count_rules(DIST / "filters.snippet"),
        "host": count_hosts(DIST / "hostname.txt"),
        "bank_host": count_hosts(DATA / "hosts" / "bank-hosts.txt"),
        "soul_rw": count_rules(DIST / "soul.snippet"),
        "didi_rw": count_rules(DIST / "didi.snippet"),
        "cm_rw": count_rules(DIST / "china-mobile.snippet"),
        "luckin_rw": count_rules(DIST / "luckin.snippet"),
        "soul_list": count_rules(ROOT / "lists" / "soul.list"),
        "didi_list": count_rules(ROOT / "lists" / "didi.list"),
        "cm_list": count_rules(ROOT / "lists" / "china-mobile.list"),
        "luckin_list": count_rules(ROOT / "lists" / "luckin.list"),
    }
    icon = ROOT / "docs" / "icon-library-v4.json"
    try:
        raw = json.loads(icon.read_text(encoding="utf-8"))
        d["icon"] = len(raw["icons"]) if isinstance(raw, dict) else len(raw)
    except Exception:                                          # noqa: BLE001
        d["icon"] = 0
    return d


# 卡片 slug -> 统计键
CARD_MAP = {
    "dist/merged.snippet": "rw",
    "dist/filters.snippet": "fl",
    "dist/hostname.txt": "host",
    "dist/bank.snippet": "bank_host",
    "dist/soul.snippet": "soul_rw",
    "dist/didi.snippet": "didi_rw",
    "dist/china-mobile.snippet": "cm_rw",
    "dist/luckin.snippet": "luckin_rw",
    "lists/soul.list": "soul_list",
    "lists/didi.list": "didi_list",
    "lists/china-mobile.list": "cm_list",
    "lists/luckin.list": "luckin_list",
    "docs/icon-library-v4.json": "icon",
}
CARD_MAP_APPS = "dist/apps/<slug>.snippet"


def fmt(n: int) -> str:
    return f"{n:,}"


def stamp_index(text: str, s: dict) -> tuple[str, list]:
    changes = []

    # ---------- 顶部四个总计（按文案定位） ----------
    for label, key in (("App 分片", "app"), ("重写规则", "rw"),
                       ("过滤规则", "fl"), ("主机名", "host")):
        pat = re.compile(r"(<b>)([\d,]+)(</b><span>" + label + r"</span>)")

        def rep(m, v=s[key], lab=label):
            if m.group(2) != fmt(v):
                changes.append(f"顶部·{lab}: {m.group(2)} → {fmt(v)}")
            return m.group(1) + fmt(v) + m.group(3)
        text = pat.sub(rep, text)

    # ---------- 分区块标题 / 总览文案 ----------
    def sub1(pattern, value, note):
        nonlocal text
        m = re.search(pattern, text)
        if m and m.group(2) != fmt(value):
            changes.append(f"{note}: {m.group(2)} → {fmt(value)}")
            text = text[:m.start(2)] + fmt(value) + text[m.end(2):]

    sub1(r"(class=\"tt\">App 分片</span></h2><span>)([\d,]+)( 项)", s["app"], "分区标题·App 分片")
    sub1(r"(<h3>全部 )([\d,]+)( 个都在下面)", s["app"], "总览卡标题")

    # full.conf 说明里的一串数字
    text2, n = re.subn(
        r"重写 [\d,]+ \+ 过滤 [\d,]+ \+ 主机名 [\d,]+",
        f"重写 {fmt(s['rw'])} + 过滤 {fmt(s['fl'])} + 主机名 {fmt(s['host'])}", text)
    if text2 != text:
        changes.append("full.conf 说明文案的数字")
        text = text2

    # ---------- 逐卡片替换 ----------
    parts = re.split(r'(?=<div class="card"|<div class="sh"|</section>)', text)
    for i, part in enumerate(parts):
        m = re.search(r'<p class="slug">(.*?)</p>', part, re.S)
        if not m:
            continue
        slug = htmllib.unescape(m.group(1)).strip()
        key = CARD_MAP.get(slug)
        if key is None and slug == CARD_MAP_APPS:
            key = "app"
        if key is None:
            continue
        val = fmt(s[key])

        def rep_card(mm, v=val, sl=slug):
            if mm.group(1) != v:
                changes.append(f"{sl} 卡片: {mm.group(1)} → {v}")
            return mm.group(0).replace(mm.group(1), v, 1)
        parts[i] = re.sub(r'(?:class="(?:tg n|flame)"[^>]*>|data-icon-count>)([\d,]+)',
                          rep_card, part)

    text = "".join(parts)

    def rep_icon(m, v=fmt(s["icon"])):
        if m.group(1) != v:
            changes.append(f"图标库标题: {m.group(1)} → {v}")
        return m.group(0).replace(m.group(1), v, 1)
    text = re.sub(r'<span data-icon-count>([\d,]+)', rep_icon, text)

    # data-kw 里的数字参与搜索匹配，顺手刷一致
    def replace_num(src, pattern, value, note):
        """只在真的变了才记账，保证反复跑不产生假改动"""
        out = re.sub(pattern, lambda m: m.group(1) + value + m.group(3), src)
        if out != src:
            changes.append(note)
        return out

    text = replace_num(text, r"(url 重写 )([\d,]+)( 条)", fmt(s["rw"]), "搜索关键词·重写")
    text = replace_num(text, r"(一次 )([\d,]+)( 个)", fmt(s["host"]), "搜索关键词·主机名")

    # 图标卡片这类题头里的 flame 也可能在别处，交给上面逐卡片处理即可
    return text, changes


BADGES = [
    ("App%20%E5%88%86%E7%89%87", "app"),
    ("%E9%87%8D%E5%86%99", "rw"),
    ("%E8%BF%87%E6%BB%A4", "fl"),
    ("%E4%B8%BB%E6%9C%BA%E5%90%8D", "host"),
]


def _replace_rows(text, var, label, arr, changes, note):
    """替换 `if (X) rows([...], X, '标签');` 里内嵌的那串数据"""
    body = json.dumps(arr, ensure_ascii=False, separators=(",", ":"))
    pat = re.compile(r"(if \(" + var + r"\) rows\()(.*?)(, " + var + r", '" + label + r"'\);)", re.S)
    m = pat.search(text)
    if not m:
        return text
    old = m.group(2)
    if old == body:
        return text
    changes.append(f"{note}: {old.count(chr(34) + 's' + chr(34) + ':')} → {len(arr)} 条")
    return text[:m.start(2)] + body + text[m.end(2):]


def stamp_lists(text: str, root: Path, changes: list) -> str:
    """App 分片列表和脚本列表是内嵌在页面里的，删了分片它不会自己消失，
    必须按索引文件重新生成，否则页面上会留着指向已删文件的死卡片。"""
    fp = root / "dist" / "index" / "apps-index.json"
    if fp.exists():
        d = json.loads(fp.read_text(encoding="utf-8"))
        arr = [{"s": a["slug"], "n": a["name"], "f": a["snippet"],
                "m": f'{a["rewrites"]} 重写 · {a["rules"]} 分流'} for a in d["apps"]]
        text = _replace_rows(text, "A", "App", arr, changes, "页面·App 分片列表")
    fp = root / "dist" / "index" / "scripts-index.json"
    if fp.exists():
        d = json.loads(fp.read_text(encoding="utf-8"))
        arr = [{"s": a["slug"], "n": a["name"], "f": a["file"],
                "m": f'{a["rules"]} 条重写 · {a["src"]}'} for a in d["items"]]
        text = _replace_rows(text, "S", "脚本", arr, changes, "页面·脚本列表")
    return text


def stamp_readme(text: str, s: dict) -> tuple[str, list]:
    changes = []
    for label, key in BADGES:
        v = fmt(s[key]).replace(",", "%2C")
        pat = re.compile(r"(" + re.escape(label) + r"-)([\d,]+|[\d%2C]+)(-[0-9a-f]{6})")
        m = pat.search(text)
        if m and m.group(2) != v:
            changes.append(f"README badge·{key}: {m.group(2)} → {v}")
            text = text[:m.start(2)] + v + text[m.end(2):]
    return text, changes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只报告差异，不写盘")
    args = ap.parse_args()

    s = collect()
    print("实测：" + " / ".join(f"{k}={fmt(v)}" for k, v in s.items()))

    idx = INDEX.read_text(encoding="utf-8")
    new_idx, ch = stamp_index(idx, s)
    new_idx = stamp_lists(new_idx, ROOT, ch)
    rdm = README.read_text(encoding="utf-8")
    new_rdm, ch2 = stamp_readme(rdm, s)
    ch += ch2

    if not ch:
        print("页面与 README 的数字都是最新的，无需改动")
        return 0

    for c in ch:
        print("  · " + c)
    if args.check:
        print(f"\n共 {len(ch)} 处待更新（--check 模式，未写盘）")
        return 0

    INDEX.write_text(new_idx, encoding="utf-8")
    README.write_text(new_rdm, encoding="utf-8")
    print(f"\n已更新 {len(ch)} 处：docs/index.html、README.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
