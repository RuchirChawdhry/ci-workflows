#!/usr/bin/env bash
set -euo pipefail
[[ "$RELEASE_TAG" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]
git check-ref-format "refs/tags/$RELEASE_TAG"
[[ "$TARGET_SHA" =~ ^[a-fA-F0-9]{40}$ ]]
[[ "$TAG_MODE" == new || "$TAG_MODE" == existing ]]
[[ "$CHECKSUM" == verify || "$CHECKSUM" == generate || "$CHECKSUM" == none ]]
[[ "$LATEST" == auto || "$LATEST" == true || "$LATEST" == false ]]
for flag in "$GENERATE_NOTES" "$DRAFT" "$PRERELEASE" "$DRY_RUN"; do
  [[ "$flag" == true || "$flag" == false ]]
done
[[ -z "$NOTES" || -z "$NOTES_FILE" ]] || { echo 'Use notes or notes-file, not both' >&2; exit 1; }
if [[ -n "$NOTES_FILE" ]]; then NOTES_FILE="$(realpath "$NOTES_FILE")"; test -f "$NOTES_FILE"; fi
cd "$ASSET_DIR"
declare -A selected=()
while IFS= read -r pattern || [[ -n "$pattern" ]]; do
  pattern="${pattern%$'\r'}"
  [[ -z "$pattern" ]] && continue
  [[ "$pattern" != */* && "$pattern" != -* && "$pattern" != .* ]] || { echo 'Asset patterns must be safe basenames' >&2; exit 1; }
  mapfile -t matches < <(compgen -G "$pattern" | LC_ALL=C sort)
  (( ${#matches[@]} > 0 )) || { echo "Missing assets for $pattern" >&2; exit 1; }
  for file in "${matches[@]}"; do
    [[ -f "$file" && ! -L "$file" && "$file" != -* && "$file" != .* && "$file" != *$'\r'* && "$file" != *$'\n'* && "$file" != *'#'* ]] || { echo 'Invalid release asset' >&2; exit 1; }
    selected["$file"]=1
  done
done <<< "$FILE_PATTERNS"
(( ${#selected[@]} > 0 ))
if [[ "$CHECKSUM" != none ]]; then unset 'selected[SHA256SUMS.txt]'; fi
(( ${#selected[@]} > 0 ))
mapfile -t assets < <(printf '%s\n' "${!selected[@]}" | LC_ALL=C sort)
if [[ "$CHECKSUM" == generate ]]; then
  [[ ! -L SHA256SUMS.txt ]]
  sha256sum -- "${assets[@]}" > SHA256SUMS.txt
fi
if [[ "$CHECKSUM" != none ]]; then
  [[ -f SHA256SUMS.txt && ! -L SHA256SUMS.txt ]]
  # Verify the exact selected asset set without reading untrusted manifest paths.
  # Current callers generate GNU sha256sum output with basenames.
  diff -u <(LC_ALL=C sort SHA256SUMS.txt) <(sha256sum -- "${assets[@]}" | LC_ALL=C sort)
  assets+=(SHA256SUMS.txt)
fi
printf 'Validated release %s (%s assets)\n' "$RELEASE_TAG" "${#assets[@]}"
if [[ "$DRY_RUN" == true ]]; then exit 0; fi
case "$GITHUB_EVENT_NAME" in pull_request|pull_request_target|merge_group) echo 'Publication prohibited in PR/merge queue events' >&2; exit 1;; esac
# Create-only: existing releases are never edited or clobbered.
if gh release view "$RELEASE_TAG" --repo "$GITHUB_REPOSITORY" >/dev/null 2>&1; then
  echo 'Release already exists; refusing overwrite' >&2; exit 1
fi
# Use ls-remote rather than interpreting arbitrary API failures as a missing tag.
# The API call below must succeed for the repository to be considered accessible.
tag_refs="$(gh api --paginate "repos/$GITHUB_REPOSITORY/git/matching-refs/tags/$RELEASE_TAG" --jq '.[].ref')"
exact_ref="refs/tags/$RELEASE_TAG"
if [[ "$TAG_MODE" == new ]]; then
  if grep -Fxq "$exact_ref" <<< "$tag_refs"; then echo 'Tag already exists; refusing new tag' >&2; exit 1; fi
  tag_args=(--target "$TARGET_SHA")
else
  grep -Fxq "$exact_ref" <<< "$tag_refs"
  resolved="$(gh api "repos/$GITHUB_REPOSITORY/commits/$RELEASE_TAG" --jq .sha)"
  [[ "$resolved" == "$TARGET_SHA" ]] || { echo 'Existing tag does not resolve to target SHA' >&2; exit 1; }
  tag_args=(--verify-tag)
fi
args=(--repo "$GITHUB_REPOSITORY" "${tag_args[@]}")
[[ -z "$TITLE" ]] || args+=(--title "$TITLE")
[[ -z "$NOTES" ]] || args+=(--notes "$NOTES")
[[ -z "$NOTES_FILE" ]] || args+=(--notes-file "$NOTES_FILE")
[[ "$GENERATE_NOTES" == false ]] || args+=(--generate-notes)
[[ "$DRAFT" == false ]] || args+=(--draft)
[[ "$PRERELEASE" == false ]] || args+=(--prerelease)
[[ "$LATEST" == auto ]] || args+=("--latest=$LATEST")
url="$(gh release create "$RELEASE_TAG" "${assets[@]}" "${args[@]}")"
printf 'url=%s\n' "$url" >> "$GITHUB_OUTPUT"
