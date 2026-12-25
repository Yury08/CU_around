#!/usr/bin/env bash
# Publish only the current feature branch, leaving main and PRs untouched.
set -euo pipefail
cd "$(dirname "$0")/.."

branch=$(git branch --show-current)
case "$branch" in
  feat/*|fix/*|docs/*) ;;
  *) echo "Нужна рабочая ветка feat/*, fix/* или docs/*." >&2; exit 1 ;;
esac
repo=https://github.com/Yury08/CU_around.git
if [[ $(git remote get-url --all origin) != "$repo" ||
      $(git remote get-url --push --all origin) != "$repo" ]]; then
  echo "Проверьте адреса origin для чтения и отправки." >&2
  exit 1
fi
if [[ -n $(git status --porcelain) ]]; then
  echo "В дереве остались изменения. Сначала проверьте их." >&2
  exit 1
fi

make check
ref="refs/heads/$branch"
local_sha=$(git rev-parse HEAD)
git push -u origin "HEAD:$ref"
remote_sha=$(git ls-remote --exit-code origin "$ref" | cut -f1)
if [[ "$remote_sha" != "$local_sha" ]]; then
  echo "SHA удалённой ветки отличается от локального." >&2
  exit 1
fi
echo "Проверено https://github.com/Yury08/CU_around/commit/$local_sha"
