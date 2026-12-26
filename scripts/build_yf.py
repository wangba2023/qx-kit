#!/usr/bin/env python3
"""抓 yfamilys.com 的 Quantumult X 重写库到本地，供 build_apps.py 当第三源。

站点是静态索引页 + 400 多份 rewrite/*.conf，每份都是 QuanX 原生写法：
  #!name=知乎
  #!desc=知乎去广告
  ^https?:\\/\\/api\\.zhihu\\.com\\/... url reject
没有 GitHub 接口，只能按索引页里的链接逐个下载，所以这里并发 + 落盘缓存，
附录性失败不影响已有文件（下次再补）。
"""
import concurrent.futures
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _d in (ROOT / "dist" / "index", ROOT / "dist" / "report", ROOT / "data" / "hosts"):
    _d.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "cache" / "vendor" / "yf"
INDEX = "https://yfamilys.com/quantumultx"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
PAT = re.compile(r"https://yfamilys\.com/rewrite/([\w.\-]+\.conf)")


def get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        html = get(INDEX, 40).decode("utf-8", errors="replace")
    except Exception as e:                                        # noqa: BLE001
        print(f"✗ 索引页抓取失败：{e}")
        return 1
    names = sorted(set(PAT.findall(html)))
    print(f"索引页发现 {len(names)} 份 rewrite 配置")

    ok = fail = 0

    def job(name):
        nonlocal ok, fail
        dst = OUT / name
        try:
            body = get(f"https://yfamilys.com/rewrite/{name}")
        except Exception:                                          # noqa: BLE001
            fail += 1
            return
        text = body.decode("utf-8", errors="replace").lstrip("\ufeff")
        if "#!name" not in text and "url " not in text:
            fail += 1
            return
        dst.write_text(text, encoding="utf-8")
        ok += 1

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(job, names))

    print(f"下载完成：{ok} 份成功，{fail} 份失败 → {OUT}")
    if ok < 100:
        print("✗ 成功数过少，站点结构可能变了")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
