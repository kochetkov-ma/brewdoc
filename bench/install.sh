#!/usr/bin/env bash
# install.sh SOURCE...: one environment for each source, and the program `step`, which keeps output and exit code.
set -euo pipefail
mkdir "$RUNNER_TEMP/logs"
for source in "$@"; do
  case $source in
    base) commit=$BASE ;; prev) commit=$PREV ;; head | again) commit=$HEAD; source=head ;; public) commit= ;; *) continue ;;
  esac
  if [ -n "$commit" ]; then
    git worktree add -q --detach "$RUNNER_TEMP/$source" "$commit"
    (cd "$RUNNER_TEMP/$source" && git rev-parse HEAD && uv sync -q --locked --no-dev --no-editable --python 3.12.16)
    ln -s "$RUNNER_TEMP/$source/.venv" "$RUNNER_TEMP/$source-env"
  else
    uv venv -q --python 3.12.16 "$RUNNER_TEMP/public-env"
    uv pip install -q --python "$RUNNER_TEMP/public-env/bin/python" --only-binary :all: "brewdoc==$PUBLIC"
  fi
done
cat > "$RUNNER_TEMP/step" <<'STEP'
#!/usr/bin/env bash
# step NAME COMMAND...: keep output and exit code of one step.
name=$1; shift; code=0
date -u > "$RUNNER_TEMP/logs/$name.time"
uv run --no-project -q --python 3.12.16 python -B "$@" > "$RUNNER_TEMP/logs/$name.out" 2>&1 || code=$?
date -u >> "$RUNNER_TEMP/logs/$name.time"
echo "$code" > "$RUNNER_TEMP/logs/$name.rc"
tail -n 40 "$RUNNER_TEMP/logs/$name.out" | cut -c 1-600
echo "$name exit $code" | tee -a "$GITHUB_STEP_SUMMARY"
exit "$code"
STEP
chmod +x "$RUNNER_TEMP/step"
