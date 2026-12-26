#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""银行类 App 的 Quantumult X 规则：自动拉取上游、扫描、合并、出产物。

用法：
    python3 scripts/build_bank.py            # 正常：拉取/更新上游后生成
    python3 scripts/build_bank.py --offline  # 不联网，直接用 cache/bank-repos 里的副本

只依赖标准库 + git。
"""

from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ("dist/index", "dist/report", "data/hosts"):
    os.makedirs(os.path.join(ROOT, _d), exist_ok=True)
CFG_PATH = os.path.join(ROOT, "data", "special", "bank", "sources.json")
BANKS_PATH = os.path.join(ROOT, "data", "special", "bank", "banks.json")

CST = timezone(timedelta(hours=8))
SKIP_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp", ".woff", ".ttf", ".mp4", ".zip", ".pdf")


# ---------------------------------------------------------------- 基础工具
def log(msg: str) -> None:
    print(msg, flush=True)


def run(cmd, cwd=None, check=False):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} 失败：{p.stdout.strip()[:400]}")
    return p


def norm(rule: str) -> str:
    return re.sub(r"\s+", " ", rule.strip())


def host_of(rule: str):
    """从规则里取出主机名；带正则分组的返回 None。"""
    p = rule.replace("\\", "").lstrip("^")
    m = re.match(r"^https\?://([^/:]+)", p)
    if not m:
        m = re.match(r"^(?:host|host-suffix|host-keyword|domain|domain-suffix)\s*,\s*([a-z0-9.\-]+)", p, re.I)
        if not m:
            return None
    h = m.group(1).lower()
    if re.search(r"[\(\)\[\]\|\*\?\+]", h):
        return None
    return h if re.match(r"^[a-z0-9.\-]+\.[a-z]{2,}$", h) else None


def is_domain_rule(rule: str) -> bool:
    return bool(re.match(r"^(host|host-suffix|host-keyword|ip-cidr|ip6-cidr|domain|domain-suffix)\s*,", rule, re.I))


def rule_kind(rule: str) -> str:
    if "script-" in rule:
        return "脚本改写"
    if "echo-response" in rule:
        return "构造响应"
    if "response-body" in rule:
        return "响应体替换"
    for pat, name in ((r"reject-img$", "reject-img"), (r"reject-200$", "reject-200"),
                      (r"reject-dict$", "reject-dict"), (r"reject$", "reject")):
        if re.search(pat, rule, re.I):
            return name
    return "其他"


# ---------------------------------------------------------------- 上游同步
def sync_repo(entry, cache_dir, offline=False):
    name = entry["name"]
    slug = name.replace("/", "__")
    path = os.path.join(cache_dir, slug)
    url = entry["url"]
    sparse = entry.get("sparse") or []

    if offline and os.path.isdir(path):
        return path, "offline"

    if os.path.isdir(os.path.join(path, ".git")):
        p = run(["git", "-C", path, "fetch", "--depth", "1", "origin"], cwd=path)
        if p.returncode == 0:
            p2 = run(["git", "-C", path, "reset", "--hard", "FETCH_HEAD"], cwd=path)
            if p2.returncode == 0:
                return path, "updated"
        return path, "stale"           # 拉取失败就用上次的副本

    os.makedirs(cache_dir, exist_ok=True)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)

    if sparse:
        p = run(["git", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout", url, path])
        if p.returncode != 0:
            return None, "clone-failed"
        run(["git", "-C", path, "sparse-checkout", "init", "--cone"], cwd=path)
        p = run(["git", "-C", path, "sparse-checkout", "set", *sparse], cwd=path)
        run(["git", "-C", path, "checkout"], cwd=path)
    else:
        p = run(["git", "clone", "--depth", "1", url, path])
        if p.returncode != 0:
            return None, "clone-failed"
    return path, "cloned"


# ---------------------------------------------------------------- 解析
def parse_snippet(path):
    meta, rew, flt, hosts = {}, [], [], []
    try:
        lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    except OSError:
        return meta, rew, flt, hosts
    for ln in lines:
        s = ln.strip()
        if s.startswith("#!"):
            k, _, v = s[2:].partition("=")
            meta[k.strip()] = v.strip()
            continue
        if not s or s.startswith("#") or s.startswith(";"):
            continue
        if s.lower().startswith("hostname"):
            hosts += [h.strip().lower() for h in s.split("=", 1)[1].split(",") if h.strip()]
            continue
        if is_domain_rule(s):
            flt.append(s)
        elif re.match(r"^\^?https?\??:", s):
            rew.append(s)
    return meta, rew, flt, hosts


def parse_fmz_sections(path):
    secs, cur = [], None
    try:
        lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    except OSError:
        return secs
    for ln in lines:
        t = ln.strip()
        if t.startswith("# >"):
            cur = {"title": t[3:].strip(), "lines": []}
            secs.append(cur)
        elif cur is not None:
            cur["lines"].append(ln)
    return secs


# ---------------------------------------------------------------- 主流程
class Builder:
    def __init__(self, cfg, banks_cfg):
        self.cfg = cfg
        self.banks = banks_cfg["banks"]
        self.app_fix = banks_cfg.get("app_name_fix", {})
        self.hints = banks_cfg.get("app_bank_hint", {})
        self.risky = banks_cfg.get("risky_rules", [])
        self.drop_hosts = banks_cfg.get("drop_hosts", [])
        self.dom = sorted([(d, b) for b, ds in self.banks.items() for d in ds], key=lambda x: -len(x[0]))
        self.records = []          # 规则
        self.domains = []          # 域名分流
        self.stats = collections.Counter()
        self.repo_stat = {}

    def match_bank(self, host):
        if not host:
            return None
        h = host.lower()
        for d, b in self.dom:
            if h == d or h.endswith("." + d):
                return b
        return None

    def majority_bank(self, hosts):
        c = collections.Counter(b for b in (self.match_bank(h) for h in hosts) if b)
        return c.most_common(1)[0][0] if c else None

    def bank_by_name(self, text):
        """主机认不出来时，用 App / 段落名字兜底归类。"""
        if not text:
            return None
        hits = [(len(k), b) for k, b in self.hints.items() if k.lower() in text.lower()]
        if hits:
            return sorted(hits)[-1][1]
        # 最后一道：名字里出现的域名别名
        for d, b in self.dom:
            if d.split(".")[0] in text.lower() and len(d.split(".")[0]) > 3:
                return b
        return None

    def resolve_bank(self, hosts, name):
        return self.majority_bank(hosts) or self.bank_by_name(name)

    def add(self, bank, app, rule, source, kind=None):
        rule = norm(rule)
        if not rule:
            return
        plain = rule.replace("\\", "")
        if any(d in plain.lower() for d in self.drop_hosts):
            self.stats["跳过-跨App规则"] += 1
            return
        status = "默认关闭" if any(k in rule for k in self.risky) else "启用"
        self.records.append({
            "bank": bank, "app": app, "rule": rule,
            "kind": kind or ("域名拦截" if is_domain_rule(rule) else rule_kind(rule)),
            "status": status, "host": host_of(rule) or "", "source": source,
        })

    # ---- 各解析器
    def collect_app_snippets(self, repo, path):
        files = []
        for pat in self.cfg["_include_by_repo"][repo]:
            files += glob.glob(os.path.join(path, pat))
        n = 0
        for f in sorted(set(files)):
            meta, rew, flt, hosts = parse_snippet(f)
            probe = [host_of(r) for r in rew + flt] + hosts
            app = (meta.get("!name") or os.path.basename(os.path.dirname(os.path.dirname(f)))).split(" - ")[0].strip()
            bank = self.resolve_bank([h for h in probe if h], app + " " + f)
            if not bank:
                continue
            for r in rew:
                self.add(bank, app, r, repo)
                n += 1
            for r in flt:
                self.add(bank, app, r, repo, "域名拦截")
                n += 1
        return n

    def collect_fmz(self, repo, path):
        n = 0
        for pat in self.cfg["_include_by_repo"][repo]:
            for f in glob.glob(os.path.join(path, pat)):
                for sec in parse_fmz_sections(f):
                    probe = [host_of(x.strip()) for x in sec["lines"] if x.strip() and not x.strip().startswith("#")]
                    hosts = []
                    for x in sec["lines"]:
                        s = x.strip()
                        if s.startswith("# hostname"):
                            hosts += [h.strip() for h in s.split("=", 1)[1].split(",") if h.strip()]
                    app = self.app_fix.get(sec["title"], sec["title"])
                    bank = self.resolve_bank([h for h in probe + hosts if h], sec["title"])
                    if not bank:
                        continue
                    for x in sec["lines"]:
                        s = x.strip()
                        if not s or s.startswith("#") or s.startswith(";"):
                            continue
                        self.add(bank, app, s, repo)
                        n += 1
        return n

    def collect_domain_list(self, repo, path, policy="direct", dir_banks=None):
        n = 0
        for pat in self.cfg["_include_by_repo"][repo]:
            for f in glob.glob(os.path.join(path, pat)):
                low = f.lower()
                auto = "reject" if any(k in low for k in ("ad", "black", "reject")) else "direct"
                pol = auto if policy == "auto" else policy
                fixed = None
                if dir_banks:
                    fixed = dir_banks.get(os.path.basename(os.path.dirname(f)))
                    if not fixed:
                        continue
                for ln in open(f, encoding="utf-8", errors="ignore"):
                    s = ln.strip()
                    if not s or s.startswith("#"):
                        continue
                    m = re.match(r"^(HOST-SUFFIX|HOST|DOMAIN-SUFFIX|DOMAIN|host-suffix|host|domain-suffix|domain)\s*,\s*([a-z0-9.\-]+)",
                                 s, re.I)
                    if not m:
                        continue
                    bank = fixed or self.match_bank(m.group(2))
                    if not bank:
                        continue
                    self.domains.append({"bank": bank, "rule": f"{m.group(1).lower()}, {m.group(2).lower()}, {pol}",
                                         "domain": m.group(2).lower(), "policy": pol, "source": repo})
                    n += 1
        return n

    def collect_rule_lines(self, repo, path):
        n = 0
        for pat in self.cfg["_include_by_repo"][repo]:
            for f in glob.glob(os.path.join(path, pat)):
                for ln in open(f, encoding="utf-8", errors="ignore"):
                    s = ln.strip()
                    if not s or s.startswith("#") or s.startswith(";") or len(s) > 300:
                        continue
                    h = host_of(s)
                    bank = self.match_bank(h)
                    if not bank:
                        continue
                    self.add(bank, "通用补充（其他仓库命中）", s, repo)
                    n += 1
        return n

    # ---- 构建
    def build(self):
        cache_dir = os.path.join(ROOT, self.cfg.get("cache_dir", "cache/bank-repos"))
        self.cfg["_include_by_repo"] = collections.defaultdict(list)
        for s in self.cfg["sources"]:
            self.cfg["_include_by_repo"][s["name"]] += s["include"]

        for s in self.cfg["sources"]:
            repo, name = s["name"], s["name"]
            path, state = sync_repo(s, cache_dir, offline=self.offline)
            if not path:
                log(f"  ✗ {repo} 拉取失败，跳过")
                self.repo_stat[name] = {"state": state, "added": 0}
                continue
            kind = s["kind"]
            if kind == "app_snippet":
                n = self.collect_app_snippets(repo, path)
            elif kind == "fmz_section":
                n = self.collect_fmz(repo, path)
            elif kind == "domain_list":
                n = self.collect_domain_list(repo, path, s.get("policy", "direct"), s.get("dir_banks"))
            elif kind == "rule_lines":
                n = self.collect_rule_lines(repo, path)
            else:
                n = 0
            self.repo_stat[name] = {"state": state, "added": n}
            log(f"  ✓ {repo:38s} {state:8s} 命中 {n}")

        # 去重
        seen, uniq = set(), []
        for r in self.records:
            k = (r["bank"], r["rule"].replace("\\", ""))
            if k in seen:
                continue
            seen.add(k)
            uniq.append(r)
        self.records = uniq

        seen_d, doms = set(), []
        for d in self.domains:
            if d["domain"] in seen_d:
                continue
            seen_d.add(d["domain"])
            doms.append(d)
        # 拦截优先于直连：同一域名两种策略都有时，保留直连（更安全）
        bydom = {}
        for d in doms:
            old = bydom.get(d["domain"])
            if old and old["policy"] == "direct":
                continue
            bydom[d["domain"]] = d
        self.domains = list(bydom.values())

    # ---- 输出
    def emit(self):
        out = self.cfg["outputs"]
        for k in ("snippet", "filter", "direct", "csv", "report_md"):
            os.makedirs(os.path.dirname(os.path.join(ROOT, out[k])), exist_ok=True)

        bank_rules = collections.Counter(r["bank"] for r in self.records)
        order = sorted(bank_rules, key=lambda b: (-bank_rules[b], b))
        apps = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in self.records:
            apps[r["bank"]][r["app"]].append(r)

        now = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
        self.repo_slug = os.environ.get("GITHUB_REPOSITORY") or self.cfg.get("repo_slug", "wangba2023/qx-kit")

        # 1. snippet
        head = f"""#!name=银行 App 去广告合辑
#!desc=自动构建：从 GitHub 上游仓库抓取银行类 App 的重写规则（开屏/横幅/弹窗/信息流广告）
#!author=qx-kit 自动生成
#!homepage=https://github.com/{self.repo_slug}
#############################################
# 用法：贴进 QuanX 配置文件 [rewrite_local]，[mitm] 的 hostname 必须一起加上。
# 只拦截广告接口，不含签到 / Cookie 抓取类脚本。
# 风险：会解密银行 App 的 HTTPS 流量，只在自己设备使用。
#############################################
"""
        body, mitm = [], []
        for b in order:
            body.append("")
            body.append(f"# ==================== {b} ====================")
            app_items = sorted(apps[b].items(), key=lambda kv: (-len(kv[1]), kv[0]))
            for app, rows in app_items:
                rew = [r for r in rows if not is_domain_rule(r["rule"])]
                if not rew:
                    continue
                body.append(f"# -- {app} --")
                for r in rew:
                    if r["status"] == "启用":
                        body.append(r["rule"])
                        h = r["host"]
                        if h:
                            mitm.append(h)
                    else:
                        body.append(f"# {r['rule']}   # 【默认关闭】上游提示会影响正常使用")
        local_snip = os.path.join(ROOT, self.cfg["local"]["snippet"])
        if os.path.exists(local_snip):
            extra = [l for l in open(local_snip, encoding="utf-8").read().splitlines()]
            if [l for l in extra if l.strip() and not l.strip().startswith("#")]:
                body += ["", "# ==================== 本地补充（bank/local.snippet） ===================="] + extra

        # 补上源里声明过的银行主机名（正则带分组时靠它兜底）
        for s in self.cfg["sources"]:
            if s["kind"] != "app_snippet":
                continue
            path = os.path.join(ROOT, self.cfg.get("cache_dir", "cache/bank-repos"), s["name"].replace("/", "__"))
            for pat in self.cfg["_include_by_repo"][s["name"]]:
                for f in glob.glob(os.path.join(path, pat)):
                    for h in parse_snippet(f)[3]:
                        if self.match_bank(h):
                            mitm.append(h)
        mitm = [h for h in sorted(set(mitm)) if h and not any(o != h and o.startswith(h + ".") for o in mitm)]
        open(os.path.join(ROOT, out["snippet"]), "w", encoding="utf-8").write(
            head + "\n".join(body) + "\n")
        # MITM 主机名单独出文件：引用资源里不能出现 [mitm]/hostname
        os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
        open(os.path.join(ROOT, "data/hosts/bank-hosts.txt"), "w", encoding="utf-8").write(
            "# 银行去广告的 MITM 主机名（构建中间产物，由 merge_qx.py 并进 dist/hostname.txt）\n"
            "hostname = " + ", ".join(mitm) + "\n")

        # 2. filter
        f_lines = ["# 银行 App 的广告 / SDK 上报域名拦截（host 类规则）",
                   "# 自动生成，勿手改 ｜ 用法：[filter_local] 粘贴，或 filter_remote 引用", ""]
        seen = set()
        for b in order:
            rows = [r for r in self.records if r["bank"] == b and is_domain_rule(r["rule"])]
            if not rows:
                continue
            f_lines.append(f"# ---- {b} ----")
            for r in rows:
                if r["rule"] in seen:
                    continue
                seen.add(r["rule"])
                f_lines.append(r["rule"] if r["status"] == "启用" else f"# {r['rule']}   # 上游停用")
            f_lines.append("")
        open(os.path.join(ROOT, out["filter"]), "w", encoding="utf-8").write("\n".join(f_lines).rstrip() + "\n")

        # 3. direct
        d_lines = ["# 银行 App 直连分流（走 direct，不经代理）",
                   "# 自动生成，勿手改 ｜ 用法：filter_remote 引用，或贴在 [filter_local] 最前面", ""]
        direct_rows = [d for d in self.domains if d["policy"] == "direct"]
        direct_rows.sort(key=lambda d: (d["bank"], d["domain"]))
        cur = None
        for d in direct_rows:
            if d["bank"] != cur:
                cur = d["bank"]
                d_lines.append(f"# ---- {cur} ----")
            d_lines.append(f"{d['rule']}   # {d['source'].split('/')[0]}")
        local_direct = os.path.join(ROOT, self.cfg["local"]["direct"])
        if os.path.exists(local_direct):
            extra = [l.rstrip() for l in open(local_direct, encoding="utf-8") if l.strip() and not l.startswith("#")]
            if extra:
                d_lines += ["", "# ---- 本地补充（data/special/bank/extra-direct.list） ----"] + extra
        open(os.path.join(ROOT, out["direct"]), "w", encoding="utf-8").write("\n".join(d_lines).rstrip() + "\n")

        # 4. csv
        with open(os.path.join(ROOT, out["csv"]), "w", encoding="utf-8-sig", newline="") as fp:
            w = csv.writer(fp)
            w.writerow(["银行", "App", "规则类型", "状态", "规则内容", "主机", "来源仓库"])
            for b in order:
                for r in [x for x in self.records if x["bank"] == b]:
                    w.writerow([r["bank"], r["app"], r["kind"], r["status"], r["rule"], r["host"], r["source"]])
            for d in direct_rows:
                w.writerow([d["bank"], "（域名清单）", "直连分流", "启用", d["rule"], d["domain"], d["source"]])

        # 5. report
        per_bank = [(b, bank_rules[b], len(apps[b])) for b in order]
        data = {
            "built_at": now,
            "banks": len(order),
            "apps": sum(len({r["app"] for r in self.records if r["bank"] == b and not r["app"].startswith("通用")}) for b in order),
            "rules": len(self.records),
            "enabled": sum(1 for r in self.records if r["status"] == "启用"),
            "disabled": sum(1 for r in self.records if r["status"] == "默认关闭"),
            "domain_rules": sum(1 for r in self.records if is_domain_rule(r["rule"])),
            "mitm": len(mitm),
            "direct": len(direct_rows),
            "repos": self.repo_stat,
            "per_bank": per_bank,
        }
        md = [f"# 银行 App 规则自动构建报告", "",
              f"- 构建时间：{now}",
              f"- 机构：{data['banks']} ｜ App：{data['apps']} ｜ 规则：{data['rules']}（启用 {data['enabled']}，默认关闭 {data['disabled']}）",
              f"- 域名拦截：{data['domain_rules']} 条 ｜ MITM 主机：{data['mitm']} 个 ｜ 直连域名：{data['direct']} 条", "",
              "## 上游同步", "", "| 仓库 | 状态 | 命中条目 |", "| --- | --- | --- |"]
        for name, st in self.repo_stat.items():
            md.append(f"| {name} | {st['state']} | {st['added']} |")
        md += ["", "## 覆盖明细", "", "| 机构 | App 数 | 规则数 |", "| --- | --- | --- |"]
        for b, n, a in per_bank:
            md.append(f"| {b} | {a} | {n} |")
        md += ["", "## 产物", "",
               "| 文件 | 内容 |", "| --- | --- |",
               f"| `{out['snippet']}` | 重写规则 + MITM 主机名 |",
               f"| `{out['filter']}` | 域名拦截（host 类） |",
               f"| `{out['direct']}` | 直连分流域名 |",
               f"| `{out['csv']}` | 逐条明细（含来源仓库） |", "",
               "> 本文件由 `scripts/build_bank.py` 自动生成，不要手改；要加规则请写 `data/special/bank/local.snippet` 或 `data/special/bank/extra-direct.list`。"]
        open(os.path.join(ROOT, out["report_md"]), "w", encoding="utf-8").write("\n".join(md) + "\n")

        log("")
        log(f"产物：{data['banks']} 机构 / {data['apps']} App / {data['rules']} 条规则 / "
            f"{data['mitm']} 主机 / {data['direct']} 直连")
        for k in ("snippet", "filter", "direct", "csv", "report_md"):
            log(f"  - {out[k]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="不联网，直接用缓存副本")
    args = ap.parse_args()

    cfg = json.load(open(CFG_PATH, encoding="utf-8"))
    banks_cfg = json.load(open(BANKS_PATH, encoding="utf-8"))
    b = Builder(cfg, banks_cfg)
    b.offline = args.offline

    log("== 同步上游仓库 ==")
    b.build()
    log("== 生成产物 ==")
    b.emit()


if __name__ == "__main__":
    sys.exit(main())
