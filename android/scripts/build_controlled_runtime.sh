#!/usr/bin/env bash
set -euo pipefail

arch="${1:?Specify a Termux architecture}"
case "$arch" in aarch64|arm|i686|x86_64) ;; *) exit 2 ;; esac
repo="${2:?Specify the pinned Termux checkout}"
app="${3:?Specify the Harvester checkout}"
output="${4:?Specify an empty output directory}"
component="${5:-runtime}"
case "$component" in runtime|extensions) ;; *) exit 2 ;; esac
repo="$(realpath "$repo")"
app="$(realpath "$app")"
output="$(realpath -m "$output")"
recipe_set="${6:-release}"
case "$recipe_set" in
  release) lock_dir="$app/android/native" ;;
  candidate-20261203) lock_dir="$app/android/native/candidates/20261203" ;;
  *) exit 2 ;;
esac
lock="$lock_dir/runtime-build-lock.json"
extensions_lock="$lock_dir/python-extensions-lock.json"
commit="$(jq -r .termuxCommit "$lock")"
image="$(jq -r .builderImage "$lock")"
base_image="$(jq -r .builderBaseImage "$lock")"
mapfile -t targets < <(jq -r '.targets[]' "$lock")
if [[ "$component" = extensions ]]; then
  test "$(jq -r .termuxCommit "$extensions_lock")" = "$commit"
  test "$(jq -r .pythonVersion "$extensions_lock")" = "$(jq -r .pythonVersion "$lock")"
  mapfile -t targets < <(jq -r '.targets[]' "$extensions_lock")
  test "${targets[*]}" = python-pycryptodomex
fi
test "$(git -C "$repo" rev-parse HEAD)" = "$commit"
test -z "$(git -C "$repo" status --porcelain)"
test ! -e "$output"
mkdir -p "$output"
jq -n --arg component "$component" --arg recipeSet "$recipe_set" --args '$ARGS.positional as $targets | {component:$component,recipeSet:$recipeSet,targets:$targets}' \
  "${targets[@]}" > "$output/BUILD-COMPONENT.json"
if [[ "$component" = extensions || " ${targets[*]} " = *" python-pycryptodomex "* ]]; then
  test "$(jq -r .termuxCommit "$extensions_lock")" = "$commit"
  test "$(jq -r .pythonVersion "$extensions_lock")" = "$(jq -r .pythonVersion "$lock")"
  cp "$extensions_lock" "$output/"
  mutagen_source="$app/android/native/mutagen-$(jq -r .mutagenVersion "$extensions_lock").tar.gz"
  printf '%s  %s\n' "$(jq -r .mutagenSourceSha256 "$extensions_lock")" "$mutagen_source" | sha256sum --check --status
  cp "$mutagen_source" "$output/"
fi
git -C "$repo" archive --format=tar.gz --output="$output/termux-recipes.tar.gz" HEAD
cp "$lock" "$app/android/native/termux-runtime.patch" "$output/"
extra_environment=()
if [[ "$recipe_set" != release ]]; then
  cp "$lock_dir/termux-update.patch" "$app/android/scripts/retry_maven.py" "$output/"
  extra_environment=(--env YTH_MAVEN_RETRY_HELPER=/output/retry_maven.py)
fi
cp "$app/android/native/RuntimeBuilder.Dockerfile" "$output/"
cp "$app/android/scripts/build_controlled_runtime.sh" "$app/android/scripts/record_runtime_build.py" \
  "$app/android/scripts/preflight_controlled_runtime.py" "$output/"
# Reject broken patches before the expensive host-tool installation.
git -C "$repo" apply --check --recount --unidiff-zero "$app/android/native/termux-runtime.patch"
# Use a disposable recipe tree so the host builder still sees unmodified properties.
preflight_recipe_tree() (
  preview="$(mktemp -d)"
  trap 'rm -rf -- "$preview"' EXIT
  git -C "$repo" archive HEAD | tar -xf - -C "$preview"
  git -C "$preview" apply --recount --unidiff-zero "$app/android/native/termux-runtime.patch"
  if [[ "$recipe_set" != release ]]; then
    git -C "$preview" apply --check "$lock_dir/termux-update.patch"
    git -C "$preview" apply "$lock_dir/termux-update.patch"
  fi
  extra_args=()
  if [[ -f "$output/python-extensions-lock.json" ]]; then extra_args=(--extensions-lock "$extensions_lock"); fi
  python3 "$app/android/scripts/preflight_controlled_runtime.py" \
    --repo "$preview" --lock "$lock" --output "$output" --download-sources "${extra_args[@]}"
)
preflight_recipe_tree 2>&1 | tee "$output/preflight.log"
# Build the host tools from the same snapshot before applying runtime paths.
docker build --build-arg "BASE_IMAGE=$base_image" \
  --file "$app/android/native/RuntimeBuilder.Dockerfile" \
  --tag "$image" "$repo/scripts" 2>&1 | tee "$output/builder-build.log"
git -C "$repo" apply --check --recount --unidiff-zero "$app/android/native/termux-runtime.patch"
git -C "$repo" apply --recount --unidiff-zero "$app/android/native/termux-runtime.patch"
if [[ "$recipe_set" != release ]]; then
  git -C "$repo" apply --check "$lock_dir/termux-update.patch"
  git -C "$repo" apply "$lock_dir/termux-update.patch"
fi

# Source-build dependencies too: do not use Termux's prebuilt-dependency switch.
docker image inspect "$image" > "$output/builder-image.json"
set +e
docker run --rm --init \
  "${extra_environment[@]}" \
  --volume "$repo:/home/builder/termux-packages" \
  --volume "$output:/output" \
  --env "YTH_ARCH=$arch" \
  --env "YTH_TARGETS=${targets[*]}" \
  --env TERMUX_PKG_API_LEVEL=26 \
  --env TERMUX_PKG_MAKE_PROCESSES=2 \
  --env "CMAKE_POLICY_VERSION_MINIMUM=$(jq -r .cmakePolicyVersionMinimum "$lock")" \
  --env TERMUX_NDK_VERSION_NUM=28 \
  --env TERMUX_NDK_REVISION=c \
  --env NDK=/home/builder/lib/android-ndk-r28c \
  --env CI=true \
  --user root \
  "$image" bash -c '
    set -euo pipefail
    mkdir -p /data/data/com.liberivixer.youtubeharvester /data/data/.built-packages
    chown -R builder:builder /data/data/com.liberivixer.youtubeharvester /data/data/.built-packages /output
    cd /home/builder/termux-packages
    git config --global --add safe.directory /home/builder/termux-packages
    /usr/bin/python3.12 -c "import sys; assert sys.version_info[:2] == (3, 12); print(sys.version)"
    test "$CMAKE_POLICY_VERSION_MINIMUM" = 3.5
    dpkg-query -W > /output/builder-packages.txt
    mkdir -p /home/builder/.termux-build
    cp -a /output/preflight-sources/. /home/builder/.termux-build/
    chown -R builder:builder /home/builder/.termux-build
    mkdir -p /output/packages
    chown builder:builder /output/packages
    # Recursive dependency builds use the default output directory.
    ln -s /output/packages output
    trap '\''tar --exclude="./_cache" --exclude="./*/build" --exclude="./*/host-build" \
      --exclude="./*/massage" --exclude="./*/package" --exclude="./*/tmp" \
      --exclude="./*/multilib-build" \
      -czf /output/runtime-source-worktrees.tar.gz -C /home/builder/.termux-build . \
      || echo "Source worktree collection incomplete" >&2'\'' EXIT
    if [[ ! -d "$NDK" ]]; then
      su -m builder -c "HOME=/home/builder ./scripts/setup-android-sdk.sh"
    fi
    su -m builder -c "HOME=/home/builder ./build-package.sh -a $YTH_ARCH -F -o /output/packages $YTH_TARGETS"
  ' 2>&1 | tee "$output/build.log"
result="${PIPESTATUS[0]}"
set -e
printf '%s\n' "$result" > "$output/build-exit-code.txt"
if [[ -d "$output/packages" ]]; then
  # Keep Debian epoch colons inside tar: GitHub rejects them as artifact paths.
  tar -czf "$output/runtime-packages.tar.gz" -C "$output" packages
fi
python3 "$app/android/scripts/record_runtime_build.py" \
  --folder "$output" --architecture "$arch" --application "$app"
exit "$result"
