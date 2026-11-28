#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ -e .git ]]; then echo "Bitte in einem frisch entpackten Download ausführen."; exit 1; fi
gh auth status -h github.com >/dev/null 2>&1 || gh auth login --hostname github.com --web --git-protocol https --scopes workflow
if ! gh api -i user | awk 'tolower($0) ~ /^x-oauth-scopes:/ && /workflow/ {ok=1} END {exit !ok}'; then
  gh auth refresh --hostname github.com --scopes repo,workflow
fi
gh auth setup-git
owner=$(gh api user --jq .login)
name=${1:-vebetter-whale-monitor}
repo="$owner/$name"
if gh repo view "$repo" >/dev/null 2>&1; then
  echo "Repository existiert. Erneut mit einem freien Namen starten: bash activate.sh NEUER-NAME"
  exit 1
fi
git init -b main
git add .
git -c user.name=WhaleMonitor -c user.email=monitor@users.noreply.github.com commit -m "Install monitor and verified history"
gh repo create "$repo" --public --source=. --remote=origin --push
gh api --method POST "repos/$repo/pages" -f build_type=workflow
gh workflow run daily.yml -R "$repo"
echo "Erster Cloudlauf: https://github.com/$repo/actions"
echo "Monitor: https://$owner.github.io/$name/"
