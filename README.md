<div align="center">

<img src="docs/assets/gradient.svg" width="100%" alt="">

<img src="docs/assets/qx-icon.png" width="76" alt="Quantumult X">

<br>

<b>Quantumult X 懒人配置，点一下就能用</b><br>
<b><a href="https://wangba2023.github.io/qx-kit/">wangba2023.github.io/qx-kit</a></b>

[![最后提交](https://img.shields.io/github/last-commit/wangba2023/qx-kit/qx?style=flat-square&label=%E6%9C%80%E5%90%8E%E6%9B%B4%E6%96%B0&color=7c3aed)](https://github.com/wangba2023/qx-kit/commits/qx) [![每日全量](https://img.shields.io/github/actions/workflow/status/wangba2023/qx-kit/update.yml?branch=qx&style=flat-square&label=%E6%AF%8F%E6%97%A5%E5%85%A8%E9%87%8F&color=7c3aed)](https://github.com/wangba2023/qx-kit/actions/workflows/update.yml) [![仓库大小](https://img.shields.io/github/repo-size/wangba2023/qx-kit?style=flat-square&label=%E4%BB%93%E5%BA%93&color=7c3aed)](https://github.com/wangba2023/qx-kit)

![App 分片](https://img.shields.io/badge/App%20%E5%88%86%E7%89%87-386-6d28d9?style=flat-square) ![App 脚本](https://img.shields.io/badge/App%20%E8%84%9A%E6%9C%AC-892-6d28d9?style=flat-square) ![重写](https://img.shields.io/badge/%E9%87%8D%E5%86%99-6%2C191-7c3aed?style=flat-square) ![过滤](https://img.shields.io/badge/%E8%BF%87%E6%BB%A4-2%2C959-7c3aed?style=flat-square) ![主机名](https://img.shields.io/badge/%E4%B8%BB%E6%9C%BA%E5%90%8D-2%2C759-8b5cf6?style=flat-square) ![去广告](https://img.shields.io/badge/%E5%8E%BB%E5%B9%BF%E5%91%8A-48.7%20%E4%B8%87-8b5cf6?style=flat-square)

</div>

---

## 仓库结构

| 目录 | 内容 |
|---|---|
| `data/` | 源数据：全局源 `sources.list`、`special/` 专项精选、`hosts/` 各模块 MITM 主机名（构建中间产物） |
| `scripts/` | 构建脚本，`bash scripts/build_all.sh` 一条命令全量跑完 |
| `lists/` | 生成的规则列表，可直接订阅 |
| `dist/` | 订阅产物（`merged.snippet`、`full.conf`、各专项）在根目录；`apps/`、`scripts/` 是分片；`index/` 放目录表；`report/` 放构建报告 |
| `adblock/` | 去广告清单（含生成脚本） |
| `docs/` | 网页与图标库，Pages 的根目录 |
| `vendor/` | 第三方代码 |

### 专项分类

`data/special/` 下按 App 分目录，结构统一：`sources.list`（上游抓取源）→ `curated.list` / `curated.snippet` / `curated.hosts`（人工校准，优先级高于抓取）→ 构建脚本产出 `lists/` 与 `dist/`。

| 专项 | 目录 | 分流产物 | 重写产物 |
|---|---|---|---|
| 银行 | `special/bank/` | `dist/bank-direct.list`、`dist/bank-filter.list` | `dist/bank.snippet` |
| 中国移动 | `special/china-mobile/` | `lists/china-mobile.list` | `dist/china-mobile.snippet` |
| 滴滴出行 | `special/didi/` | `lists/didi.list` | `dist/didi.snippet` |
| Soul | `special/soul/` | `lists/soul.list` | `dist/soul.snippet` |
| 瑞幸咖啡 | `special/luckin/` | `lists/luckin.list` | `dist/luckin.snippet` |

新增一个专项 = 建目录 + 拷一份 `build_didi.py` 改名改 `HINT` + 在 `build_all.sh` 加一行。

## 免责

- 所有规则来自第三方公开仓库，版权归各自上游；本仓只做抓取、归并、去重、格式转换。
- 使用本仓规则造成的账号或数据问题，由使用者自行承担。

<div align="center">

<sub>数据更新于 2026-12-27 03:53:06</sub>

<img src="docs/assets/gradient.svg" width="100%" alt="">

</div>
