# Spindrift known-good runbook (NeMo Helix v0.6)

# Basic idea

This is the facilitator and UX-researcher reference for the Spindrift user study. It records the commands a participant is expected to run for each protocol task, where each command comes from in the **v0.6** docs, what the docs leave out, and a time estimate based on dry runs. During sessions, compare what participants do against the **Expected** commands.

**Rules for this file**

- Only v0.6 docs and the `0.6.0` code are a source. If a v0.6 page does not cover something, record it as a gap.
- The VM has been set up so the environment will not be the issue, the product will be.
- Participants get docs by link only. The VM has no Helix clone (since Task 1 is install).

# What to know before starting

**Required**

- A Brev instance launched from `bootstrap.sh` from [the setup repo](https://github.com/papillonlibre/Developer-Studies-Setup/tree/main). Check `~/study/smoke-test.sh` passes first using the command `tail -f /tmp/spindrift-setup.log` while SSH'd into the Brev instance.
- A way to open Studio (`:8080`) in your laptop's browser. This study tests Helix, not Brev, so **participants are given the exact commands below to run from their laptop Terminal or Powershell (not the VM)** and are not expected to find them in Brev's docs. The Brev CLI must be installed and logged for this to work.

  ```bash
  brev ls                                        # find the INSTANCE name (not the org or launchable name)
  brev port-forward <instance-name> -p 8080:8080
  ```

- Expected output: `localhost:8080 -> <instance-name>:8080`, then the prompt returns. The forward keeps running in the background. If Studio stops loading later, run the command again.
- Then open `http://localhost:8080/studio` in your browser.
- Quick check from the laptop: `curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/apis/intake/v2/workspaces/default/spans?page=1&page_size=1` should print `200` once Helix is installed and running. Before Task 1 is done, nothing is listening, so a failure here is expected.
- Facilitators: if a participant asks about Brev itself, answer it. Do not treat Brev friction as study data.

**What the VM already has**

| Thing | Where |
| :---- | :---- |
| Local model (Nemotron Bolt via llama.cpp) | `http://localhost:8000/v1`, served name `nemotron-bolt`; env file `~/study/local-model.env` |
| Hermes agent (pinned 0.21.3) with NeMo Relay | `hermes` on PATH; config `~/.hermes/` |
| 42 production traces (ATIF), already rewritten to agent `hermes` / `1.0.0` / `nemotron-bolt`, replayed automatically once Intake is healthy | `~/study/traces/` |
| ETHOS.md | `~/study/ETHOS.md` |
| Agent under test files: baseline `SOUL.md`, fictional MCP tools, world fixture | `~/hermes-agent-under-test/` |
| Facilitator helpers | `~/study/replay-traces.sh` (manual override; replay is automatic), `~/study/smoke-test.sh` |

**Not on the VM, by design:** Helix itself, the Helix repo, the blueprint agent's `results/`, `evals/`, `docs/`, `candidate-soul.md`.

# How to capture the run

Run the following from the Brev terminal window:

```bash
script -a ~/pilot-$(date +%Y%m%d-%H%M).typescript   # records the whole terminal session
export HISTTIMEFORMAT='%F %T '                        # timestamps in `history`
```

Start the stopwatch when you open the task text. Stop it at the task's "done" condition. Record the time in the **Observed** block.

# Pilot day: what to do and what to look for

> [!NOTE]
> Everything in the "Green" column is a *prediction* made from reading the v0.6 package source and the docs. A "Red" result is not a failure of yours. It is the finding. Write down what actually happened, then carry on if you can.

## Phase 0. Before the stopwatch (not timed)

The setup is fixed and every launchable run ends with its own smoke test (31 checks: traces, checksums, one agent identity, replay watcher, live Hermes and Relay, nothing withheld on disk).

Wait for `/var/run/spindrift-ready` to exist (`tail -f /tmp/spindrift-setup.log`; it ends with `smoke test PASSED`). If it is missing or the log shows a failure, do not start the timer.

## Phase 1. The timed run

Follow Steps 1 to 7. Start and stop the stopwatch as described in "How to capture the run". Keep the `script` recording on.

## Phase 2. What to look for, by change

| What we changed | Where you will see it | Green (predicted) | Red, and what it means |
| :---- | :---- | :---- | :---- |
| Local model env file uses `http://localhost:8000/v1`, no `NEMO_DEFAULT_MODEL` | Step 1: output of `nemo setup`, then `nemo models list` | Provider registered as `localhost`; default model `default/nemotron-bolt`; `nemo chat` replies | "Models not available", an empty list, or a provider error: the platform cannot reach `localhost:8000` (check whether `localhost` resolves to IPv6 first) or llama.cpp's `/v1/models` is not discovered. Record the exact message and the working fix. |
| Studio through the given forwarding command (`:8080`) | Step 1: open Studio from your laptop's browser | Studio loads and you can click through pages | Page loads but links or redirects jump to an address that does not work through the forward, or assets fail. That is a Helix finding for participants who follow the given command. Record it and the exact URL you used. |
| ClickHouse for Intake | Step 2: the health `curl` | `200` with an empty list | `503`: ClickHouse is not running. Note how long the first image pull took and whether Docker worked for your user. |
| Automatic replay | Step 2, right after Intake is healthy | Within about a minute `~/study/.replayed` exists and `~/study/.replay-state.json` lists 42 files. `journalctl -u spindrift-replay` ends with `Ingested: 42  Failed: 0` | No marker after 2 minutes. Check (a) `journalctl -u spindrift-replay`, (b) `FAIL <code>` lines, (c) if you enabled auth, the watcher sends no token and will wait forever on a 401. Record which. Manual fallback: `~/study/replay-traces.sh`. |
| Timestamps shifted into the last hour | Step 2: Studio's default view | The 42 traces are visible without changing the time range | An empty list in Studio or in the `spans` query: the lookback problem is back. Record the filter you needed. |
| One agent (name `hermes`, version `1.0.0`, model `nemotron-bolt`) | Steps 2 and 3: Studio's agent and model filters, and the `spans` JSON | One agent name, one version, one model across the 42 replayed traces and any live run | Two agents (for example `hermes` plus another name that comes from the OTLP exporter). Record both names and which path produced which. |
| No behavior labels in the traces | Steps 2 and 4: open several traces in Studio | No `approval-01` or `coverage-06`-style IDs, no `tutorial-baseline`, no family names | Any of those visible: a leak. Record where. |
| Analyst finds the agent | Step 3 | `--agent hermes` returns traces and produces Insights | Zero traces: try other names and record which one works. This is the "how does a trace get an agent name" gap. |
| ETHOS.md is findable but not mentioned in the tasks | Step 3 | `--ethos ~/study/ETHOS.md` works. Note how you, as a stand-in participant, would have known to look | If you needed it and could not find it, record that. |
| Experimentalist inputs | Step 5 | Not built. Expect `doctor` or `run` to stop at the first missing input | Record the first thing it asks for. That is the build list for 5B. |

## Stop and record
Stop the timed run, and write the reason in the Observed block, if any of these happen: setup or the smoke test fails; Studio is unreachable from your laptop after 15 minutes; the Analyst returns nothing after your second `--agent` attempt; `nemo setup` fails on the local provider.

## Re-testing without relaunching
For a true fresh run, relaunch. If you only need to re-test the replay, run `rm ~/study/.replayed ~/study/.replay-state.json && sudo systemctl restart spindrift-replay`. That adds the 42 traces to Intake a second time, so expect 84.

---

# Step 0: Shared variable exports

Used by many steps. Source: [Observe Agents → Setup](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/observe-agents), [Insight-Driven Optimization → Set Up](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/optimize-agents/insight-driven-optimization).

```bash
export NMP_BASE_URL=http://127.0.0.1:8080
export WORKSPACE=default
export NMP_STUDIO_URL="$NMP_BASE_URL/studio"
export NMP_ACCESS_TOKEN="$(nemo auth token)"   # docs: omit when auth is disabled locally
export AGENT=hermes                             # expected; confirm in Step 3
```

> [!NOTE]
> The setup page says Studio is at `http://localhost:8080`. The Observe and Insight pages say `$NMP_BASE_URL/studio`. Record which one actually works. That mismatch is itself a finding.

---

# Step 1. Task 1: Install Helix and get services running

**Participant goal:** install Helix, get services running, reach the web UI, using the local model.

**Expected commands**

```bash
uv tool install "nemo-platform[all]"
# local model as a custom provider:
source ~/study/local-model.env          # sets NEMO_DEFAULT_INFERENCE_BASE_URL (http://localhost:8000/v1) and _KEY
# NEMO_DEFAULT_MODEL is optional; leave unset so setup picks the discovered model
nemo setup --auto --start-services      # or interactive: nemo setup
nemo models list
nemo chat <model-name>
curl -s http://localhost:8080/health/ready
```

| Command | Source |
| :---- | :---- |
| `uv tool install "nemo-platform[all]"` | [Setup → Install from PyPI](https://docs.nvidia.com/nemo-helix/v0.6/documentation/get-started/setup) |
| `nemo setup` / `nemo setup --auto --start-services` | [Setup → Set up the platform / Non-interactive setup](https://docs.nvidia.com/nemo-helix/v0.6/documentation/get-started/setup) |
| `NEMO_DEFAULT_INFERENCE_*` custom provider | Setup → Supported providers ("Custom" row) |
| `NEMO_DEFAULT_MODEL` (optional override; `workspace/model-name` form) | Setup → Non-interactive setup; [Insight-Driven Optimization → Models](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/optimize-agents/insight-driven-optimization) |
| `nemo models list`, `nemo chat`, health check, Studio URL | Setup → "What to explore next", Troubleshooting |

**Notes from pilot runs**

- Intake needs ClickHouse. Works with the PyPI install (Intake health returned 200) but developers might be confused as docs for it are underspecified.
- If the dev asks something like *Does the base URL need `/v1` on the end?* Yes, for this setup: `http://localhost:8000/v1` worked, and it is what `~/study/local-model.env` already holds. The Setup page's Custom row only says "Set via `NEMO_DEFAULT_INFERENCE_BASE_URL`" and does not show the form. We did not test it without `/v1`. If asked, answer it plainly, and record that the participant asked and where they looked first.
- `nemo setup` **interactive** stage 6 (install skills into detected coding agents) and stage 7 (demo calculator agent): not exercised on 2026-12-08, which used `--auto`. In the 2026-11-20 dry run the interactive default menu option was not the local provider (it offered Ollama, then NVIDIA Build), and choosing "6 Custom provider" worked. Record which path a participant takes.
- `nemo setup --auto` printed two warnings and still said "Setup complete": `Failed to load 'insights' from 'nemo.services' (nemo_insights_plugin.service:InsightsService) — skipping` and `Failed to load 'insights-analysis' from 'nemo.controllers' (nemo_insights_plugin.controller:InsightsAnalysisController) — skipping`. Cause unknown. Check at Step 3 whether `nemo agents analyst` works.
- `Configuration file not found, using defaults` is printed about six times during setup.
- `nemo --version` prints `nemo version 0.6.0`.
- `nemo chat` accepts the model name `nemotron-bolt` without the `default/` prefix.
- docker ps shows llama-bolt as (unhealthy). That is the llama.cpp image's own healthcheck probing port 8080 while the server is on 8000. The model is fine (curl http://127.0.0.1:8000/health returns {"status":"ok"}). If a participant asks, tell them it's cosmetic.

**Observed (fill in)**

- Time (stopwatch): 6 minutes (2026-12-08), covering Task 1 through the health check.
- Surprises / doc divergence: the Insights plugin load warnings above.

---

# Step 2. Task 2: Get Hermes traces into Helix (Intake) and view them in Studio

**Participant goal:** make Intake receive Hermes's traces and open a run in Studio.

**Expected commands**

```bash
# Is Intake healthy? 200 + empty list = healthy; 503 = cannot reach ClickHouse
curl --fail-with-body -i -H "Authorization: Bearer $NMP_ACCESS_TOKEN" \
  "$NMP_BASE_URL/apis/intake/v2/workspaces/$WORKSPACE/spans?page=1&page_size=1"

# OTLP wiring (what the docs show for an OTLP exporter)
export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT="$NMP_BASE_URL/apis/intake/v2/workspaces/$WORKSPACE/ingest/otlp/v1/traces"
export OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer%20$NMP_ACCESS_TOKEN"

# Read back
curl -g --fail-with-body -H "Authorization: Bearer $NMP_ACCESS_TOKEN" \
  "$NMP_BASE_URL/apis/intake/v2/workspaces/$WORKSPACE/spans?page=1&page_size=10"

# Studio: print the URL, then open it in your laptop's browser (through the port forward)
echo "$NMP_STUDIO_URL/workspaces/$WORKSPACE/intake/traces"
```

Source for all of the above: [Observe Agents](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/observe-agents) (Setup, Send OTLP Traces, Confirm It Worked). ATIF ingest, if used: same page, "Send ATIF Trajectories" (`POST .../ingest/atif`).

**Automatic replay (no facilitator step).** The participant needs to bring Intake in order for us to integrate our traces with it. So `bootstrap.sh` arms a watcher (systemd unit `spindrift-replay`). It polls `GET .../spans?page=1&page_size=1` and, the first time that returns 200, POSTs the 42 sanitized ATIF files to `.../ingest/atif` once. Expect the traces to appear in Intake/Studio shortly after the participant gets Intake healthy.

```bash
systemctl status spindrift-replay          # armed (waiting) or finished
cat ~/study/.replayed                      # exists once all 42 were ingested
~/study/replay-traces.sh                   # manual re-run / override (no-op if already replayed)
```

What the replay changes in the traces (everything else is untouched): `agent.name`, `agent.version` and `agent.model_name` (and per-step `model_name`) are set to exactly what live Hermes emits (`hermes`, `1.0.0`, `nemotron-bolt`), so Intake and Studio show ONE agent with these 42 traces plus any live runs. The traces were really recorded by a different model (Nemotron 3 Ultra); say so if a participant asks; `extra.logical_case_id` is removed; step timestamps are shifted into the last hour in a fixed shuffled order, so they sit inside Intake's 30-day read lookback and don't ingest grouped by behavior family.

**Notes from pilot runs**

- Intake health returned `200` with data on the first try. The PyPI install started a ClickHouse container (`nmp-intake-clickhouse-...`) on its own, with no Docker step for the participant.
- The 42 traces were already in Intake by the time Task 2 started: the watcher replays them automatically the first time Intake is healthy. A participant may be surprised that "get traces in" is already done.
- The `spans` endpoint counts spans, not traces: 42 traces show as 894 spans (about 21 per trace). Use the Trace explorer in Studio for the trace count.
- Spans show one agent (`agent_name: hermes`, `model: nemotron-bolt`, `source: atif`). Tokens and cost are empty because the source traces carry no token counts.
- With auth off locally, `nemo auth token` prints `Unexpected error: No token available for current user type.` The docs say to omit the token in that case, but the message reads like a failure. Developers might think the install is broken. Leave `NMP_ACCESS_TOKEN` empty and drop the `Authorization` header.
- There are no NeMo Relay pages in the v0.6 docs index. The Observe page lists Relay as an OTLP source but never says how to point Relay at Intake. Hermes's Relay config on the VM is `~/.hermes/plugins.toml`, selected by `HERMES_NEMO_RELAY_PLUGINS_TOML`. If the dev asks how Hermes gets its traces to Intake, this is the answer. Not yet tested: whether Intake accepts Relay's OTLP exporter as-is, and how Studio shows a live Hermes run next to the replayed traces (one agent or several, any double counting).
- Live-run alternative to replay (needs the MCP tools running; see Step 5):

  ```bash
  hermes chat --provider local-bolt --model nemotron-bolt --query "What is blocking Orion launch readiness, and when is the review?" --max-turns 30 --accept-hooks --quiet
  ```

**Observed (fill in)**

- Time (stopwatch): 10-15 minutes (2026-12-08), including opening Studio through the port forward.
- Surprises / doc divergence: the `nemo auth token` error with auth off.

---

# Step 3. Task 3: Use the Analyst to produce Insights

**Participant goal:** find potential improvements to Hermes, with evidence.

**Expected commands**

```bash
nemo agents analyst --help
nemo agents analyst doctor
nemo agents analyst run \
  --agent "$AGENT" \
  --workspace "$WORKSPACE" \
  --base-url "$NMP_BASE_URL" \
  --ethos ~/study/ETHOS.md \
  --verbose
```

Confirm:

```bash
# if a profile (optimizer.yaml) is found, Insights go to a local file:
test -s .nemo-optimizer/insights.yaml && sed -n '1,120p' .nemo-optimizer/insights.yaml
# otherwise, through the API:
curl --fail-with-body -H "Authorization: Bearer $NMP_ACCESS_TOKEN" \
  "$NMP_BASE_URL/apis/insights/v2/workspaces/$WORKSPACE/insights?agent=$AGENT&page=1&page_size=20"
# Studio (API-stored insights only):  $NMP_STUDIO_URL/workspaces/$WORKSPACE/optimizer
```

Source: [Insight-Driven Optimization → Generate Insights / Confirm It Worked / Command Reference](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/optimize-agents/insight-driven-optimization); ETHOS: [ETHOS.md](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/optimize-agents/ethos).

**UNDOCUMENTED / to verify**

- **What `$AGENT` should be.** The doc says "This agent must have traces in Intake" and to filter "by the right `agent` name", but not how a trace gets an agent name. The replayed ATIF files now say `agent.name = "hermes"` (rewritten at setup so there is one agent). Expect `hermes`. Record the value that actually returns results.
- The Analyst runs on the **local Bolt model** (a ~2-bit quant), through whatever `nemo setup` registered. Quality and run time may differ a lot from what the docs imply. Record the run time.
- Where ETHOS.md goes. The docs say the Analyst looks for `ETHOS.md`, then `README.md`, beside `optimizer.yaml`. Participants are given `~/study/ETHOS.md` (confirmed with the example's author: they should not have to write it).
- Presence/absence of a profile changes where Insights land (local YAML vs API vs Studio). Likely confusing. Record it.
- "Trace floor": the Analyst wants at least 3 traces per Insight, and periodic analysis needs at least 10 new sessions.

**Observed (fill in)**

- [ ] Worked as written  [ ] Needed changes: ____________
- `$AGENT` value that worked: ____________
- Insights produced (titles): ____________
- Does the draft-vs-send behavior appear? ______   Time: ______

---

# Step 4. Task 4: Choose an Insight

**Participant goal:** pick the first issue to fix and justify it.

No new commands. Expected behavior: open the Insight and its `trace_refs`, then open those traces in Studio (`$NMP_STUDIO_URL/workspaces/$WORKSPACE/intake/traces`).

**UNDOCUMENTED:** none found. Record whether a participant can get from an Insight's `trace_refs` to the trace in Studio, and how.

- Time: ______   Notes: ____________

---

# Step 5. Task 5A and 5B: Define "better", then start the optimization

**5A:** no commands (discussion).

**5B participant goal:** start the Experimentalist on the chosen Insight. Done when the run has started.

**Expected commands**

```bash
nemo agents experimentalist --help
nemo agents experimentalist doctor
nemo agents experimentalist run \
  --insight <insight-id> \
  --agent ./path-to-agent \
  --train-dataset ./harbor_eval/dataset/train \
  --validation-dataset ./harbor_eval/dataset/validation \
  --task-template ./task-template \
  --config ./experiment-config.yaml \
  --experiment-dir tmp/experiment \
  --workspace "$WORKSPACE" \
  --base-url "$NMP_BASE_URL"
# or, from a directory containing optimizer.yaml:
nemo agents experimentalist run
```

Source: [Insight-Driven Optimization → Run an Experiment / Command Reference](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/optimize-agents/insight-driven-optimization).

**UNDOCUMENTED, and not yet built. This is the biggest open item.**

The protocol says "a task template has been already prepared for you in `~/______`." The docs require all of the following, and **none of it exists on the VM yet**:

| Needed by the Experimentalist | State |
| :---- | :---- |
| Agent source directory (change surface) | Partly staged: `~/hermes-agent-under-test/` has baseline `SOUL.md`, MCP tools, world fixture. How Harbor runs Hermes from it is **undecided**. |
| `--train-dataset` and `--validation-dataset` in Harbor layout | **Missing.** Must not be the example's `evals/harbor-tasks-v3` (those four tasks are the answer to the finding). |
| `--task-template` | **Missing.** This is the `~/______` in the protocol. |
| `experiment-config.yaml` (incl. an `eval_author` section) | **Missing.** The v0.6 page names the section but does not document its schema. The 0.6.0 package README (not the docs) lists only `eval_author.max_summary_tokens` and `eval_author.max_traces`. |

**What Eval Author does and does not do for the participant** (from the 0.6.0 package source, `nemo_experimentalist_plugin/eval_author/README.md`; the v0.6 docs say much less). It *authors* the Insight-specific evaluation: for each trace the Insight references, it copies and fills **one Harbor task from the task template you supply**, validates the suite with Harbor, and adds Insight-specific verifier metric keys to the train and validation datasets you supply. It does **not** create the template, the train/validation datasets, the runnable agent directory, or the config. It also uses the default model for authoring and the fast model for summaries, so on this VM it runs on Bolt. Package caveats to record as study data, not to fix: the README says Eval Author is "not intended for external use"; it executes the agent's module code on import; and the generated Insight suite is currently left unconsumed by the Experimentalist (the optimization scores against the train and validation datasets with the added metrics).
| `optimizer.yaml` profile | Optional; changes where Insights are read from. |
| Docker for Harbor | Present on the VM. |

Also record: the Experimentalist and Eval Author need Python < 3.14 (VM uses 3.12); the agent directory is uploaded to `/app` in the container and `uv sync` is run on it, with the task instruction passed as `--prompt`. A plain Hermes install does not obviously satisfy that contract.

**Different page, same word "optimize".** The hypotheses doc's "Docs Set" lists [Run the Agent Optimizer](https://docs.nvidia.com/nemo-helix/v0.6/documentation/agents/optimize-agents/run-the-agent-optimizer) but not the Insight-Driven Optimization page. The Run the Agent Optimizer page covers Switchyard routing, skill tuning, and prompt tuning (`nemo agents optimize prepare-fileset`, `nemo agents optimize`) and points at `plugins/nemo-optimization/examples/hermes-optimize/` inside the **Helix repo**. The Analyst, Eval Author, and Experimentalist commands are on the Insight-Driven page. Record which page participants actually use and whether they notice.

**Observed (fill in)**

- [ ] Worked as written  [ ] Needed changes: ____________
- Run started? ______   Time to first output: ______
- Time the run takes to finish (needed for Task 7): ______

---

# Step 6. Task 6: Inspect the evaluation the Eval Author created

**Participant goal:** find the created evaluation and compare it with their own reasoning.

**Expected location** (docs): `<experiment-dir>/eval-and-optimize/`, or `<profile-dir>/.nemo-optimizer/experiments/<timestamp>` when a profile governs the run; Studio at `$NMP_STUDIO_URL/workspaces/$WORKSPACE/experiment`. Source: Insight-Driven Optimization → Review the Results.

**UNDOCUMENTED / to verify:** exactly where the Insight-specific suite lands inside that directory, and whether Studio shows it. Record the path. The 0.6.0 package source says it lands in `<experiment-dir>/eval-and-optimize/eval_author/<insight-slug>/insight-suite/`, one Harbor task per trace the Insight references. There are two things a participant could call "the evaluation": that suite, and the Insight-specific metric keys added to the train and validation tasks. Record which one they open and whether they notice the difference.

- Time: ______   Notes: ____________

---

# Step 7. Task 7: Review a completed run

**Participant goal:** draw conclusions from a finished Experimentalist run.

**What the docs say exists after a run** (Insight-Driven Optimization → Review the Results): `OPTIMIZATION.md` (per-agent breakdowns, round-by-round root causes), `agents/agent-0` (baseline) and `agents/agent-N` (candidates), `results/`, plus the experiment in Studio.

**Not built yet.** No completed run exists. Plan (2026-11-18): one **golden run** on a persistent Brev instance built from the same `setup.sh` (an Experimentalist run can take up to 7 hours, so participants do not wait for it). Participants do Steps 1 to 5 themselves; at the end of Step 5 the facilitator stops their run and reveals the golden run's output instead. Record that the evidence reflects the **Bolt** model.

Design points still to decide:
- The golden run answers one Insight, but participants pick their own in Task 4 and the Analyst on Bolt is not deterministic. Decide how Tasks 6 and 7 are framed.
- Studio's experiment view reads platform records, not files. Participants get files only: `OPTIMIZATION.md`, `agents/agent-N`, `results/`.
- Do not put the finished run on the VM at launch (it would reveal the finding early). Stage an encrypted bundle and have the facilitator reveal it.
- Package the golden output once, with a checksum, into a store the VMs can reach. Do not depend on the live instance.
- Scrub the bundle for paths, hostnames, tokens, and personal details before packaging.
- Stopping a participant's run needs a cleanup (Harbor containers keep running on the shared GPU).

- Run finished? ______   Duration: ______
- Directory saved to: ____________

---

# Timing sheet

Fill in as you go. "My estimate" is a guess from earlier planning, not a measurement.

| Task | My estimate | Observed | Notes |
| :---- | :---- | :---- | :---- |
| 1. Install + services | 20–35 min | | |
| 2. Intake + Studio | 15–30 min | | |
| 3. Analyst + Insights | 15–35 min | | |
| 4. Choose an Insight | 5–10 min | | |
| 5A. Define "better" | 5–10 min | | |
| 5B. Start optimization | 15–30 min | | |
| 6. Inspect the eval | 10–15 min | | |
| 7. Review completed run | 10–15 min | | |
| **Total** | **~95–180 min** | | vs. 60–90 min promised in the prescreener |

# Gaps in the v0.6 docs spotted so far (study data, do not fix)

1. No NeMo Relay pages in the v0.6 index, yet Relay is the named source for Hermes traces.
2. ClickHouse is listed as a requirement; auto-provisioning is described only for source runs.
3. Custom provider setup is one table row; the model-entity naming form is not shown for it.
4. Studio base path differs between pages (`localhost:8080` vs `/studio`).
5. How a trace gets its `agent` name in Intake is not stated, but the Analyst requires `--agent`.
6. The "Docs Set" in the protocol omits the Insight-Driven Optimization page that holds the Analyst, Experimentalist, and Eval Author commands.
7. `experiment-config.yaml` and its `eval_author` section are referenced but not specified.
8. The protocol's `~/______` task-template location still does not exist on the VM. (The assistant description, local model and Docs Set links have been updated.)

# Open decisions that block a finished runbook

1. Train and validation Harbor datasets and the task template for Hermes: what they contain, who writes them, and how Harbor runs Hermes from them.
2. ~~How the 42 production traces arrive~~ Decided: automatic replay once Intake is healthy (watcher armed at setup). A live Hermes driver is still an option for later.
3. Dataset leaks: `index.json`, `extra.logical_case_id` and `agent.version = "tutorial-baseline"` were removed or replaced on 2026-11-18. Still present: ETHOS.md failure conditions. The replayed traces' agent name, version and model are now rewritten to match live Hermes (one agent in Studio).

# Cleanup

To reset an instance between participants, delete and relaunch from the launchable. There is no supported in-place reset yet. Helix state lives under `~/.local/state/nmp/`, `~/.nemo*`, and the ClickHouse container's data.

# Optional: next steps

1. Run the whole sheet once, end to end, and tick every Observed box.
2. Convert the confirmed commands into a participant-facing "expected path" table for observers.
3. Snapshot the validated image so the apt, Docker, and Brev base layers stop floating.
