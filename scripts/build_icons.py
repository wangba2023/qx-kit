#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 Quantumult X 图标库（iconset JSON）

QX 的图标库格式：
  {"name": "...", "description": "...", "icons": [{"name": "...", "url": "..."}]}

导入靠 URL scheme：
  quantumult.app/x/open-app/ui?module=gallery&type=icon&action=add&content=["<json url>"]

本脚本合并多个上游图标库，去重后输出 docs/icon-library.json。
重名保留先到的：Qure Color 排第一，视觉风格最统一，页面里其它地方也在用它。

源分两类：
  · JSON 图标库（上游已经整理好 name/url）
  · 仓库目录扫描（拿 git tree 自己拼 raw 地址，覆盖上游没出 json 的那批）
"""

from __future__ import annotations

import json
import os
import re
import sys
import hashlib
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "docs" / "icon-library-v4.json"   # 唯一一份，页面与一键导入都引用它   # 页面和一键导入实际引用这份

UA = "qx-kit-iconbuilder/1.0 (+https://github.com/wangba2023/qx-kit)"

SOURCES = [
    ("离歌图标库", "https://raw.githubusercontent.com/lige47/lige_icon/main/ligeicon.json"),
]

# 仓库目录扫描源：(显示名, owner/repo, 分支, 只收这些前缀的路径)
# 顺序就是优先级，先到的占住这个名字。
#
# 踩过的坑：
#   · Semporia 的 Flag-icon 里混着 macOS 的 ._XX.png 资源叉，数量约占一半，必须跳过
#   · guardiora 根目录有几个 UUID 命名的图，不是图标
#   · Blowater998/Icon 是 Qure 的镜像（作者自己写了原版 Koolson），收了只会全撞名，跳过
REPO_SOURCES = [
    ("Semporia 气泡", "Semporia/Quantumult-X", "master",
     ("Bubble/IconSet", "Bubble/Social-Logo", "Bubble/Flag-icon")),
    ("zwjtano 手绘水彩", "zwjtano/icons", "main", ("icons/",)),
    ("Oasisic 品牌", "Hawaiine/Oasisic-Icons", "main", ("icons/",)),
    ("Former-Years", "Former-Years/icon", "master", ("",)),
    ("guardiora Qure 扩展", "guardiora/qxicon", "master", ("IconSet/",)),
    ("erdongchanyo 机场/任务", "erdongchanyo/icon", "main",
     ("Airport/", "Policy-Filter/", "Policy-Country/", "taskicon/")),
    ("Zure", "HenrySoong/Zure", "master", ("IconSet/",)),
    ("jokefrelon 策略组", "jokefrelon/quanx_policy_icon", "main", ("icons/",)),
    ("AppIcon 稀有应用", "StricklandF/AppIcon", "main", ("",)),
    ("Joftal QX", "Joftal/QuantumultX-Icon", "master", ("QX-Icon/",)),
    ("noobsora 补充", "noobsora/QuanX-Icons", "main", ("IconSet/",)),
]

RAW_PREFIX = "https://raw.githubusercontent.com/"
ICON_DIR = ROOT / "docs" / "icons"
ICON_BASE = "https://wangba2023.github.io/qx-kit/icons/"
MANIFEST = ICON_DIR / ".manifest.json"
MAX_PER_APP = 4  # 同一 App 最多保留几个配色版本

# 手动剔除：重复、拼写错误、没意义的条目，每日重建时不要再收回来
BLOCKLIST = {   # 比对前会做名字归一化，所以 github_1 / github(1) / Github1 都算 github1
    "githubletter",
    "githubthub",
    "github1",    # 144x76 非正方形，方形图标框里会被拉变形
    "github2",
    "githubmini",
    "wifiwannengyaoshi",  # 用户不要这个图标
    # 浅底上完全没有对比度，选图标时就是一块空白（强对比像素 <3%）
    "amytelecom1",
    "dazn2",
    "degyax",
    "hbo2",
    # 预览总览图（一堆图标拼一张）和褪色变体，缩略图里就是一块空白/花屏
    "qurepreviewall",
    "uk4",
    "uk2",  # 108x54 横图，塞进方形图标框会变形
    # 图标自带一块不透明的白底板，放进卡片里就是"小方块套大方块"，四周一圈灰边
    "10000",
    "10086",
    "52pojie",
    "717",
    "abc",
    "alipayvoucher",
    "bochk",
    "bankcomm",
    "ccb",
    "ewb",
    "futubull",
    "grab",
    "hsbchk",
    "langguoyy",
    "qqreadsign",
    "rockflow",
    "scbhk",
    "suya",
    "standardchartered",
    "surgerun",
    "surgerun1",
    "sync",
    "textnow",
    "trust",
    "webmoney",
    "yunsaoma",
    "ddnc",
    "erke",
    "jdjdh",
    "jdjd",
    "jrtt",
    "qinglong",
    "qqvipcheckin",
    "qqread",
    "tjdd",
    "usmart",
    "videoqq",
    "webhooks",
    "yili",
    "zsyh",



    "bkcloud",
    "embyiris",
    "jiajiayun",
    "luffy",
    "starz",

    "chuixueyun",
    "chuixueyun1",
    "kendeji",
    "mesl",
    "niconico2",
    "v2paw",
    "zhuanyi1",

    # 白/浅色图标，合成到浅灰底上几乎看不见（可见度 <12%），选图标时就是一块空白
    "98k",
    "applefitness+letter",
    "dji",
    "ebay2",
    "ednovas",
    "espn+2",
    "fengling1",
    "hkbeup1",
    "nike",
    "novonet",
    "nowhere",
    "samsung",
    "shouhou2",
    "sony",
    "synology",
    "tencent",
    "tidal2",
    "vivo",
    "warnerbrosdiscovery",
    "yunyou",
    "zlibrary",
}


def safe_name(name: str, data: bytes | None = None) -> str:
    """图标文件名：可读 slug + 短哈希。

    哈希取**图片内容**而不是名字。原来按名字算，图换了 URL 也不变，
    QuanX 按地址缓存图片，换过图的位置在手机上一直是旧的，甚至把一次失败
    缓存成永久空白。改成内容指纹后，图一变地址就变，客户端自然会重新拉。
    """
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")[:40]
    seed = hashlib.md5(data).hexdigest() if data else hashlib.md5(name.encode("utf-8")).hexdigest()
    return (f"{s}-{seed[:8]}" if s else seed[:8]) + ".png"


def download(url: str) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except Exception:
        return None


def _psnr(a, b) -> float:
    """两张 RGBA 图的 PSNR。纯 Pillow 算，用来卡"肉眼有没有差"，省得压坏边缘。"""
    import math

    from PIL import ImageChops

    total = 0.0
    for band in ImageChops.difference(a, b).split():
        total += sum(i * i * c for i, c in enumerate(band.histogram()))
    mse = total / max(1, a.width * a.height * 4)
    return 99.0 if mse == 0 else 10 * math.log10(255.0 * 255.0 / mse)


def _encode(im, colors: int):
    """调色板量化并编码。透明度按原图还原，避免半透明边缘被量化成脏边。"""
    import io

    from PIL import Image

    if colors == "octree":
        q = im.quantize(colors=256, method=Image.Quantize.FASTOCTREE).convert("RGBA")
    else:
        q = im.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT).convert("RGBA")
        q.putalpha(im.getchannel("A"))
    buf = io.BytesIO()
    q.save(buf, "PNG", optimize=True, compress_level=9)
    blob = buf.getvalue()
    return Image.open(io.BytesIO(blob)).convert("RGBA"), blob


def shrink(data: bytes, edge: int = 144) -> bytes:
    """长边压到 144px，再做调色板瘦身。QuanX 里图标只显示几十像素，
    原图动辄 1200+、单张十几 KB，2563 张加起来几十 MB，手机端拉图又慢又容易超时。

    每张图试三档调色板，只有 PSNR ≥ 35dB（肉眼看不出）才采用，取体积最小的一版；
    都不达标就退回无损保存，绝不为了省字节牺牲画质。

    没装 Pillow 就原样返回，不影响主流程。
    """
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as src:
            im = src.convert("RGBA")
        if max(im.size) > edge:
            r = edge / max(im.size)
            im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
        best = None
        for colors in ("octree", 128, 64):
            try:
                got, blob = _encode(im, colors)
            except Exception:
                continue
            if _psnr(im, got) < 35:
                continue
            if best is None or len(blob) < len(best):
                best = blob
        if best is not None:
            return best
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True, compress_level=9)
        return buf.getvalue()
    except Exception:
        return data

def alpha_ratio(data: bytes) -> float:
    """不透明像素占比。用来识别上游存的空图层（点开全透明那种）。"""
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as im:
            im = im.convert("RGBA")
            h = im.getchannel("A").histogram()
            return sum(h[250:]) / (im.size[0] * im.size[1])
    except Exception:
        return 1.0


def without_copy_suffix(url: str) -> str:
    """foo(1).png → foo.png。上游有不少浏览器重复下载留下的 (1) 副本，其中夹着空图层。"""
    return re.sub(r"\(\d+\)(?=\.[A-Za-z]+$)", "", url)

def name_rank(n: str) -> tuple:
    """同名重复时谁优先：没有 (1) 副本后缀 > 纯 ASCII > 名字短。"""
    return (
        1 if re.search(r"\(\d+\)$", n) else 0,
        1 if re.search(r"[^\x00-\x7f]", n) else 0,
        len(n),
        n.lower(),
    )


def is_faded(path: Path) -> bool:
    """在 QuanX 的浅灰图标卡片上看不出东西的，视为不可用。

    做法是把图合成到 #f2f2f2 上，数有多少像素和背景的感知差超过阈值。
    这样纯白、浅灰、浅黄这类"有图案但看不见"的都能识别出来；
    而日本国旗那种白底红圆的，红圆面积够大，不会被误伤。
    """
    BG = (242, 242, 242)
    try:
        from PIL import Image

        with Image.open(path) as im:
            px = im.convert("RGBA").resize((40, 40)).getdata()
        vis = tot = 0
        for r, g, b, a in px:
            tot += 1
            if a < 30:
                continue
            al = a / 255
            dist = (((r - BG[0]) ** 2 + (g - BG[1]) ** 2 + (b - BG[2]) ** 2) ** 0.5) * al
            if dist > 28:
                vis += 1
        return tot > 0 and vis / tot < 0.08
    except Exception:
        return False


def name_norm(n: str) -> str:
    """名字归一化：去掉大小写、空格、下划线、括号差异。

    Apple_Music / apple-music / AppleMusic 在配置里指同一个 App，
    保留多个版本只会让选择器变长。
    """
    return re.sub(r"[\s_\-\.\(\)]+", "", n).lower()

def app_base(n: str) -> str:
    """同一 App 的变体归到一起：bilibili_1 / bilibili(2) → bilibili。"""
    if re.fullmatch(r"[\d.]+", n):
        return n.lower()  # 纯数字是不同业务，别合并
    b = re.sub(r"[\(\)_\-\s]*\d+[\)]?$", "", n).strip().lower()
    b = re.sub(r"[\(\)_\-\s]?letter$", "", b).strip()
    return b or n.lower()

def load_manifest() -> dict:
    """名字 → 文件名 的映射，用来判断本地是否已有这张图、省掉重复下载。"""
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except Exception:
        return {}


def localize(name: str, url: str, manifest: dict | None = None) -> str:
    """图标落到 docs/icons 自托管。

    raw.githubusercontent.com 在国内基本连不上，原本直接引用上游会一片空白。
    jsDelivr 对 png 会 301 回 raw，第三方镜像也不稳定，所以干脆收进自己的
    Pages：国内可直连，也不再受上游域名变化影响。已存在的文件不重复下载，
    每日构建只补新增的几个。
    """
    if manifest is not None:
        known = manifest.get(name)
        if known:
            p = ICON_DIR / known
            if p.exists() and p.stat().st_size > 100:
                return ICON_BASE + known

    data = download(url)
    if not data or len(data) < 100:
        return url  # 拉不到就先留着原地址，别把图标搞丢
    # 上游偶尔存成空图层（几乎全透明），换同名去 (1) 的版本；换不到就跳过这条
    if alpha_ratio(data) < 0.01:
        alt = without_copy_suffix(url)
        alt_data = download(alt) if alt != url else None
        if alt_data and alpha_ratio(alt_data) >= 0.01:
            data = alt_data
        else:
            print(f"  ! 跳过空图层图标 {name}", file=sys.stderr)
            return url
    data = shrink(data)
    fn = safe_name(name, data)
    dest = ICON_DIR / fn
    if not (dest.exists() and dest.stat().st_size == len(data)):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    if manifest is not None:
        manifest[name] = fn
    return ICON_BASE + fn


UUID_RE = re.compile(r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\.png$")

# Qure 的 Other/QureColor-All.json 只有 310 条，Color 目录实际有 355 个（ChatGPT 等就漏在里面），
# 直接扫目录才全。匿名 API 每小时 60 次，一天一次够用；挂了回退到那个 json。
QURE_DIR_API = "https://api.github.com/repos/Koolson/Qure/contents/IconSet/Color"
QURE_FALLBACK = "https://raw.githubusercontent.com/Koolson/Qure/master/Other/QureColor-All.json"

# QureColor-All.json 实际只到 310 条，Color 目录有 355 个。这 45 个是差集（2026-12 核对），
# 含 ChatGPT / Claude / Copilot / Weibo / X 这些常用的。API 拿不到目录时靠它补齐，
# 不然回退分支会安静地少掉一批图标。
QURE_EXTRA = [
    "AI", "AR", "AmyTelecom_1", "Apeach", "Apple_Intelligence", "Argentina",
    "Brown", "ChatGPT", "Claude", "Codex", "Copilot", "CreamData", "Epic_Games",
    "Fries", "Gmail", "Google_Antigravity", "Google_Voice",
    "Kakao", "LA", "LA_Map", "LinkCube", "Linkedin", "Naiko", "Ninja", "Nintendo",
    "Pirate_Nation", "PlayStation", "PlayStation_1", "Rainbow", "Rainbow_1",
    "Renzhe", "Ring", "Ryan", "Siri_AI", "Star_2", "Streaming!CN", "UA", "Ukraine",
    "Weibo", "X", "Xbox", "iQIYI_1", "ssLinks",
]
QURE_BASE_URL = "https://raw.githubusercontent.com/Koolson/Qure/master/IconSet/Color"


def qre_icon_list():
    d = fetch(QURE_DIR_API)
    if isinstance(d, list):
        out = [
            {"name": x["name"][:-4], "url": x.get("download_url") or ""}
            for x in d
            if x.get("name", "").endswith(".png") and x.get("download_url")
        ]
        if len(out) >= 300:
            print(f"  Qure 目录扫描：{len(out)} 个")
            return out

    d = fetch(QURE_FALLBACK)
    base = d["icons"] if isinstance(d, dict) and d.get("icons") else []
    if not base:
        return []
    have = {norm(i.get("name") or "").lower() for i in base}
    for n in QURE_EXTRA:
        if n.lower() not in have:
            base.append({"name": n, "url": f"{QURE_BASE_URL}/{n}.png"})
    print(f"  Qure 目录取不到，用 json {len(have)} 条 + 补漏 {len(QURE_EXTRA)} → {len(base)} 个")
    return base


def fetch(url: str, tries: int = 3):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    headers = {"User-Agent": UA}
    if token and "api.github.com" in url:
        headers["Authorization"] = f"token {token}"
    last = ""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
    print(f"! 拉取失败 {url[:80]} → {last}", file=sys.stderr)
    return None


def norm(name: str) -> str:
    """图标名去扩展名，统一小写做去重键。"""
    n = str(name).strip()
    if n.lower().endswith(".png"):
        n = n[:-4]
    return n


def scan_repo(label: str, repo: str, branch: str, prefixes: tuple[str, ...]):
    """扫一个仓库的 git tree，把 .png 拼成 raw 地址。

    prefixes 为 ("",) 表示整个仓库都收（根目录放图的那种）。
    """
    tree = fetch(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1")
    if not isinstance(tree, dict) or "tree" not in tree:
        print(f"  {label}：树取不到", file=sys.stderr)
        return []
    if tree.get("truncated"):
        print(f"  {label}：树被截断，可能少收", file=sys.stderr)

    all_dirs = prefixes == ("",)
    out = []
    for node in tree["tree"]:
        p = node.get("path", "")
        if not p.lower().endswith(".png"):
            continue
        base = p.rsplit("/", 1)[-1]
        # macOS 往 git 里带进来的资源叉（._Soul.png），不是图片
        if base.startswith("."):
            continue
        if UUID_RE.match(base):
            continue
        if not all_dirs and not any(p.startswith(pre) for pre in prefixes):
            continue
        out.append({
            "name": norm(base),
            "url": "https://raw.githubusercontent.com/"
                   f"{repo}/{branch}/{urllib.parse.quote(p, safe='/')}",
        })
    print(f"  {label}：{len(out)} 个")
    return out


def main() -> int:
    icons: dict[str, dict] = {}
    stat = []

    # Qure 先入，重名保留它（视觉风格统一）
    qre = qre_icon_list()
    added = 0
    for it in qre:
        name = norm(it.get("name") or "")
        u = str(it.get("url") or "").strip()
        if not name or not u.startswith("http"):
            continue
        key = name.lower()
        if key in icons:
            continue
        icons[key] = {"name": name, "url": u}
        added += 1
    stat.append(("Qure Color", added, f"源 {len(qre)} 条"))

    for label, url in SOURCES:
        d = fetch(url)
        if not d:
            stat.append((label, 0, "拉取失败"))
            continue
        items = d.get("icons") or []
        added = 0
        for it in items:
            name = norm(it.get("name") or "")
            u = str(it.get("url") or "").strip()
            if not name or not u.startswith("http"):
                continue
            key = name.lower()
            if key in icons:  # 先到先得：Qure 在前，风格优先
                continue
            icons[key] = {"name": name, "url": u}
            added += 1
        stat.append((label, added, f"源 {len(items)} 条"))

    # 目录扫描型：覆盖上游没整理成 json 的那批仓库
    for label, repo, branch, prefixes in REPO_SOURCES:
        items = scan_repo(label, repo, branch, prefixes)
        if not items:
            stat.append((label, 0, "空"))
            continue
        added = 0
        for it in items:
            key = it["name"].lower()
            if not key or key in icons:
                continue
            icons[key] = it
            added += 1
        stat.append((label, added, f"扫到 {len(items)} 个"))

    if not icons:
        print("两个源都拿不到，放弃生成", file=sys.stderr)
        return 1

    # 图标统一收到 docs/icons 自托管，改写为 Pages 地址
    print("落地图标到 docs/icons …")
    manifest = load_manifest()
    for it in icons.values():
        it["url"] = localize(it["name"], it["url"], manifest)

    # 剔除看不清的与内容重复的：浅底上没对比度的等于空白；重复项按名字质量留一个
    kept: dict[str, dict] = {}
    seen_hash: dict[str, str] = {}
    seen_norm: dict[str, str] = {}
    n_white = n_dup = 0
    for it in sorted(icons.values(), key=lambda x: name_rank(x["name"])):
        if name_norm(it["name"]) in BLOCKLIST:
            continue
        if not it["url"].startswith(ICON_BASE):
            continue
        f = ICON_DIR / it["url"].rsplit("/", 1)[-1]
        if not f.exists():
            continue
        if is_faded(f):
            n_white += 1
            continue
        h = hashlib.sha256(f.read_bytes()).hexdigest()
        if h in seen_hash:
            n_dup += 1
            continue
        # 名字归一化去重：Apple_Music / apple-music / AppleMusic 只留一个
        nk = name_norm(it["name"])
        if nk in seen_norm:
            n_dup += 1
            continue
        seen_hash[h] = it["name"]
        seen_norm[nk] = it["name"]
        kept[it["name"].lower()] = it
    icons = kept
    if n_white or n_dup:
        print(f"  剔除低可见度 {n_white} 个、重复 {n_dup} 个，保留 {len(icons)} 个")

    # 同一 App 的配色变体最多留 4 个，太多了在选择器里反而挑不出来
    grouped: dict[str, list] = {}
    for it in icons.values():
        grouped.setdefault(app_base(it["name"]), []).append(it)
    trimmed: dict[str, dict] = {}
    n_trim = 0
    for items in grouped.values():
        chosen = items if len(items) <= MAX_PER_APP else sorted(items, key=lambda x: name_rank(x["name"]))[:MAX_PER_APP]
        n_trim += len(items) - len(chosen)
        for it in chosen:
            trimmed[it["name"].lower()] = it
    icons = trimmed
    if n_trim:
        print(f"  同 App 变体超 {MAX_PER_APP} 个的裁掉 {n_trim} 个，保留 {len(icons)} 个")

    payload = {
        "name": "qx-kit 图标库",
        "description": (
            f"{len(stat)} 个上游图标源去重合并的 {len(icons)} 个图标，"
            "重名保留 Qure 版本以统一视觉风格。@wangba2023"
        ),
        "icons": sorted(icons.values(), key=lambda x: x["name"].lower()),
    }

    # 目录里没被引用的图直接删掉：
    # 之前是先下载再过滤，被过滤掉的留在 docs/icons 里越积越多（最多时 279 个没人用的文件）
    used = {it["url"].rsplit("/", 1)[-1] for it in icons.values() if it["url"].startswith(ICON_BASE)}
    orphan = 0
    if ICON_DIR.exists():
        for f in ICON_DIR.glob("*.png"):
            if f.name not in used:
                f.unlink()
                orphan += 1
    if orphan:
        print(f"  清掉未引用的残留图标 {orphan} 个")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(f"写入 {OUT.relative_to(ROOT)}  {len(text):,} 字节")

    # v3 是页面和一键导入实际引用的地址（换 URL 绕开 QuanX 的地址缓存）。
    OUT_V4.write_text(text, encoding="utf-8")
    MANIFEST.write_text(json.dumps({k: v for k, v in sorted(manifest.items())}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"写入 {OUT_V4.relative_to(ROOT)}  {len(text):,} 字节（与主文件保持同一份内容）")

    print("")
    for label, n, note in stat:
        print(f"  {label}: 收录 {n:,} 个（{note}）")
    print(f"  合计去重后 {len(icons):,} 个")

    # 关键图标自检：这几个必须有，否则说明上游改了结构
    must = ["soul", "apple", "telegram", "reject", "direct", "final"]
    missing = [m for m in must if m not in icons]
    if missing:
        print(f"! 缺少关键图标 {missing}，检查上游是否变格式", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
