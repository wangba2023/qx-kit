#!/usr/bin/env python3
"""把 XiaoMao 的 adapt/stash/*.stoverride 逐份拆成 QuanX 重写资源。

小毛的 1,181 个 boxJS 脚本本身只是 JS，没法直接当资源引用；但同一个仓库的
adapt/stash 目录里，每个 App 有一份 Stash 模块，写清了「拦哪个 URL、用哪个脚本、
要解密哪些域名」。这里做的是把这 621 份模块翻译回 QuanX 写法：

  match: 'https:\\/\\/api\\.x\\.com\\/v1'   →   ^https:\/\/api\.x\.com\/v1 url script-response-body <js>
  http.mitm: [...]                          →   data/hosts/scripts-hosts.txt

只有 http.script 的能转成重写；纯 cron 模块（50 份）是定时任务，QuanX 要走
[task_local]，不进这套产物。
"""
import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
VENDOR = ROOT / "cache" / "vendor"
OUT_SNIP = ROOT / "dist" / "scripts"
DATA = ROOT / "data"
SRC = os.environ.get("SRC_XM", str(VENDOR / "xm"))
REPO = "xiaomaoJT/QxScript"
SUBDIR = "adapt/stash"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

RM_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")


def ensure_source(offline: bool) -> None:
    if os.path.isdir(os.path.join(SRC, SUBDIR)):
        return
    if offline:
        print(f"  ! {REPO} 没有本地副本（--offline 不拉取）")
        return
    print(f"· 拉取 {REPO}:{SUBDIR}")
    try:
        if os.path.isdir(SRC):
            shutil.rmtree(SRC)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none",
                        "--sparse", f"https://github.com/{REPO}", SRC], check=True)
        subprocess.run(["git", "-C", SRC, "sparse-checkout", "set", SUBDIR], check=True)
    except Exception as e:                                        # noqa: BLE001
        print(f"  ! 克隆失败：{e}")


def unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1]
    return s


def parse(text: str):
    """手写状态机解析 stoverride（YAML 子集，不引第三方库）"""
    name, hosts, rules = "", [], []
    scripts = {}            # 脚本名 → (match, type)
    providers = {}          # 脚本名 → url
    sec = None
    cur = None
    in_mitm = False

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        s = line.strip()
        if s.startswith("name:") and sec is None:
            name = unquote(s.split(":", 1)[1])
            continue
        if s == "http:":
            sec, in_mitm = "http", False
            continue
        if s == "cron:":
            sec, in_mitm = "cron", False
            continue
        if s == "script-providers:":
            sec, in_mitm = "providers", False
            continue
        if sec == "http":
            if s == "mitm:":
                in_mitm = True
                continue
            if in_mitm and s.startswith("- "):
                h = unquote(s[2:]).strip()
                if h and h != "*" and re.match(r"^[\w.*\-]+$", h):
                    hosts.append(h.lower())
                continue
            if s in ("script:", "request:", "response:", "url-rewrite:"):
                in_mitm = False
                continue
            if s.startswith("- name:"):
                cur = unquote(s.split(":", 1)[1]).strip()
                scripts.setdefault(cur, {"match": "", "type": "response"})
                continue
            if s.startswith("match:") and cur:
                scripts[cur]["match"] = unquote(s.split(":", 1)[1]).strip()
                continue
            if s.startswith("type:") and cur:
                scripts[cur]["type"] = s.split(":", 1)[1].strip().lower()
                continue
        elif sec == "providers":
            m = re.match(r'^"([^"]+)":\s*$', s) or re.match(r"^'([^']+)':\s*$", s)
            if m:
                cur = m.group(1)
                continue
            if s.startswith("url:") and cur:
                providers[cur] = unquote(s.split(":", 1)[1]).strip()
                continue
    for sn, cfg in scripts.items():
        url = providers.get(sn, "")
        if cfg["match"] and url:
            rules.append((cfg["match"], cfg["type"], url))
    return name, hosts, rules


def clean_name(n: str) -> str:
    n = RM_EMOJI.sub("", n)
    n = re.sub(r"^XiaoMao\s*", "", n).strip()
    n = re.sub(r"\s+", " ", n)
    # 上游为了绕关键词审查会在每个汉字/字母之间插空格（「彩 云 天 气」），拆开复原
    if n.count(" ") * 3 > len(n):
        n = n.replace(" ", "")
    return n or "未命名"


def slug_of(path: str) -> str:
    base = os.path.basename(path).rsplit(".", 1)[0]
    base = re.sub(r"^XiaoMao", "", base)
    return re.sub(r"[^a-z0-9]+", "", base.lower())


def qx_pattern(p: str) -> str:
    """Stash 的 match 已是正则；QuanX 要求 ^ 开头，https? 统一"""
    p = p.strip()
    if p.startswith("'") or p.startswith('"'):
        p = p[1:-1]
    p = p.replace("\\/", "/")
    if not p.startswith("^"):
        p = "^" + p
    p = re.sub(r"^\^https:\\/\\/", "^https?:\\/\\/", p)
    # 还原成转义写法（QuanX 的 pattern 用 \/ 更稳）
    p = p.replace("/", "\\/")
    p = p.replace("^https?:\\/\\/", "^https?:\\/\\/")
    return p


def main() -> int:
    offline = "--offline" in sys.argv
    ensure_source(offline)
    files = sorted(glob.glob(os.path.join(SRC, SUBDIR, "*.stoverride")))
    if not files:
        print("✗ 没找到 stoverride，检查上游目录")
        return 1

    OUT_SNIP.mkdir(parents=True, exist_ok=True)
    for old in OUT_SNIP.glob("*.snippet"):
        old.unlink()

    items, all_hosts, skipped = [], set(), 0
    seen_slug = {}
    for path in files:
        try:
            text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        name, hosts, rules = parse(text)
        if not rules:
            skipped += 1
            continue
        slug = slug_of(path)
        if not slug:
            slug = f"xm{len(seen_slug)}"
        if slug in seen_slug:
            slug = f"{slug}-{len(seen_slug)}"
        seen_slug[slug] = 1

        lines = []
        for match, typ, url in rules:
            kind = "script-request-body" if typ == "request" else "script-response-body"
            lines.append(f"{qx_pattern(match)} url {kind} {url}")
        if not lines:
            continue

        display = clean_name(name)
        head = [
            f"#!name={display}",
            f"#!desc={len(lines)} 条脚本重写；来自 XiaoMao QxScript（adapt/stash），"
            f"由 build_xm_scripts.py 转换",
            "# 脚本型重写：需要 MITM 解密 + 脚本引擎才生效，和 reject 型去广告分片是两回事",
        ]
        (OUT_SNIP / f"{slug}.snippet").write_text(
            "\n".join(head + lines) + "\n", encoding="utf-8")
        all_hosts.update(hosts)
        items.append({"slug": slug, "name": display, "rules": len(lines),
                      "hosts": len(hosts), "src": "XiaoMao", "file": f"dist/scripts/{slug}.snippet"})

    items.sort(key=lambda x: (-x["rules"], x["name"]))
    (ROOT / "dist" / "index" / "scripts-index.json").write_text(
        json.dumps({"count": len(items), "generated": f"{NOW:%Y-%m-%d %H:%M}",
                    "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")

    md = [f"# XiaoMao App 脚本（{len(items)} 个）", "",
          f"自动生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)。地址前缀 "
          f"`https://raw.githubusercontent.com/wangba2023/qx-kit/qx/`", "",
          "| 脚本 | slug | 规则 | MITM |", "| :--- | :--- | ---: | ---: |"]
    for it in items:
        md.append(f"| {it['name']} | `{it['slug']}` | {it['rules']} | {it['hosts']} |")
    (ROOT / "dist" / "index" / "scripts-index.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    DATA.mkdir(exist_ok=True)
    (DATA / "hosts" / "scripts-hosts.txt").write_text(
        "\n".join(sorted(all_hosts)) + "\n", encoding="utf-8")

    print(f"解析 {len(files)} 份模块 → 出片 {len(items)} 个（无脚本重写的 {skipped} 份跳过）")
    print(f"主机名 {len(all_hosts)} 个 → data/hosts/scripts-hosts.txt")
    print("输出：dist/scripts/、dist/index/scripts-index.{json,md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
