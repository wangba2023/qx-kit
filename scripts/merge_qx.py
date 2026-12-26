#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quantumult X 重写资源整合器
==========================

读取 sources.list（每条一行，就是 QuanX「重写-规则资源」里的那行引用），
把全部上游内容拉下来解析、去重、合并成一份可直接引用的资源：

  dist/merged.snippet      -> [rewrite_local] + [mitm]   （挂到 [rewrite_remote]）
  dist/filters.snippet     -> [filter_local]             （挂到 [filter_remote]，可选）
  dist/resources.conf      -> 接入清单，复制进 QuanX 配置即可
  dist/sources.normalized.list -> 规范化后的分源清单（想分源引用时用）
  dist/report/report.md -> 每个源的抓取状态 / 规则数 / 冲突 / 丢弃项

纯标准库，无第三方依赖。用法：
  python3 scripts/merge_qx.py                # 在线抓取 + 合并
  python3 scripts/merge_qx.py --offline      # 只用 cache/，不发请求
  python3 scripts/merge_qx.py --no-derive    # 不自动从规则推导 hostname
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
CACHE_DIR = ROOT / "cache"
DIST_DIR = ROOT / "dist"
RAW = "https://raw.githubusercontent.com/wangba2023/qx-kit/qx/"
DATA_DIR = ROOT / "data"
LOCAL_DIR = ROOT / "local"
SOURCES_FILE = ROOT / "data" / "sources.list"

UA = "Quantumult%20X/1.4.1"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)

# QuanX [rewrite_local] 支持的 url 类型
QX_URL_TYPES = {
    "reject", "reject-200", "reject-img", "reject-dict", "reject-array", "reject-regexp",
    "302", "307",
    "request-header", "response-header", "request-body", "response-body",
    "script-request-header", "script-request-body", "script-response-header",
    "script-response-body", "script-echo-response", "script-analyze-echo-response",
    "script-analyze-response-body", "jsonjq-response-body",
}
# 需要第三段目标体的类型
NEED_TARGET = {
    "302", "307", "request-header", "response-header", "request-body", "response-body",
    "script-request-header", "script-request-body", "script-response-header",
    "script-response-body", "script-echo-response", "script-analyze-echo-response",
    "script-analyze-response-body", "jsonjq-response-body",
}

SECTION_ALIASES = {
    "rewrite_local": "rewrite_local",
    "url rewrite": "url_rewrite",          # Surge / Loon
    "rewrite": "url_rewrite",              # Loon
    "script": "script",                    # Surge / Loon module
    "mitm": "mitm",
    "rule": "rule",                        # Surge module
    "filter_local": "filter_local",
    "task_local": "task_local",
    "map local": "unsupported",
    "header rewrite": "unsupported",
    "body rewrite": "unsupported",
    "host": "unsupported",
    "hostname": "mitm",
    "general": "meta",
    "ssid_setting": "meta",
}

HOSTNAME_OK = re.compile(r"^[A-Za-z0-9*?_\-\.\[\]:]+$")
FILTER_RE = re.compile(
    r"^(host|host-suffix|host-keyword|host-wildcard|ip-cidr|ip-cidr6|ip6-cidr|geoip|final)\s*,", re.I)

# QuanX 没有通配符类型：*.a.com -> host-suffix a.com；a-*.b.com -> host-keyword a-
def qx_type(typ: str, value: str):
    t = typ.lower()
    if t == "ip6-cidr":
        return "ip-cidr6", value
    if t == "host-wildcard":
        v = value.strip()
        if v.startswith("*.") and "*" not in v[2:]:
            return "host-suffix", v[2:]
        if v.startswith("*"):
            return "host-keyword", v[1:]
        if v.endswith("*"):
            return "host-keyword", v[:-1]
        head = v.split("*")[0]
        if len(head) >= 4:
            return "host-keyword", head
        return None, value
    return t, value

RULE_TYPE_MAP = {
    "DOMAIN": "host",
    "DOMAIN-SUFFIX": "host-suffix",
    "DOMAIN-KEYWORD": "host-keyword",
    "IP-CIDR": "ip-cidr",
    "IP-CIDR6": "ip-cidr6",
    "GEOIP": "geoip",
    "FINAL": "final",
}
POLICY_MAP = {
    "REJECT": "reject",
    "REJECT-TINYGIF": "reject-img",
    "REJECT-DICT": "reject-dict",
    "REJECT-ARRAY": "reject-array",
    "REJECT-NO-DROP": "reject",
    "REJECT-DROP": "reject",
}


# --------------------------------------------------------------------------- #
# 数据模型
# --------------------------------------------------------------------------- #
@dataclass
class Source:
    raw: str
    url: str = ""
    tag: str = ""
    enabled: bool = True
    local: bool = False
    inserted: bool = False
    parser: bool = False
    interval: int = 0
    extra: dict = field(default_factory=dict)


@dataclass
class Parsed:
    rewrites: list = field(default_factory=list)      # (pattern, type, target, tag)
    filters: list = field(default_factory=list)       # (line, tag)
    hosts: list = field(default_factory=list)         # (host, tag)
    meta: dict = field(default_factory=dict)
    unsupported: dict = field(default_factory=dict)   # 段落/构造 -> 条数
    dropped: list = field(default_factory=list)       # (line, reason)


# --------------------------------------------------------------------------- #
# 解析 sources.list
# --------------------------------------------------------------------------- #
def parse_sources(path: Path) -> list[Source]:
    out: list[Source] = []
    if not path.exists():
        sys.exit(f"找不到清单文件：{path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().replace("\ufeff", "")
        if not line or line.startswith("#"):
            continue
        # 以「, 键=值」为分隔切分，容忍行尾被粘上的多余文字
        parts, buf = [], ""
        for chunk in re.split(r",\s*(?=[A-Za-z][A-Za-z0-9\-]*\s*=)", line):
            parts.append(chunk.strip())
        src = Source(raw=line, url=parts[0])
        src.local = not re.match(r"^https?://", src.url, re.I)  # 非 http(s) 视为本地文件
        for p in parts[1:]:
            if "=" not in p:
                continue
            k, v = p.split("=", 1)
            k, v = k.strip().lower(), v.strip()
            if k == "tag":
                src.tag = v
            elif k == "update-interval":
                src.interval = int(re.sub(r"\D", "", v) or 0)
            elif k in ("enabled", "opt-parser", "inserted-resource"):
                flag = v.split()[0].lower() in ("true", "1", "yes", "on") if v.split() else False
                if k == "enabled":
                    src.enabled = flag
                elif k == "opt-parser":
                    src.parser = flag
                elif k == "inserted-resource":
                    src.inserted = flag
            else:
                src.extra[k] = v
        if not src.tag:
            src.tag = Path(src.url).name or src.url
        out.append(src)
    return out


# --------------------------------------------------------------------------- #
# 抓取（带缓存 + 失败回退）
# --------------------------------------------------------------------------- #
def cache_paths(url: str) -> tuple[Path, Path]:
    h = hashlib.sha1(url.encode()).hexdigest()[:12]
    name = re.sub(r"[^\w.\-]", "_", Path(url.split("?")[0]).name) or "resource"
    return CACHE_DIR / f"{h}_{name}", CACHE_DIR / f"{h}_{name}.meta.json"


def http_get(url: str, timeout: int = 40, retries: int = 3) -> str:
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": UA, "Accept": "*/*", "Accept-Language": "*"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 网络异常全部交给重试
            last = e
            if i < retries - 1:
                time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{type(last).__name__}: {last}")


def fetch_source(src: Source, offline: bool) -> tuple[str | None, str, str]:
    """返回 (正文, 状态, 说明)。状态 ∈ ok / cached / failed / local / skipped"""
    if not src.enabled:
        return None, "skipped", "enabled=false"
    if src.inserted:
        return None, "skipped", "inserted-resource=true（已内联在配置里，不重复合并）"
    if src.local:
        p = LOCAL_DIR / Path(src.url).name
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace"), "local", str(p.relative_to(ROOT))
        return None, "pending", f"本地文件缺失，放进去后会自动合并：{p.relative_to(ROOT)}"

    body_p, meta_p = cache_paths(src.url)
    meta = {}
    if meta_p.exists():
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            meta = {}

    if not offline:
        try:
            body = http_get(src.url)
            if not looks_like_resource(body):
                raise RuntimeError("返回内容不像配置（可能是 404 页面/空文件）")
            body_p.write_text(body, encoding="utf-8")
            meta.update(
                url=src.url, fetched_at=NOW.isoformat(timespec="seconds"),
                bytes=len(body.encode()), sha1=hashlib.sha1(body.encode()).hexdigest()[:12],
            )
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            return body, "ok", f'{meta["bytes"]} B'
        except Exception as e:  # noqa: BLE001
            if body_p.exists():
                return body_p.read_text(encoding="utf-8", errors="replace"), "cached", f"抓取失败，用缓存：{e}"
            return None, "failed", str(e)

    if body_p.exists():
        return body_p.read_text(encoding="utf-8", errors="replace"), "cached", "离线模式"
    return None, "failed", "离线模式且无缓存"


def looks_like_resource(body: str) -> bool:
    if len(body.strip()) < 20:
        return False
    head = body[:2000].lower()
    if head.lstrip().startswith("<html") or "<!doctype html" in head:
        return False
    markers = ("url ", "hostname", "[rewrite", "[url rewrite", "[script", "[mitm", "[rule",
               "#!name", "// ==userscript==", "script-path", " reject", "reject")
    return any(m in body[:20000].lower() for m in markers)


# --------------------------------------------------------------------------- #
# 解析单个资源
# --------------------------------------------------------------------------- #
def tokens(line: str) -> list[str]:
    try:
        return shlex.split(line, comments=False, posix=False)
    except ValueError:
        return line.split()


def strip_quotes(s: str) -> str:
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    return s


def strip_wrap(s: str) -> str:
    """只剥「整段被一对引号包住、内部不再有同种引号」的外壳。

    不能直接用 strip_quotes：body 重写的 target 形如
    `"popTitle":".+?" response-body "popTitle":"` 首尾恰好都是引号，
    一律剥会把正则和替换串一起切坏。
    """
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"" and s[0] not in s[1:-1]:
        return s[1:-1]
    return s


def parse_qx_rewrite(line: str):
    """pattern url <type> [target]

    刻意不走 shlex：它把引号当语法，`"popTitle":".+?"` 会被拆成
    `"popTitle"` 和 `:".+?"` 两段，拼回来中间多个空格，正则就匹配不到真实响应了。
    这里按 ` url ` 做最小切分，target 原样保留。
    """
    m = re.match(r"^(\S+)\s+url\s+(\S+)(?:\s+(.*))?$", line, re.I)
    if m:
        pattern = strip_quotes(m.group(1))
        typ = m.group(2).lower()
        target = strip_wrap(m.group(3) or "")
    else:                                                      # 正则里带空格等罕见写法
        t = tokens(line)
        if len(t) < 3 or t[1].lower() != "url":
            return None
        pattern = strip_quotes(t[0])
        typ = t[2].lower()
        target = strip_wrap(" ".join(t[3:])) if len(t) > 3 else ""
    if typ not in QX_URL_TYPES:
        return ("bad-type", line, f"未知重写类型 {typ}")
    if typ in NEED_TARGET and not target:
        return ("bad-target", line, f"{typ} 缺少目标体")
    return (pattern, typ, target)


def parse_surge_urlrewrite(line: str):
    """pattern - <action> [target]   （Surge/Loon 的 [URL Rewrite]）"""
    t = tokens(line)
    if len(t) < 3 or t[1] != "-":
        return None
    pattern, action = strip_quotes(t[0]), t[2].lower()
    rest = strip_quotes(" ".join(t[3:]))
    action_map = {
        "reject": "reject", "reject-dict": "reject-dict", "reject-array": "reject-array",
        "reject-img": "reject-img", "reject-200": "reject-200", "reject-tinygif": "reject-img",
        "302": "302", "307": "307", "header": "response-header",
    }
    typ = action_map.get(action)
    if not typ:
        return ("unsupported", line, f"URL Rewrite 动作 {action} 无 QuanX 等价写法")
    if typ in NEED_TARGET and not rest:
        return ("bad-target", line, f"{typ} 缺少目标体")
    return (pattern, typ, rest)


def parse_surge_script(line: str):
    """Name = type=http-response, pattern=P, requires-body=1, script-path=S"""
    if "=" not in line:
        return None
    _, _, rhs = line.partition("=")
    params = {}
    for chunk in re.split(r",\s*(?=[A-Za-z\-]+\s*=)", rhs.strip()):
        if "=" not in chunk:
            continue
        k, v = chunk.split("=", 1)
        params[k.strip().lower()] = strip_quotes(v.strip())
    pattern = params.get("pattern", "")
    script = params.get("script-path", "")
    typ = params.get("type", "").lower()
    body = params.get("requires-body", "0").lower() in ("1", "true")
    if not pattern or not script:
        return None
    mapping = {
        ("http-request", False): "script-request-header",
        ("http-request", True): "script-request-body",
        ("http-response", False): "script-response-header",
        ("http-response", True): "script-response-body",
    }
    out_type = mapping.get((typ, body))
    if not out_type:
        return ("unsupported", line, f"脚本类型 {typ} 无法映射")
    return (pattern, out_type, script)


def normalize_filter(line: str):
    """把上游的 filter 行归一成 QuanX 认的写法；认不出返回 None"""
    parts = [x.strip() for x in line.split(",")]
    if len(parts) < 3:
        return None
    typ, value = qx_type(parts[0], parts[1])
    if not typ:
        return None
    if typ in ("ip-cidr", "ip-cidr6") and "/" not in value:
        value = value + ("/128" if typ == "ip-cidr6" else "/32")
    if typ == "ip-cidr6":
        # QuanX 的 filter_remote 不认 ip-cidr6，整份会被判 Invalid Line，直接丢掉
        return None
    if typ in ("host", "host-suffix"):
        # 域名类里混进来的通配符/残缺值：改写或丢弃，别让 QuanX 收到怪值
        v = value.strip()
        if "*" in v:
            typ, value = qx_type("host-wildcard", v)
            if not typ or typ != "host-keyword":
                return None
        elif v.startswith(("-", ".")) or not v:
            return None
    parts[0], parts[1] = typ, value
    return ", ".join(parts)


def convert_rule(line: str):
    """Surge [Rule] -> QuanX [filter_local]"""
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 3:
        return None
    rtype = parts[0].upper()
    if rtype not in RULE_TYPE_MAP:
        return ("unsupported", line, f"规则类型 {rtype} 无 QuanX 等价写法")
    policy = POLICY_MAP.get(parts[-1].upper())
    if not policy:
        return ("unsupported", line, "非 reject 类策略，涉及分流，不合并")
    target = parts[1]
    extra = "no-resolve" if any(p.lower() == "no-resolve" for p in parts[2:-1]) else ""
    qx = ", ".join(x for x in (RULE_TYPE_MAP[rtype], target, policy, extra) if x)
    return qx


def parse_resource(text: str, tag: str) -> Parsed:
    p = Parsed()
    section = None
    in_block_comment = False
    code_mode = False          # 内嵌在 .js 里的配置块读完后，后面的 JS 代码不再统计
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.replace("\ufeff", "").replace("\u200b", "").strip()
        if code_mode:
            continue
        if in_block_comment:
            # 注释块结尾；若注释块本身没闭合，遇到段落头/规则行也强制退出，避免整份文件被吞掉
            if "*/" in line:
                in_block_comment = False
                continue
            if not (line.startswith("[") or re.search(r"\surl\s", line)
                    or line.lower().startswith("hostname")):
                continue
            in_block_comment = False
        if not line:
            continue
        if line.startswith("/*"):
            in_block_comment = "*/" not in line
            continue
        if re.match(r"^\s*(?:!?function|var\s|let\s|const\s|import\s|export\s|if\s*\(|for\s*\(|"
                    r"while\s*\(|return\b|async\s|\(function|\$\.|class\s)", line):
            code_mode = True   # 进入脚本正文，停止解析
            continue
        if line.startswith("#!"):
            k, _, v = line[2:].partition("=")
            p.meta[k.strip().lower()] = v.strip()
            continue
        if line[0] in "#;/" or line.startswith("//"):
            continue
        m = re.fullmatch(r"\[([^\]]+)\]", line)
        if m:
            name = m.group(1).strip().lower()
            section = SECTION_ALIASES.get(name, "unsupported")
            if section == "unsupported":
                p.unsupported[f"[{m.group(1).strip()}]"] = p.unsupported.get(f"[{m.group(1).strip()}]", 0)
            continue

        # hostname 行（裸格式 / [mitm] 段内）
        mh = re.match(r"^hostname\s*=\s*(.+)$", line, re.I)
        if mh and section in (None, "mitm"):
            for h in mh.group(1).replace("%APPEND%", "").replace("%INSERT%", "").split(","):
                h = h.strip()
                if h:
                    p.hosts.append((h, tag))
            section = "mitm"
            continue

        if section == "unsupported":
            p.unsupported["其他段落"] = p.unsupported.get("其他段落", 0) + 1
            continue

        if section == "url_rewrite":
            r = parse_surge_urlrewrite(line)
        elif section == "script":
            r = parse_surge_script(line)
        elif section == "rule":
            r = convert_rule(line)
            if isinstance(r, str):
                p.filters.append((r, tag))
                continue
        elif section == "filter_local":
            r = None
            if FILTER_RE.match(line):
                q = normalize_filter(line)
                if q:
                    p.filters.append((q, tag))
                else:
                    k = "filter 类型无法转换"
                    p.unsupported[k] = p.unsupported.get(k, 0) + 1
                continue
            p.unsupported["filter 其他写法"] = p.unsupported.get("filter 其他写法", 0) + 1
            continue
        elif section == "task_local":
            p.unsupported["[task_local]（需手工维护）"] = p.unsupported.get("[task_local]（需手工维护）", 0) + 1
            continue
        else:  # rewrite_local 或裸规则
            if FILTER_RE.match(line):
                q = normalize_filter(line)
                if q:
                    p.filters.append((q, tag))     # 裸格式里的过滤规则
                continue
            r = parse_qx_rewrite(line)
            if r is None:
                n = p.unsupported.get("无法识别行", 0) + 1
                p.unsupported["无法识别行"] = n
                if n <= 3:
                    p.dropped.append((line, "无法识别的规则行（样本）"))
                continue

        if isinstance(r, tuple) and len(r) == 3 and r[0] in ("bad-type", "bad-target", "unsupported"):
            p.dropped.append((r[1], r[2]))
        elif isinstance(r, tuple) and len(r) == 3:
            p.rewrites.append((*r, tag))
    return p


# --------------------------------------------------------------------------- #
# hostname 自动推导（仅对无歧义的纯字面量主机名）
# --------------------------------------------------------------------------- #
LITERAL_HOST = re.compile(r"^\^?https?:(?:\\/\\/|//)([A-Za-z0-9][A-Za-z0-9\-.]*[A-Za-z0-9])(?:[:\\/]|$)")


def derive_host(pattern: str) -> str | None:
    m = LITERAL_HOST.match(pattern)
    if not m:
        return None
    host = m.group(1).replace("\\.", ".")
    if any(c in host for c in "()[]{}|+?*$^"):
        return None
    if host.count(".") < 1:
        return None
    return host


def load_excludes(path: Path) -> list:
    """local/exclude.txt：每行一个正则，命中的规则不进入合并结果"""
    pats = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            t = line.strip()
            if not t or t.startswith("#"):
                continue
            try:
                pats.append(re.compile(t))
            except re.error:
                pats.append(re.compile(re.escape(t)))
    return pats


# 已有独立专项的 App：规则只在专项清单里出现，别处的同 App 规则一律不进合并结果。
# 瑞幸走 data/special/luckin（lists/luckin.list + dist/luckin.snippet），
# 上游 fmz200 / zirawell / yfamilys 里散落的同接口规则会被这里挡掉；
# 挡掉之后由本文件末尾的「本地专项回灌」把专项版本补进 merged.snippet。
DEDICATED_EXCLUDES = [re.compile(r"lkcoffee|luckincoffeecdn", re.I)]


def is_excluded(pats, text: str) -> bool:
    r"""同时匹配原样与去掉反斜杠转义的版本，这样写 soulapp\.cn 也能命中 ssp\.soulapp\.cn"""
    flat = text.replace("\\", "")
    return any(p.search(text) or p.search(flat) for p in pats)


def host_covers(host_set: set[str], host: str) -> bool:
    if host in host_set:
        return True
    labels = host.split(".")
    for i in range(1, len(labels) - 1):
        if "*." + ".".join(labels[i:]) in host_set:
            return True
    return False


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description="合并 QuanX 重写资源")
    ap.add_argument("--offline", action="store_true", help="只用本地缓存，不发网络请求")
    ap.add_argument("--no-derive", action="store_true", help="不自动推导 hostname")
    ap.add_argument("--sources", default=str(SOURCES_FILE))
    ap.add_argument("--keep-comments", action="store_true", help="在合并文件中保留来源注释（体积更大）")
    ap.add_argument("--max-failures", type=int, default=3,
                    help="允许失败的源数量上限，超过则整体放弃、不覆盖已有产物（默认 3）")
    args = ap.parse_args()

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)

    sources = parse_sources(Path(args.sources))
    excludes = load_excludes(LOCAL_DIR / "exclude.txt") + DEDICATED_EXCLUDES
    print(f"清单源 {len(sources)} 条，开始抓取…")

    stats, seen_rw, seen_filter, seen_host = [], {}, {}, {}
    rewrites, filters, hosts, derived = [], [], [], []
    drop_all = []

    for i, src in enumerate(sources, 1):
        body, status, detail = fetch_source(src, args.offline)
        row = {"idx": i, "tag": src.tag, "url": src.url, "status": status, "detail": detail,
               "rewrite": 0, "filter": 0, "host": 0, "dup": 0}
        print(f"  [{i:02d}/{len(sources)}] {status:7s} {src.tag}  {detail}")
        if body:
            parsed = parse_resource(body, src.tag)
            for pattern, typ, target, tag in parsed.rewrites:
                if is_excluded(excludes, pattern):
                    row["dup"] += 0
                    drop_all.append((src.tag, pattern, "命中排除规则（local/exclude.txt 或专项独占），已排除"))
                    continue
                key = (pattern, typ, target)
                if key in seen_rw:
                    row["dup"] += 1
                    continue
                seen_rw[key] = tag
                rewrites.append((pattern, typ, target, tag))
                row["rewrite"] += 1
            for line, tag in parsed.filters:
                if is_excluded(excludes, line):
                    drop_all.append((src.tag, line, "命中排除规则（local/exclude.txt 或专项独占），已排除"))
                    continue
                key = re.sub(r"\s+", " ", line.lower())
                if key in seen_filter:
                    row["dup"] += 1
                    continue
                seen_filter[key] = tag
                filters.append((line, tag))
                row["filter"] += 1
            for h, tag in parsed.hosts:
                if not HOSTNAME_OK.match(h) or h.startswith(("-", ".")) or h.endswith("."):
                    parsed.dropped.append((f"hostname: {h}", "主机名格式非法，已丢弃"))
                    continue
                if h in seen_host:
                    continue
                seen_host[h] = tag
                hosts.append((h, tag))
                row["host"] += 1
            row["unsupported"] = parsed.unsupported
            for line, reason in parsed.dropped:
                drop_all.append((src.tag, line, reason))
            row["meta_name"] = parsed.meta.get("name", "")
            if status == "ok":
                row["status"] = "ok"
        stats.append(row)

    failed = [s for s in stats if s["status"] == "failed"]
    if not args.offline and len(failed) > args.max_failures:
        print(f"\n❌ {len(failed)} 个源抓取失败，超过上限 {args.max_failures}，"
              f"本次不覆盖 dist/（避免规则被误删）。详情：", file=sys.stderr)
        for s in failed:
            print(f"   - {s['tag']}: {s['detail']}", file=sys.stderr)
        return 2

    # 本地手工补充（最后并入，优先级最高）
    override_file = LOCAL_DIR / "overrides.snippet"
    overrides_added = 0
    if override_file.exists():
        parsed = parse_resource(override_file.read_text(encoding="utf-8"), "手工补充")
        for pattern, typ, target, tg in parsed.rewrites:
            if (pattern, typ, target) not in seen_rw:
                seen_rw[(pattern, typ, target)] = tg
                rewrites.append((pattern, typ, target, tg))
                overrides_added += 1
        for line, tg in parsed.filters:
            key = re.sub(r"\s+", " ", line.lower())
            if key not in seen_filter:
                seen_filter[key] = tg
                filters.append((line, tg))
                overrides_added += 1
        for h, tg in parsed.hosts:
            if h not in seen_host and HOSTNAME_OK.match(h):
                seen_host[h] = tg
                hosts.append((h, tg))
                overrides_added += 1

    # hostname 推导
    if not args.no_derive:
        host_set = {h for h, _ in hosts}
        for pattern, typ, target, tag in rewrites:
            d = derive_host(pattern)
            if d and not host_covers(host_set, d):
                host_set.add(d)
                hosts.append((d, f"推导自 {tag}"))
                derived.append(d)

    # ---------- 本地专项回灌 ----------
    # 专项有自己的清单（lists/luckin.list + dist/luckin.snippet），但只订 merged.snippet
    # 的人不该漏掉它。上游散落的同 App 规则已被 DEDICATED_EXCLUDES 挡掉，
    # 这里补进去的正好是唯一一份，不会重复。
    INLINE_SPECIALS = [("dist/luckin.snippet", "qx-kit 瑞幸")]
    for rel, tag in INLINE_SPECIALS:
        fp = ROOT / rel
        if not fp.exists():
            print(f"  ! 本地专项缺失，跳过：{rel}")
            continue
        parsed = parse_resource(fp.read_text(encoding="utf-8"), tag)
        added = 0
        for pattern, typ, target, _t in parsed.rewrites:
            key = (pattern, typ, target)
            if key in seen_rw:
                continue
            seen_rw[key] = tag
            rewrites.append((pattern, typ, target, tag))
            added += 1
        print(f"  + 本地专项 {rel}：并入 {added} 条重写")

    # 冲突检测：同一 pattern 出现多种重写类型
    by_pat = {}
    for pattern, typ, target, tag in rewrites:
        by_pat.setdefault(pattern, set()).add(typ)
    conflicts = sorted((k, sorted(v)) for k, v in by_pat.items() if len(v) > 1)

    hosts.sort(key=lambda x: x[0].lower())
    filters.sort(key=lambda x: x[0].lower())

    total_ok = sum(1 for s in stats if s["status"] in ("ok", "cached", "local"))
    # 注意：模块头必须用 QuanX 的紧凑写法 `#!name=`，带空格的 `#!name = ` 会被
    # QuanX 当成 Surge 模块，进而自动开启「资源解析器」，把规则按 Surge 语法解析。
    header = [
        "#!name=合并重写合集",
        f"#!desc=由 {total_ok} 个上游源合并：{len(rewrites)} 条重写 / {len(hosts)} 个主机名 / "
        f"{len(filters)} 条过滤规则；生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "#!author=qx-kit merge_qx.py",
        f"#!date={NOW:%Y-%m-%d %H:%M:%S}",
        "# 请勿手工编辑（每次自动更新整体覆盖）：增删来源改 data/sources.list，"
        "裁剪规则改 local/exclude.txt，人工补规则写 local/overrides.snippet。",
        "",
    ]
    # 引用资源里的重写清单不能带 [rewrite_local] / [mitm] 段落头，
    # QuanX 会整份判 Invalid Line；hostname 必须放主配置。
    body_out = header
    for pattern, typ, target, tag in rewrites:
        if args.keep_comments:
            body_out.append(f"# {tag}")
        body_out.append(f"{pattern} url {typ}" + (f" {target}" if target else ""))
    (DIST_DIR / "merged.snippet").write_text("\n".join(body_out) + "\n", encoding="utf-8")

    # 银行去广告的 MITM 主机由 build_bank.py 先落到 data/hosts/bank-hosts.txt，
    # 这里并进同一份 hostname.txt，页面上只放一个「MITM 主机名」文件。
    known = {h for h, _ in hosts}
    # xiaomao 那份是分流拦截域名，不是需要 MITM 解密的主机，别塞进 hostname.txt
    MITM_SKIP = {"xiaomao-hosts"}
    for extra in sorted((DATA_DIR / "hosts").glob("*-hosts.txt")):
        if not extra.exists() or extra.stem in MITM_SKIP:
            continue
        for h in re.split(r"[,\s]+", extra.read_text(encoding="utf-8")):
            h = h.strip()
            if not h or h.startswith("#") or h.lower().startswith("hostname"):
                continue
            h = h.replace("hostname=", "").strip()
            # 上游写成 "hostname = xxx" 时，上面的 split 会把 "=" 单独拆成一个 token，
            # 它不含点也不含字母，混进 hostname 会让 QX 判非法行，直接丢掉
            if "=" in h:
                continue
            # 裸 * 会把全部域名都拉进 MITM（解密所有 HTTPS），绝不能进 hostname
            if h and h != "*" and h not in known:
                known.add(h)
                hosts.append((h, extra.stem.replace("-hosts", "")))
    hosts.sort(key=lambda x: x[0].lower())

    host_line = "hostname = " + ", ".join(h for h, _ in hosts)
    (DIST_DIR / "hostname.txt").write_text(
        "# 全部 MITM 主机名（合并重写 + 银行去广告）：粘到 QuanX 配置文件 [mitm] 段里，只需一次\n"
        + host_line + "\n", encoding="utf-8")

    # 过滤清单是纯规则表：只用 # 注释，别用 #! 元信息、也别带段落头
    f_out = [
        "# 合并过滤规则（自动生成）",
        f"# 共 {len(filters)} 条，来自上游模块的 [Rule] 段落，只保留 reject 类",
        f"# 生成时间 {NOW:%Y-%m-%d %H:%M:%S}",
        "# 说明：只合并 reject 类规则。涉及 proxy/direct 分流的规则会被跳过（见 report.md）。",
        "# 用法：作为 filter_remote 引用，因此不能写 [filter_local] 段头（QuanX 会整份判 Invalid Line）。",
        "",
    ] + [line for line, _ in filters] + [""]
    (DIST_DIR / "filters.snippet").write_text("\n".join(f_out), encoding="utf-8")

    # 整份粘贴用的完整配置：三段齐全，粘进 QuanX 配置文件直接生效（不是 remote 引用）
    full = [
        "#!name=qx-kit 完整配置",
        f"#!desc=重写 {len(rewrites)} 条 / 过滤 {len(filters)} 条 / 主机名 {len(hosts)} 个；"
        f"生成于 {NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "#!author=qx-kit merge_qx.py",
        f"#!date={NOW:%Y-%m-%d %H:%M:%S}",
        "# 用法：整段覆盖进「设置 → 配置文件 → 编辑」。这是完整配置，不能当 remote 资源引用。",
        "# 只想增量接入的话，改用 merged.snippet + filters.snippet 两个远程地址，别用这份。",
        "",
        "[rewrite_local]",
    ]
    for pattern, typ, target, tag in rewrites:
        full.append(f"{pattern} url {typ}" + (f" {target}" if target else ""))
    full += ["", "[filter_local]"]
    full += [line for line, _ in filters]
    full += ["", "[mitm]", host_line, ""]
    (DIST_DIR / "full.conf").write_text("\n".join(full) + "\n", encoding="utf-8")

    # 接入清单
    resources = [
        "# ============ Quantumult X 接入清单（复制到对应段落即可）============",
        "# 全自动链路：上游仓库 → GitHub Actions 定时合并 → dist/merged.snippet → QuanX 按 interval 拉取",
        "",
        "[rewrite_remote]",
        RAW + "dist/merged.snippet, "
        "tag=合并重写合集, update-interval=86400, opt-parser=false, enabled=true",
        "",
        "# 可选：过滤规则（只含 reject 类，需要拦 DNS 时再开）",
        "# [filter_remote]",
        "# " + RAW + "dist/filters.snippet, "
        "tag=合并过滤合集, update-interval=86400, enabled=true",
        "",
        "# 另需在 [general] 中打开证书解密：",
        "# [mitm] 段不用手填，merged.snippet 里已带 hostname 并会自动追加。",
        "",
        "# ============ 若想分源引用（不合并，各自独立更新）============",
        "# 见 dist/sources.normalized.list，整段贴进 [rewrite_remote] 即可。",
        "",
    ]
    (DIST_DIR / "resources.conf").write_text("\n".join(resources), encoding="utf-8")

    # 规范化分源清单
    norm = ["# 规范化后的原始清单（分源引用时使用）；未能自动合并的项在文件末尾单独标注", "", "[rewrite_remote]"]
    manual = []
    for s in sources:
        if not s.enabled:
            continue
        if s.inserted:
            manual.append(f"# {s.tag}: inserted-resource=true，内容已内联，无需引用")
            continue
        if s.local:
            manual.append(f"# {s.tag}: 本地文件 {s.url}，需放在 local/ 目录")
            continue
        opts = [f"tag={s.tag}"]
        if s.interval:
            opts.append(f"update-interval={s.interval}")
        opts.append(f"opt-parser={'true' if s.parser else 'false'}")
        opts.append("enabled=true")
        norm.append(", ".join([s.url] + opts))
    if manual:
        norm += ["", "# ---- 需要手工处理 ----"] + manual
    (DIST_DIR / "report" / "sources.normalized.list").write_text("\n".join(norm) + "\n", encoding="utf-8")

    # 报告

    md = [
        "# 合并报告", "",
        f"生成时间：{NOW:%Y-%m-%d %H:%M} (UTC+8)",
        "",
        f"- 重写规则 **{len(rewrites)}** 条",
        f"- 主机名 **{len(hosts)}** 个（其中自动推导 {len(derived)} 个）",
        f"- 过滤规则 **{len(filters)}** 条",
        f"- 丢弃/跳过 **{len(drop_all)}** 条",
        f"- 同 pattern 多类型冲突 **{len(conflicts)}** 组（QuanX 按命中顺序生效，一般无需处理）",
        f"- 本地手工补充 **{overrides_added}** 条",
        "",
        "## 各源状态", "",
        "| # | 来源 | 状态 | 重写 | 过滤 | 主机名 | 重复 | 说明 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    icon = {"ok": "✅ 成功", "cached": "🟡 缓存", "failed": "❌ 失败", "local": "📁 本地",
            "skipped": "⏭ 跳过", "pending": "⚠️ 待补文件"}
    for s in stats:
        md.append(
            f'| {s["idx"]} | {s["tag"]} | {icon.get(s["status"], s["status"])} | '
            f'{s["rewrite"]} | {s["filter"]} | {s["host"]} | {s["dup"]} | {s["detail"]} |'
        )
    bad = [s for s in stats if s["status"] == "failed"]
    if bad:
        md += ["", "## 抓取失败（已回退缓存或跳过）", ""]
        md += [f'- `{s["tag"]}`：{s["detail"]}\n  {s["url"]}' for s in bad]
    unsup = [(s["tag"], s.get("unsupported") or {}) for s in stats]
    unsup = [(t, u) for t, u in unsup if u]
    if unsup:
        md += ["", "## 未合并的构造（QuanX 无等价写法）", ""]
        for t, u in unsup:
            md.append(f"- **{t}**：" + "、".join(f"{k} × {v}" for k, v in u.items()))
    if conflicts:
        md += ["", "## 冲突（同 pattern 多种类型，前 20 组）", ""]
        for k, v in conflicts[:20]:
            md.append(f"- `{k}` → {' / '.join(v)}")
    if drop_all:
        md += ["", "## 丢弃明细（前 40 条）", ""]
        for t, l, r in drop_all[:40]:
            md.append(f"- `{t}` — {r}\n  `{l[:160]}`")
    (DIST_DIR / "report" / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"\n合并完成：{len(rewrites)} 条重写 / {len(hosts)} 个主机名 / {len(filters)} 条过滤 / 丢弃 {len(drop_all)}")
    print(f"输出目录：{DIST_DIR}")
    if not rewrites:
        print("⚠️ 没有合并到任何规则，检查网络与 sources.list", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
