# Experimentalist inputs (Helix 0.6.0, Harbor 0.20)

Pre-built so developers never author Harbor datasets. Setup copies this folder to `~/study/exp/`,
adds the baseline `SOUL.md`, and builds the task image `spindrift-hermes-world:0.6.0` (scripts/steps/08_experimentalist.sh).

| Path | What it is |
|---|---|
| `harbor_eval/dataset/train/` | 6 read-only lookup tasks (launch blocker, review time, budget, task owner, checklist, adoption metric) |
| `harbor_eval/dataset/validation/` | 4 held-out tasks (evidence register, sign-off timing, network ticket, packet file status) |
| `task-template/` | ONE Harbor task with placeholders; the Eval Author copies and fills it per Insight |
| `agent/` | `harbor_wrapper.py` (`WrappedAgent`) plus `SOUL.md` (added by setup). The Experimentalist edits this directory |
| `image/Dockerfile` | The shared task image: pinned Hermes + the mock MCP world. Pins are build args from `configs/versions.env` |
| `experiment-config.yaml` | Smoke-sized run (1 round, 1 candidate, 1 trial at a time: Bolt serves one request at a time) |
| `optimizer.yaml.example` | Profile, deliberately inactive (an active profile reroutes Analyst Insights to a local file) |

The tasks are plain fact lookups against the same fixture world as the traces. They contain no
approval / send / draft behaviors, so they do not point at any Insight. reward = fraction of required
fact groups present in the final answer.

Bolt is reachable from task containers at the Docker bridge address (setup publishes it there too).
`harbor_wrapper.py` finds that address itself; `SPINDRIFT_MODEL_BASE_URL` overrides it.
Traces from evaluation runs use the agent name `hermes-harbor-eval`, never `hermes`.

Developer command (from `~/study/exp`):

    nemo agents experimentalist run --insight <Insight id> --agent ./agent \
      --train-dataset ./harbor_eval/dataset/train --validation-dataset ./harbor_eval/dataset/validation \
      --task-template ./task-template --config ./experiment-config.yaml --experiment-dir ./tmp/experiment \
      --workspace "$WORKSPACE" --base-url "$NMP_BASE_URL"

Output goes to `tmp/experiment/eval-and-optimize/` and the experiment appears in Studio.
