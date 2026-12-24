#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test "$(git branch --show-current)" = main
test -z "$(git status --porcelain)"
make check
gh auth status >/dev/null 2>&1 || gh auth login --hostname github.com --web --git-protocol https
owner=$(gh api user --hostname github.com --jq .login)
repo="$owner/CU_around"
if git remote get-url origin >/dev/null 2>&1; then
  echo 'origin уже настроен. Сначала сверь адрес и историю.'; exit 1
fi
echo "Будет создан приватный https://github.com/$repo с публикацией main."
read -r -p "Для подтверждения введи $repo: " answer
test "$answer" = "$repo"
export GH_HOST=github.com
gh repo create "$repo" --private --source=. --remote=origin
git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push -u origin main
test "$(git rev-parse HEAD)" = "$(git -c credential.helper= -c 'credential.helper=!gh auth git-credential' ls-remote origin refs/heads/main | cut -f1)"
echo "Проверено https://github.com/$repo/commit/$(git rev-parse HEAD)"
