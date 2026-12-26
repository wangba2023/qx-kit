#!/usr/bin/env python3
"""把 chxm1023/Rewrite 的脚本原样复刻进本仓，并逐 App 拆成 QuanX 脚本分片。

为什么是「复刻」而不是引用：原脚本的 [rewrite_local] 头里，script 参数指向作者自己的
raw 地址（chxm1023/Rewrite/main/xxx.js）。上游改名或删库，引用就整片失效。这里把
js 本体拷进 vendor/chxm1023/rewrite/，再把 script 参数改指本仓 —— 地址稳定，且每个
脚本的原始注释（项目名、作者、日期、使用声明）一个字不动，来源写得清楚。

解析的是每个 js 文件头部那段注释，形如：

  /*********************
  项目名称：360相机
  更新日期：2025-01-08
  脚本作者：@ddm1023
  [rewrite_local]
  ^https?:\\/\\/... url script-response-body https://raw.githubusercontent.com/.../360xj.js
  [mitm]
  hostname = *.camera360.com
  **********************/

产物：
  vendor/chxm1023/rewrite/**        脚本原件（原样，含子目录）
  dist/scripts/chxm-<slug>.snippet  每个 App 一份重写资源
  dist/index/scripts-index.json/.md        与 XiaoMao 的脚本合并成同一张表（页面「App 脚本」区）
  data/hosts/chxm-hosts.txt               MITM 主机名，merge_qx 会自动并入 dist/hostname.txt

另外把 Script_X/filter 的两份清单归一成 QuanX 写法，落到 lists/，归广告区用。
不处理 Task（签到任务，QuanX 要走 [task_local]，没有 remote 资源可引用）和 QX（仓库已 451）。
"""
import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
VENDOR_OUT = ROOT / "vendor" / "chxm1023"
OUT_SNIP = ROOT / "dist" / "scripts"
DATA = ROOT / "data"
LISTS = ROOT / "lists"
SRC = os.environ.get("SRC_CHXM", str(ROOT / "cache" / "vendor" / "chxm"))
RAW = "https://raw.githubusercontent.com/wangba2023/qx-kit/qx/vendor/chxm1023/rewrite"
REPO = "chxm1023/Rewrite"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

# QuanX 不认的重写类型 / 需要原样保留的参数
BAD_TYPES = {"script-echo-response"}


SOURCE_REPOS = ("Rewrite", "Script_X")


def ensure_source(offline: bool) -> bool:
    have = [r for r in SOURCE_REPOS if os.path.isdir(os.path.join(SRC, r))]
    if len(have) == len(SOURCE_REPOS):
        return True
    if offline:
        print(f"  ! {REPO} / Script_X 没有本地副本（--offline 不拉取）")
        return bool(have)
    os.makedirs(SRC, exist_ok=True)
    for repo in SOURCE_REPOS:
        dst = os.path.join(SRC, repo)
        if os.path.isdir(dst):
            continue
        print(f"· 拉取 chxm1023/{repo}")
        try:
            subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "main",
                            f"https://github.com/chxm1023/{repo}", dst], check=True)
        except Exception as e:                                    # noqa: BLE001
            print(f"  ! {repo} 克隆失败：{e}")
    # Script_X 里 95 张图标占了大半体积，用不上
    icon = os.path.join(SRC, "Script_X", "icon")
    if os.path.isdir(icon):
        shutil.rmtree(icon, ignore_errors=True)
    return os.path.isdir(os.path.join(SRC, "Rewrite"))


def head_of(text: str) -> str:
    """只取文件顶部那段注释，避免误读正文里的 [rewrite_local] 字样。"""
    idx = text.find("*****/")
    if idx > 0 and idx < 4000:
        return text[:idx]
    return text[:2000]


def field(head: str, *keys: str) -> str:
    for k in keys:
        m = re.search(rf"{k}\s*[：:]\s*(.+)", head)
        if m:
            return m.group(1).strip()
    return ""


def parse_loose(text: str):
    """没有 [rewrite_local] 段头的兜底：有的文件把规则裸写在注释块里，
    还有的用 Surge 的 `http-response <pattern> script-path=<url>` 写法。"""
    rules = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s[0] in "#;" or s.startswith("//"):
            continue
        if " url " in s and (s.startswith("^") or s.startswith("http")):
            pattern, rest = s.split(" url ", 1)
            parts = rest.split()
            if parts:
                rules.append((pattern.strip(), parts[0], " ".join(parts[1:]).strip()))
            continue
        m = re.match(r"(http-(?:response|request))\s+(\S+)\s+.*?script-path=(\S+)", s)
        if m:
            typ = "script-response-body" if m.group(1) == "http-response" else "script-request-body"
            rules.append((m.group(2), typ, m.group(3)))
    return rules


def parse(text: str):
    """返回 (项目名, 日期, 作者, [(pattern, type, arg)], [hostname])"""
    head = head_of(text)
    name = field(head, "项目名称", "项目名字", "脚本名称", "项目功能")
    date = field(head, "更新日期", "更新")
    author = field(head, "脚本作者", "作者")

    rules = []
    seg = re.search(r"\[rewrite_local\]([\s\S]*?)(?=\n\[|\*\*\*|$)", head)
    if seg:
        for line in seg.group(1).splitlines():
            line = line.strip()
            if not line or line[0] in "#;" or line.startswith("//"):
                continue
            if " url " not in line:
                continue
            pattern, rest = line.split(" url ", 1)
            parts = rest.split()
            if not parts:
                continue
            typ = parts[0]
            arg = " ".join(parts[1:]).strip()
            rules.append((pattern.strip(), typ, arg))
    else:
        rules = parse_loose(text)

    hosts = []
    for scope in (head, text[:6000]):
        m = re.search(r"hostname\s*=\s*(.+)", scope)
        if not m:
            continue
        for h in re.split(r"[,\s]+", m.group(1).strip().lstrip("-").strip()):
            h = h.strip().strip(",")
            if h and h not in ("-", "%APPEND%"):
                hosts.append(h)
        break
    return name, date, author, rules, hosts


def slug_of(rel: str) -> str:
    s = rel.replace(os.sep, "/").lower()
    s = re.sub(r"\.js$", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "script"


def self_url(rel: str) -> str:
    return f"{RAW}/{rel.replace(os.sep, '/')}"


def copy_vendor() -> int:
    """原样复制脚本与清单，跳过 .git / 图片 / 说明文件。"""
    src = os.path.join(SRC, "Rewrite")
    dst = VENDOR_OUT / "rewrite"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for path in glob.glob(os.path.join(src, "**", "*"), recursive=True):
        if not os.path.isfile(path):
            continue
        rel = os.path.relpath(path, src)
        if rel.split(os.sep)[0] == ".git":
            continue
        if path.rsplit(".", 1)[-1].lower() in ("png", "jpg", "jpeg", "gif", "md"):
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        n += 1
    return n


def norm_filter(src: str, name: str) -> tuple:
    """Surge 风格清单 → QuanX：host→host、DOMAIN→host、REJECT→reject，扔掉 QuanX 不认的类型。"""
    out, drop = [], 0
    for line in pathlib.Path(src).read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s[0] in "#;" or s.startswith("//"):
            out.append(s) if s.startswith("#") and not s.startswith("#!") else None
            continue
        parts = [x.strip() for x in s.split(",")]
        if len(parts) < 2:
            continue
        typ = parts[0].lower()
        val = parts[1]
        pol = parts[2].lower() if len(parts) > 2 else ""
        if typ in ("process-name", "user-agent", "url-regex", "and", "or", "not"):
            drop += 1
            continue
        typ = {"domain": "host", "domain-suffix": "host-suffix", "domain-keyword": "host-keyword",
               "ip-cidr": "ip-cidr", "ip6-cidr": "ip-cidr6", "ip-cidr6": "ip-cidr6"}.get(typ, typ)
        if typ == "ip-cidr" and ":" in val:
            typ = "ip-cidr6"
        if not pol:
            drop += 1
            continue
        pol = {"reject": "reject", "direct": "direct", "proxy": "proxy"}.get(pol, pol)
        out.append(f"{typ}, {val}, {pol}")
    body = [x for x in out if x and not x.startswith("#")]
    head = [f"#!name={name}", f"#!desc=chxm1023 Script_X 原清单归一为 QuanX 写法，"
                              f"剔除 {drop} 条 QuanX 不支持的类型"]
    return head + body, drop


def main() -> int:
    offline = "--offline" in sys.argv
    if not ensure_source(offline):
        print("✗ 没有上游副本，退出")
        return 1

    OUT_SNIP.mkdir(parents=True, exist_ok=True)
    for old in OUT_SNIP.glob("chxm-*.snippet"):
        old.unlink()

    copied = copy_vendor()
    print(f"· 复刻脚本 {copied} 个 → vendor/chxm1023/rewrite/")

    files = sorted(glob.glob(os.path.join(SRC, "Rewrite", "**", "*.js"), recursive=True))
    cand, nohead, bad = [], [], 0
    for path in files:
        rel = os.path.relpath(path, os.path.join(SRC, "Rewrite")).replace(os.sep, "/")
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
        name, date, author, rules, hosts = parse(text)
        if not rules:
            nohead.append(rel)
            continue
        lines = []
        for pattern, typ, arg in rules:
            if typ in BAD_TYPES:
                bad += 1
                continue
            if typ.startswith("script-"):
                # script 参数换成自托管地址；文件名对不上就退回仓库内同名文件
                fn = os.path.basename(arg.split("?", 1)[0]) if arg else os.path.basename(rel)
                target = next((c for c in (rel, fn) if (VENDOR_OUT / "rewrite" / c).exists()), rel)
                arg = self_url(target)
            lines.append(f"{pattern} url {typ}" + (f" {arg}" if arg else ""))
        if not lines:
            continue
        cand.append({"rel": rel, "lines": lines, "hosts": hosts, "date": date,
                     "author": author, "name": name or os.path.splitext(os.path.basename(rel))[0]})

    # 上游有同一个 App 两个文件的情况（FT.js 与 cloudfront.js 都是 FT 中文网）。
    # 中文项目名完全一致才合并，主 slug 取规则最多的那份，保住单文件引用地址。
    groups, order = {}, []
    for it in cand:
        if it["name"] not in groups:
            groups[it["name"]] = []
            order.append(it["name"])
        groups[it["name"]].append(it)

    # 沿用上次的 slug，避免上游调序导致已经贴进 QuanX 的地址失效
    idx_path = ROOT / "dist" / "index" / "scripts-index.json"
    base = {"count": 0, "items": []}
    if idx_path.exists():
        try:
            base = json.loads(idx_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    prev_slug = {x["name"]: x["slug"].replace("chxm-", "")
                 for x in base.get("items", []) if x.get("src") == "chxm1023"}

    # build_xm_scripts.py 会先整体重写 scripts-index.json，chxm 项在那时被清掉，
    # 于是这里读不到上次的 slug，同名合并的那几个（傲软抠图 / Tripsy / FT …）
    # 会每天在 arqjt ⇄ aoruan 之间来回改名，引用地址全废。
    # 兜底：工作区读不到就去 git HEAD 里读上一次提交的版本。
    if not prev_slug:
        try:
            import subprocess
            head = subprocess.run(
                ["git", "show", "HEAD:dist/index/scripts-index.json"],
                cwd=ROOT, capture_output=True, text=True, check=True).stdout
            prev_slug = {x["name"]: x["slug"].replace("chxm-", "")
                         for x in json.loads(head).get("items", [])
                         if x.get("src") == "chxm1023"}
            if prev_slug:
                print(f"  从 git HEAD 取回 {len(prev_slug)} 个旧 slug")
        except Exception as e:
            print(f"  旧 slug 回退失败（不影响生成）：{e}")

    items, all_hosts, seen = [], set(), {}
    for name in order:
        group = sorted(groups[name], key=lambda x: (-len(x["lines"]), x["rel"]))
        head_item = group[0]
        lines, hosts, rels, seen_line = [], set(), [], set()
        for it in group:
            rels.append(it["rel"])
            for line in it["lines"]:
                if line in seen_line:
                    continue
                seen_line.add(line)
                lines.append(line)
            hosts.update(it["hosts"])

        slug = prev_slug.get(name) or slug_of(head_item["rel"])
        if slug in seen:
            slug = f"{slug}-{len(seen)}"
        seen[slug] = 1

        desc = (f"{len(lines)} 条重写；复刻自 chxm1023/Rewrite/"
                + "、".join(rels) + (f"，上游更新 {head_item['date']}" if head_item["date"] else "")
                + "；脚本原件见 vendor/chxm1023/rewrite/")
        head = [
            f"#!name=chxm1023 · {name}",
            f"#!desc={desc}",
            "# 脚本型重写：需要 MITM 解密 + 脚本引擎才生效",
        ]
        (OUT_SNIP / f"chxm-{slug}.snippet").write_text("\n".join(head + lines) + "\n", encoding="utf-8")
        all_hosts.update(hosts)
        items.append({"slug": f"chxm-{slug}", "name": name, "rules": len(lines),
                      "hosts": len(hosts), "src": "chxm1023",
                      "file": f"dist/scripts/chxm-{slug}.snippet",
                      "vendor": "、".join(f"vendor/chxm1023/rewrite/{r}" for r in rels),
                      "date": head_item["date"], "author": head_item["author"] or "@ddm1023"})

    items.sort(key=lambda x: (-x["rules"], x["name"]))

    # 与 XiaoMao 的脚本表合并：先剔掉上一次写入的 chxm 条目，避免重复
    kept = [x for x in base.get("items", []) if x.get("src") != "chxm1023"]
    merged = sorted(kept + items, key=lambda x: (-x["rules"], x["name"]))
    idx_path.write_text(json.dumps({"count": len(merged), "generated": f"{NOW:%Y-%m-%d %H:%M}",
                                    "items": merged,
                                    "noentry": [{"file": f"vendor/chxm1023/rewrite/{r}", "why": "无 URL 入口"}
                                                for r in nohead]},
                                   ensure_ascii=False, indent=1), encoding="utf-8")

    md = [f"# App 脚本（{len(merged)} 个）", "",
          f"自动生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)。地址前缀 "
          f"`https://raw.githubusercontent.com/wangba2023/qx-kit/qx/`", "",
          "| 脚本 | slug | 规则 | MITM | 来源 |", "| :--- | :--- | ---: | ---: | :--- |"]
    for it in merged:
        md.append(f"| {it['name']} | `{it['slug']}` | {it['rules']} | {it['hosts']} | {it.get('src','')} |")
    if nohead:
        md += ["", "## 复刻但未出片", "",
               "这几个文件本身没有 URL 入口，只能当原件留在 vendor 里：", ""]
        md += [f"- `vendor/chxm1023/rewrite/{r}` —— " +
               ("加密体，无注释头" if r.endswith(("lofo.js", "sjyz.js")) else
                "纯数据 / 纯函数，pattern 在上游别处") for r in nohead]
    (ROOT / "dist" / "index" / "scripts-index.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    DATA.mkdir(exist_ok=True)
    (DATA / "hosts" / "chxm-hosts.txt").write_text("\n".join(sorted(all_hosts)) + "\n", encoding="utf-8")

    # Script_X/filter 的两份清单 → lists/，归广告区
    nlists = 0
    fx = os.path.join(SRC, "Script_X", "filter")
    if os.path.isdir(fx):
        LISTS.mkdir(exist_ok=True)
        for src, out, label in (
            (os.path.join(fx, "Fake.list"), LISTS / "chxm-fake.list", "chxm1023 瓜子影视等直连清单"),
            (os.path.join(fx, "fanqiead.list"), LISTS / "chxm-fanqiead.list", "chxm1023 番茄小说去广告"),
        ):
            if not os.path.exists(src):
                continue
            lines, drop = norm_filter(src, label)
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            nlists += 1
            print(f"· {os.path.basename(out)}：{len(lines) - 2} 条（剔除 {drop} 条）")

    print(f"解析 {len(files)} 个 js → 出片 {len(items)} 个；无重写头 {len(nohead)} 个；"
          f"跳过不支持类型 {bad} 条")
    print(f"MITM 主机名 {len(all_hosts)} 个 → data/hosts/chxm-hosts.txt")
    print(f"合并后脚本表共 {len(merged)} 条 → dist/index/scripts-index.json")
    if nohead:
        print("  无重写头：" + "、".join(nohead))
    return 0


if __name__ == "__main__":
    sys.exit(main())
