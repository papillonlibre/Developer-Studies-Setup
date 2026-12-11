# Step 8: Experimentalist inputs. Sourced by setup.sh.
#   ~/study/exp/                 harbor_eval/ (train + validation tasks), task-template/, agent/ (the
#                                WrappedAgent + the baseline SOUL.md), experiment-config.yaml
#   image $TASK_IMAGE            the container every evaluation task runs in: pinned Hermes + the mock
#                                MCP world (same fixture the traces came from)
# Participants should not have to author Harbor datasets, so these ship with the VM. Helix itself is
# still NOT installed here. Pins come from configs/versions.env. See experimentalist/README.md.
# shellcheck shell=bash

EXP_SRC="$REPO_ROOT/experimentalist"
[[ -d "$EXP_SRC/harbor_eval/dataset/train" && -f "$EXP_SRC/agent/harbor_wrapper.py" ]] \
  || fail "experimentalist/ is missing from the setup repo"
[[ -s "$AUT_DIR/SOUL.md" && -s "$AUT_DIR/fixtures/world-v2.json" && -d "$AUT_DIR/mcp/pa_style_mock_mcp" ]] \
  || fail "agent-under-test files are missing (step 7 must run first)"

# Every task must build FROM the image this step builds.
if grep -rL "^FROM ${TASK_IMAGE}\$" "$EXP_SRC"/harbor_eval "$EXP_SRC"/task-template --include=Dockerfile | grep -q .; then
  fail "a task Dockerfile does not start with FROM ${TASK_IMAGE}"
fi

info "Staging Experimentalist inputs in $EXP_DIR ..."
as_user mkdir -p "$EXP_DIR"
cp -r "$EXP_SRC"/. "$EXP_DIR"/
cp "$AUT_DIR/SOUL.md" "$EXP_DIR/agent/SOUL.md"   # the baseline the Experimentalist improves
chmod +x "$EXP_DIR"/harbor_eval/dataset/*/*/tests/test.sh "$EXP_DIR"/task-template/tests/test.sh
chown -R "$TARGET_USER":"$TARGET_USER" "$EXP_DIR"

# Build the shared task image once (skipped when it already holds the pinned Hermes commit).
have="$(docker image inspect "$TASK_IMAGE" --format '{{index .Config.Labels "spindrift.hermes_commit"}}' 2>/dev/null || true)"
if [[ "$have" == "$HERMES_COMMIT" ]]; then
  info "Task image $TASK_IMAGE already built (Hermes ${HERMES_COMMIT:0:7})"
else
  info "Building task image $TASK_IMAGE (Hermes ${HERMES_COMMIT:0:7}; a few minutes)..."
  ctx="$(mktemp -d)"
  cp "$EXP_SRC/image/Dockerfile" "$ctx/Dockerfile"
  cp -r "$AUT_DIR/mcp/pa_style_mock_mcp" "$ctx/pa_style_mock_mcp"
  cp "$AUT_DIR/fixtures/world-v2.json" "$ctx/world.json"
  retry 2 20 "build task image" docker build -t "$TASK_IMAGE" \
    --build-arg "PYTHON_BASE=$TASK_PYTHON_BASE" --build-arg "UV_IMAGE=$TASK_UV_IMAGE" \
    --build-arg "HERMES_REPO=$HERMES_REPO" --build-arg "HERMES_COMMIT=$HERMES_COMMIT" "$ctx" \
    || { rm -rf "$ctx"; fail "task image build failed"; }
  rm -rf "$ctx"
fi
info "Experimentalist inputs ready: $(ls -d "$EXP_DIR"/harbor_eval/dataset/train/*/ | wc -l) train + $(ls -d "$EXP_DIR"/harbor_eval/dataset/validation/*/ | wc -l) validation tasks, image $TASK_IMAGE"
