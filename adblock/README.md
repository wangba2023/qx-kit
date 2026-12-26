# qx-adblock

给 Quantumult X 去广告规则**逐条补上「处理的是哪个网站/App」+「具体作用」**的自动化流水线。

单个 `qx-adblock.py` 搞定全部：抓取 39 个上游源 → 合并去重成 4 份 QX 原生 filter → 每条规则生成归属注释 → 输出全量注释表。只用 Python 标准库，拷走这个文件就能跑。

```
仓库里真正干活的只有 3 样东西：qx-adblock.py（脚本）、urls.txt（源清单）、adblock-*.list（产物）
```

## 快速开始

```bash
python qx-adblock.py all                     # 全流程：合并 -> 注释 -> 出表（约 9 分钟，联网）
python qx-adblock.py merge                   # 只抓取合并，写 output/src
python qx-adblock.py annotate                # 只注释，读 output/src，写 output/annotated 与 clean
python qx-adblock.py table                   # 只出表，写 output/tables
python qx-adblock.py strip IN.list OUT.list  # 注释版还原成纯净规则
```

参数：`--urls urls.txt`、`--outdir output`、`--srcdir output/src`。

已有 `.list` 时只重做注释出表（约 10 秒）：

```bash
python qx-adblock.py annotate --srcdir .     # 直接读根目录那 4 份
python qx-adblock.py table    --srcdir .
```

## 产物

```
output/
├── src/        4 份合并后的原始 .list + 合并报告.md（每个源的解析条数与状态）
├── annotated/  行尾注释版：host-suffix, a.com, reject # 归属｜作用
├── clean/      纯净版，MD5 与 src 逐份一致，可直接导入 QX
└── tables/     去广告规则完整注释表.csv / 关键词规则注释表.csv / 归属排行.csv / 统计摘要.md
```

**去广告规则完整注释表.csv** 一条规则一行，7 列：序号、规则类型、域名/关键词、策略、归属网站/App/SDK、具体作用、出现在哪些规则集。

最后一列是可信度信号：一条规则只有在 ≥3（标准版）、≥5（极简版）个源同时命中才会进对应版本，所以「极简、标准、完整都在」远强于「仅完整版」。

> 导入 QX 请用 `clean/`。行尾注释不是 QX 官方保证支持的写法，注释版是给阅读和检索用的；`clean/` 与 `src/` 字节级一致。

## 识别是怎么做的

先精确后推断，六层命中即返回：

| 层 | 方法 | 典型结果 |
|---|---|---|
| ① 品牌字典 | 脚本内 `B` 里 500+ 域名→主体映射 | `doubleclick.net` → Google·DoubleClick｜展示广告素材与点击追踪 |
| ② 跟踪子域拆站 | 拆 100+ 前缀（metrics/gtm/pixel/ads/log/trk/sst…）还原所属站点 | `smetrics.hdfc.bank.in` → HDFC 银行自有统计子域 |
| ②a 托管平台 | `xxx.pages.dev`、`xxx.run.app` 等首段才是站点名 | `foo.pages.dev` → 「foo」（pages.dev 托管站点） |
| ②b 子域归属还原 | 三段以上未知前缀回落到所属主域 | `kydtyv.mash.com.br` → mash.com.br 站点自有子域 |
| ③ 随机域名 | 无元音、超长辅音串、数字混排 | `z6x5e11rcm98m5zbruvfb.cfd` → 归属不明·随机字符域名 |
| ④ 品牌词 | 主域含 ikea/dyson/easyjet/americanexpress 等 | `dyson.com` → 戴森 Dyson（官方/自有域名） |
| ⑤ 国别+功能推断 | ccTLD 判国家 + 词素判功能（adserv/adx→投放，analytics/beacon/pixel→埋点，push/fcm→推送，crash/bugly→崩溃） | `foo.com.br` → 未收录(巴西站点)｜广告投放/素材加载 |

判不出来的一律标 `未收录归属` / `未收录(XX站点)` / `归属不明·随机字符域名`，**不编造网站名**。

实测（39 源合并后 487,334 条规则）：**已定位归属 199,604 条（41.0%）**，共 15.5 万个归属主体。

| 规则类型 | 条数 | 已定位归属 |
|---|---|---|
| host-keyword | 407 | 94.8% |
| host-suffix | 430,266 | 44.4% |
| ip6-cidr | 13 | 76.9% |
| host | 55,051 | 14.6% |
| ip-cidr | 1,597 | —（纯 IP 段无站点信息） |

`host` 类偏低是数据决定的：`kbjddmnkallz.com` 这种裸域名规则源没写归属，任何具体网站名都只能靠猜。

## 扩充字典

只改 `qx-adblock.py` 里两处：

```python
# ① 品牌字典：加一行就生效
B.update({
    "example-adnet.com": ("某某广告平台", "激励视频广告请求"),
})

# ② 识别规则表：TRACKER_PREFIX 加统计/广告子域前缀，
#    BRAND_WORDS 加品牌词，MULTI_SUFFIX 加多段国别后缀
```

改完 `python qx-adblock.py annotate --srcdir . && python qx-adblock.py table --srcdir .`，10 秒出新表。

## 自动化

单条 workflow `.github/workflows/update.yml`：每天 UTC 20:10（北京 04:10）跑 `python qx-adblock.py all`，然后

1. 把 `output/src` 的 4 份规则覆盖到仓库根目录并提交（内容没变则跳过提交）；
2. 注释版 / 纯净版 `.list` 和注释表 CSV 作为 artifact 上传，保留 90 天，不进 git 历史（注释版完整版单份 47 MB，天天提交会把仓库撑爆）；
3. 覆盖率写进 Actions 运行摘要。

也可在 Actions 页手动 `workflow_dispatch` 触发。

> 第 1 步需要仓库有写权限：Settings → Actions → General → Workflow permissions 选 **Read and write**。没开也不影响出表和 artifact，只是根目录规则不会自动更新（该步骤已设 `continue-on-error`）。

**本机定时**（Linux/macOS）：

```bash
10 4 * * * cd /path/to/repo && python3 qx-adblock.py all >> update.log 2>&1
```

Windows 用任务计划程序，命令填 `python qx-adblock.py all`，工作目录填仓库路径。

## 常见问题

- **某个源失效了？** 脚本打印 `FAIL / DEAD`，并写进 `src/合并报告.md`；有效源少于 60% 时直接中止，避免拿残缺数据覆盖产物。
- **极简/标准/完整怎么分？** 完整版单源即收录；标准版 ≥3 个源命中；极简版 ≥5 个源命中（体量小于 5000 条的小源不受此限）。
- **想只保留已识别归属的行？** Excel 对「归属网站/App/SDK」列筛掉以 `未收录` / `归属不明` 开头的行即可。
- **注释会不会影响拦截？** 规则本体一字未改，注释只在 `#` 之后；稳妥起见导入用 `clean/`。

## 数据来源

39 个公开上游去广告规则源，地址见 `urls.txt`，合并逻辑（去重、父子域裁剪、多源阈值）沿用本项目原有规则。本仓库只做「合并 + 归属注释 + 出表」，不修改任何上游规则内容，也不改变拦截行为。
