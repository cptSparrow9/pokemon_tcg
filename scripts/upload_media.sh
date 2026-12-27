#!/usr/bin/env bash
# Put one post's files on the post-images branch, where Instagram can download them.
#   scripts/upload_media.sh <stamp> <folder>
set -euo pipefail
stamp="$1"; source="$(cd "$2" && pwd)"
tree="$(mktemp -d)/media"

if git fetch -q --depth=1 origin post-images 2>/dev/null; then
  git worktree add -q --detach "$tree" FETCH_HEAD
else
  git worktree add -q --detach "$tree"
  git -C "$tree" rm -rfq .
fi
mkdir -p "$tree/posts"
# File names start with the date. Keep 30 days.
cutoff="$(date -u -d '30 days ago' +%F 2>/dev/null || date -u -v-30d +%F)"
for file in "$tree"/posts/*; do
  [ -e "$file" ] || continue
  name="$(basename "$file")"
  if [[ "${name:0:10}" < "$cutoff" ]]; then rm "$file"; fi
done
cp "$source/post.jpg" "$tree/posts/$stamp.jpg"
cp "$source/reel.mp4" "$tree/posts/$stamp.mp4"
touch "$tree/.nojekyll"
# One parentless commit each time, so old videos don't pile up in the history.
git -C "$tree" add -A
commit="$(git -C "$tree" commit-tree "$(git -C "$tree" write-tree)" -m "Media for $stamp")"
git push -q -f origin "$commit:refs/heads/post-images"
git worktree remove --force "$tree"
