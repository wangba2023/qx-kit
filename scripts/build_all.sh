#!/usr/bin/env bash
# 全量构建器：一条命令跑完全部七个模块。
#
# 为什么合并：原来七条 workflow 各自 checkout、各自提交、共用同一个 qx-write 并发组，
# 同一次 push 触发的次要 run 会被顶成 cancelled —— 每天几封失败邮件的真凶。
# 现在串成一条：一次 checkout、最后一次 merge_qx 汇总、一次提交、一次 Pages 构建。
#
# 容错策略：
#   · 单个源挂掉 → ::warning::，继续跑后面的（旧产物留在仓库里，merge 仍然成立）
#   · 汇总（merge_qx）或自检（check_qx）失败 → 整体 exit 1，不提交坏产物
#
# 本地也能直接跑：bash scripts/build_all.sh
set -uo pipefail

cd "$(git rev-parse --show-toplevel)" || exit 1

FAIL=""
CRITICAL=0

step() {
  local name="$1"; shift
  echo "::group::▶ ${name}"
  if "$@"; then
    echo "✓ ${name}"
  else
    echo "::warning title=${name} 失败::${name} 这一步没跑通，已跳过，后续继续"
    FAIL="${FAIL}${name} "
  fi
  echo "::endgroup::"
}

critical() {
  local name="$1"; shift
  echo "::group::▶ ${name}（关键）"
  if "$@"; then
    echo "✓ ${name}"
  else
    echo "::error title=${name} 失败::${name} 失败，本次不提交，避免把坏产物推上线"
    CRITICAL=1
  fi
  echo "::endgroup::"
}

# ① 广告清单（在 adblock/ 子目录里跑，产物拷回 adblock/ 根）
step "广告清单" bash -c '
  cd adblock &&
  python3 qx-adblock.py all &&
  cp output/src/adblock-mini.list output/src/adblock-standard.list \
     output/src/adblock-full.list output/src/adblock-keywords.list . &&
  cp "output/src/合并报告.md" 合并报告.md &&
  sed -i "/^# 自动更新：/d" adblock-*.list &&
  sed -i "/^生成时间：/d" 合并报告.md
'

# ② 银行专项
step "银行规则" python3 scripts/build_bank.py

# ③④⑤ 三个 App 专项
step "Soul 规则" python3 scripts/build_soul.py
step "滴滴规则" python3 scripts/build_didi.py
step "瑞幸规则" python3 scripts/build_luckin.py
step "中国移动规则" python3 scripts/build_chinamobile.py

# ⑥ App 分片 + 脚本（五段有先后依赖，不能并行）
step "App · yfamilys 重写库" python3 scripts/build_yf.py
step "App · 去广告分片" python3 scripts/build_apps.py
step "App · XiaoMao 清单" python3 scripts/build_xiaomao.py
step "App · XiaoMao 脚本拆片" python3 scripts/build_xm_scripts.py
step "App · chxm1023 复刻" python3 scripts/build_chxm.py

# ⑦ 汇总：所有源的 hosts 并成 hostname.txt / merged.snippet
critical "汇总合并" python3 scripts/merge_qx.py

# ⑦.5 图标库：Qure + 离歌去重合并，产出 docs/icon-library.json 供 QX 一键导入
step "图标库" python3 scripts/build_icons.py

# ⑦.6 分类分流：把黑名单规则按用途归成 12 组，产出 lists/split/*.list
step "分类分流" python3 scripts/build_lists.py

# ⑦.7 页面统计：把 index.html 顶部和每张卡片上写死的数字刷成本次构建的真实值
step "页面统计" python3 scripts/stamp_stats.py

# ⑧ 自检：QuanX 不认的类型会让整份清单被拒收
critical "语法自检" python3 scripts/check_qx.py

if [ -n "$FAIL" ]; then
  echo "::warning title=部分模块失败::本次失败的模块：${FAIL}"
  if [ -n "${GITHUB_ENV:-}" ]; then
    echo "FAILED_STEPS=${FAIL}" >> "$GITHUB_ENV"
  fi
fi

if [ "$CRITICAL" -ne 0 ]; then
  exit 1
fi

echo "全部完成"
