#!/usr/bin/env bash
# CI 统一提交器。
#
# 为什么要有它：同一个 push 会同时触发好几条流水线（dist/ 出现在多个 workflow 的 paths 里），
# 它们并发 git add / commit / push，后到的 pull --rebase --autostash 一旦撞上别人的改动就会
# 留下 unmerged 状态，紧跟着的 commit 直接 exit 128 —— 每天几封失败邮件。
#
# 这里做三件事：
#   1. 受管文件没有实质变化就不提交（时间戳类改动不算）；
#   2. pull/push 失败就 rebase --abort + reset --hard 回滚，重跑一次构建再提交，最多 3 轮；
#   3. 三轮都撞车只打 ::warning:: 并 exit 0 —— 产物下次定时任务会重建，不值得天天报红。
#
# 用法：BUILD_CMD="python3 scripts/build_xxx.py && python3 scripts/merge_qx.py" \
#       bash scripts/ci_commit.sh dist/xxx.snippet data/xxx-hosts.txt ...
set -uo pipefail

BRANCH="${GITHUB_REF_NAME:-qx}"
FILES="$*"
BUILD="${BUILD_CMD:-}"
ADD="${ADD_PATHS:-$FILES}"   # 判定看 FILES（时间戳类噪音不算），提交范围可以更宽
MSG="chore: 自动更新（$(TZ=Asia/Shanghai date +'%Y-%m-%d %H:%M')）"

cd "$(git rev-parse --show-toplevel)" || exit 0

git config user.name  "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

if [ -z "$FILES" ]; then
  echo "没有指定受管文件，退出"
  exit 0
fi

# 只在「受管文件」范围内判断有没有实质变化；report 里的时间戳、cache 元信息都不算
changed() {
  local f
  for f in $FILES; do
    git diff --quiet -- "$f" || return 0
    if [ -n "$(git ls-files --others --exclude-standard -- "$f")" ]; then return 0; fi
  done
  return 1
}

stage() {
  # shellcheck disable=SC2086
  # shellcheck disable=SC2086
  git add -- $ADD || return 1
  git diff --cached --quiet && return 1
  git commit -q -m "$MSG"
}

if ! changed; then
  echo "产物无实质变化，跳过提交"
  exit 0
fi

stage || { echo "暂存后无差异，跳过提交"; exit 0; }

for i in 1 2 3; do
  if git pull --rebase --autostash -q origin "$BRANCH" && git push -q origin "HEAD:$BRANCH"; then
    echo "已推送（第 $i 次尝试）"
    exit 0
  fi
  git rebase --abort 2>/dev/null || true
  git reset --hard -q "origin/$BRANCH" 2>/dev/null || true
  echo "::warning::第 $i 次遇到并发写冲突，已回滚，重建产物后重试"
  if [ -n "$BUILD" ]; then eval "$BUILD" >/dev/null 2>&1 || true; fi
  if ! stage; then
    echo "重建后没有可提交内容，结束"
    exit 0
  fi
  sleep 5
done

echo "::warning::连续三次撞车，本次放弃提交；产物会在下次定时任务里重建"
exit 0
