# 银行 App 规则自动构建报告

- 构建时间：2026-12-27 04:58
- 机构：28 ｜ App：47 ｜ 规则：199（启用 197，默认关闭 2）
- 域名拦截：39 条 ｜ MITM 主机：84 个 ｜ 直连域名：187 条

## 上游同步

| 仓库 | 状态 | 命中条目 |
| --- | --- | --- |
| zirawell/R-Store | updated | 132 |
| fmz200/wool_scripts | updated | 85 |
| blackmatrix7/ios_rule_script | updated | 170 |
| Moli-X/Resources | updated | 44 |
| zqzess/rule_for_quantumultX | updated | 26 |
| sve1r/Rules-For-Quantumult-X | updated | 53 |
| xiaomaoJT/QxScript | updated | 33 |
| deezertidal/QuantumultX-Rewrite | updated | 6 |

## 覆盖明细

| 机构 | App 数 | 规则数 |
| --- | --- | --- |
| 招商银行 | 4 | 33 |
| 交通银行 | 3 | 23 |
| 广发银行 | 3 | 14 |
| 农业银行 | 3 | 13 |
| 平安银行 | 1 | 11 |
| 建设银行 | 3 | 10 |
| 银联 | 1 | 9 |
| 中信银行 | 3 | 8 |
| 中国银行 | 3 | 8 |
| 民生银行 | 3 | 8 |
| 浦发银行 | 3 | 8 |
| 兴业银行 | 3 | 7 |
| 邮储银行 | 3 | 7 |
| 上海银行 | 2 | 6 |
| 信用卡工具 | 1 | 6 |
| 工商银行 | 4 | 6 |
| 数字人民币 | 1 | 4 |
| 光大银行 | 2 | 3 |
| 天府银行 | 1 | 3 |
| 众邦银行 | 1 | 2 |
| 北京银行 | 2 | 2 |
| 广州农商银行 | 1 | 2 |
| 华夏银行 | 1 | 1 |
| 吉林银行 | 1 | 1 |
| 平安壹钱包 | 1 | 1 |
| 汇丰银行 | 1 | 1 |
| 江苏银行 | 1 | 1 |
| 百信银行 | 1 | 1 |

## 产物

| 文件 | 内容 |
| --- | --- |
| `dist/bank.snippet` | 重写规则 + MITM 主机名 |
| `dist/bank-filter.list` | 域名拦截（host 类） |
| `dist/bank-direct.list` | 直连分流域名 |
| `dist/report/bank-rules.csv` | 逐条明细（含来源仓库） |

> 本文件由 `scripts/build_bank.py` 自动生成，不要手改；要加规则请写 `data/special/bank/local.snippet` 或 `data/special/bank/extra-direct.list`。
