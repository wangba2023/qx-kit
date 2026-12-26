#!/usr/bin/env python3
"""把 README 结尾的「当前时间」刷成此刻（Asia/Shanghai）。

README 是静态 Markdown，跑不了 JS，所以时间由 CI 每次构建时写入，
保证页面上看到的就是最近一次全量构建的准确时刻。
"""
import datetime
import re
import sys
from pathlib import Path

TZ = datetime.timezone(datetime.timedelta(hours=8))
now = datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")

readme = Path(__file__).resolve().parent.parent / "README.md"
text = readme.read_text(encoding="utf-8")

pattern = re.compile(r"(<sub>数据更新于 )[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}(</sub>)")
new_text, count = pattern.subn(rf"\g<1>{now}\g<2>", text)

if count == 0:
    print("README 里没有时间戳占位，跳过")
    sys.exit(0)

if new_text == text:
    print(f"时间戳已是 {now}，无变化")
    sys.exit(0)

readme.write_text(new_text, encoding="utf-8")
print(f"已写入 {now}")
