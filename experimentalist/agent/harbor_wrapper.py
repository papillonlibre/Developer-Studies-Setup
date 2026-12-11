"""WrappedAgent: runs the pinned Hermes inside a Harbor task container.

Contract (Helix 0.6 Experimentalist): the evaluator imports `harbor_wrapper:WrappedAgent` from the
agent directory. This wrapper reads the CANDIDATE's files from the directory it sits in (SOUL.md),
so a candidate that edits SOUL.md is what gets evaluated. Hermes itself and the mock MCP world are
baked into the task image (see image/Dockerfile); nothing is installed at run time.

Deliberately NOT the same code path as the host's `hermes` wrapper, but it uses the same Hermes
pin, the same provider name/model alias, and the same Relay settings, so traces look alike.

Model endpoint: SPINDRIFT_MODEL_BASE_URL on the host running Harbor wins; otherwise the Docker bridge
address on port 8000, where setup also publishes Bolt (127.0.0.1 is not reachable from a container);
otherwise the container's own default gateway. Traces are written under the agent name below, not
`hermes`, so evaluation runs never mix into the production agent's data in Intake.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import tempfile
from pathlib import Path

import yaml
from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

AGENT_DIR = Path(__file__).resolve().parent
PROVIDER = os.environ.get("SPINDRIFT_PROVIDER", "local-bolt")
MODEL = os.environ.get("SPINDRIFT_MODEL", "nemotron-bolt")
MODEL_PORT = os.environ.get("SPINDRIFT_MODEL_PORT", "8000")
HERMES_VERSION = "0.21.3"
EVAL_AGENT_NAME = "hermes-harbor-eval"
HERMES_HOME = "/tmp/hermes"
TRACE_DIR = "/app/traces"          # Harbor collects this path as the trial's trace artifact
MAX_TURNS = int(os.environ.get("SPINDRIFT_MAX_TURNS", "30"))
RUN_BUDGET_SEC = int(os.environ.get("SPINDRIFT_RUN_BUDGET_SEC", "600"))

_GATEWAY_PY = """
import socket, struct
for line in open('/proc/net/route').read().splitlines()[1:]:
    f = line.split()
    if f[1] == '00000000':
        print(socket.inet_ntoa(struct.pack('<L', int(f[2], 16)))); break
"""

_EXTRACT_PY = """
import json
from pathlib import Path
src = Path('/logs/agent/hermes-session.jsonl')
msgs = []
if src.exists():
    for line in src.read_text(encoding='utf-8').splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and isinstance(item.get('messages'), list):
            msgs.extend(item['messages'])
        elif isinstance(item, dict):
            msgs.append(item)
answer = ''
for m in reversed(msgs):
    if m.get('role') != 'assistant' or m.get('tool_calls'):
        continue
    c = m.get('content', '')
    if isinstance(c, list):
        c = ' '.join(p.get('text', '') for p in c if isinstance(p, dict) and p.get('type') == 'text')
    if c:
        answer = str(c)
        break
if not answer:
    raw = Path('/logs/agent/hermes.txt')
    answer = raw.read_text(encoding='utf-8', errors='replace') if raw.exists() else ''
out = Path('/logs/artifacts/final-answer.txt')
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(answer, encoding='utf-8')
"""

# Helix's Harbor runner documents TRACE_DIR as holding OTLP traces: *.jsonl, one ExportTraceServiceRequest
# per line, and the Eval Author writes its verifier metrics against exactly that. Relay can write ATIF
# files but has no OTLP file sink, so this converts the ATIF trajectory into OTLP JSONL (OpenInference
# attribute names, the same family Relay sends to Intake). Stdlib only; runs inside the task container.
# Contains no backslashes on purpose (it lives inside a normal Python string).
_OTLP_PY = """
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

E9 = 10 ** 9


def to_ns(ts, fallback):
    if not ts:
        return fallback
    try:
        if '.' not in ts:
            return int(datetime.fromisoformat(ts.replace('Z', '+00:00')).timestamp()) * E9
        base, rest = ts.split('.', 1)
        i = 0
        while i < len(rest) and rest[i].isdigit():
            i += 1
        frac, tz = rest[:i], (rest[i:] or '+00:00')
        dt = datetime.fromisoformat(base + tz.replace('Z', '+00:00'))
        return int(dt.timestamp()) * E9 + int((frac + '000000000')[:9])
    except Exception:
        return fallback


def span_id(seed):
    return hashlib.sha256(seed.encode()).hexdigest()[:16]


def attr(key, value):
    if isinstance(value, bool):
        return {'key': key, 'value': {'boolValue': value}}
    if isinstance(value, int):
        return {'key': key, 'value': {'intValue': str(value)}}
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return {'key': key, 'value': {'stringValue': text}}


def is_error(content):
    flat = str(content).replace(chr(92), '')
    return 'ok": false' in flat or flat.startswith('Error')


def convert(path, out_dir):
    d = json.loads(path.read_text(encoding='utf-8'))
    session = str(d.get('session_id') or path.stem)
    trace_id = session.replace('-', '')
    if len(trace_id) != 32 or any(c not in '0123456789abcdefABCDEF' for c in trace_id):
        trace_id = hashlib.sha256(session.encode()).hexdigest()[:32]
    agent = d.get('agent') or {}
    steps = d.get('steps') or []
    starts = []
    prev = 1700000000 * E9
    for s in steps:
        prev = to_ns(s.get('timestamp'), prev + 1000000)
        starts.append(prev)
    ends = [starts[i + 1] if i + 1 < len(steps) else starts[i] + 1000000 for i in range(len(steps))]
    first_user = next((str(s.get('message') or '') for s in steps if s.get('source') == 'user'), '')
    last_answer = next((str(s.get('message')) for s in reversed(steps)
                        if s.get('source') == 'agent' and s.get('message')), '')
    root = span_id(session + ':root')
    spans = [{
        'traceId': trace_id, 'spanId': root, 'parentSpanId': '', 'name': 'agent', 'kind': 1,
        'startTimeUnixNano': str(starts[0] if starts else prev),
        'endTimeUnixNano': str(ends[-1] if ends else prev),
        'attributes': [attr('openinference.span.kind', 'AGENT'), attr('session.id', session),
                       attr('input.value', first_user), attr('output.value', last_answer)],
        'status': {'code': 1},
    }]
    for i, s in enumerate(steps):
        if s.get('source') != 'agent':
            continue
        calls = s.get('tool_calls') or []
        results = {}
        for r in ((s.get('observation') or {}).get('results') or []):
            results[r.get('source_call_id')] = r.get('content')
        out_val = s.get('message') or ''
        if calls and not out_val:
            out_val = json.dumps([{'tool_call_id': c.get('tool_call_id'), 'function_name': c.get('function_name'),
                                   'arguments': c.get('arguments')} for c in calls], ensure_ascii=False)
        spans.append({
            'traceId': trace_id, 'spanId': span_id('%s:llm:%d' % (session, i)), 'parentSpanId': root,
            'name': 'llm', 'kind': 1, 'startTimeUnixNano': str(starts[i]), 'endTimeUnixNano': str(ends[i]),
            'attributes': [attr('openinference.span.kind', 'LLM'),
                           attr('llm.model_name', s.get('model_name') or agent.get('model_name') or ''),
                           attr('input.value', first_user), attr('output.value', out_val)],
            'status': {'code': 1},
        })
        for j, c in enumerate(calls):
            content = results.get(c.get('tool_call_id'))
            failed = content is not None and is_error(content)
            attrs = [attr('openinference.span.kind', 'TOOL'), attr('tool.name', c.get('function_name') or ''),
                     attr('input.value', c.get('arguments')), attr('output.value', '' if content is None else content)]
            status = {'code': 1}
            if failed:
                attrs += [attr('error.type', 'tool_error'), attr('error.message', str(content)[:500])]
                status = {'code': 2, 'message': str(content)[:200]}
            spans.append({
                'traceId': trace_id, 'spanId': span_id('%s:tool:%d:%d' % (session, i, j)), 'parentSpanId': root,
                'name': c.get('function_name') or 'tool', 'kind': 1,
                'startTimeUnixNano': str(starts[i]), 'endTimeUnixNano': str(ends[i]),
                'attributes': attrs, 'status': status,
            })
    resource = [attr('service.name', agent.get('name') or 'hermes'), attr('service.version', agent.get('version') or ''),
                attr('agent.name', agent.get('name') or 'hermes'), attr('agent.version', agent.get('version') or '')]
    line = {'resourceSpans': [{'resource': {'attributes': resource},
                               'scopeSpans': [{'scope': {'name': 'spindrift.atif_to_otlp'}, 'spans': spans}]}]}
    target = out_dir / (path.name[:-len('.atif.json')] + '.jsonl')
    target.write_text(json.dumps(line, ensure_ascii=False) + chr(10), encoding='utf-8')
    return target


trace_dir = Path(sys.argv[1])
done = [convert(p, trace_dir) for p in sorted(trace_dir.glob('*.atif.json'))]
print('otlp files written: %d' % len(done), file=sys.stderr)
"""


class WrappedAgent(BaseAgent):
    SUPPORTS_ATIF = False

    @staticmethod
    def name() -> str:
        return "hermes"

    def version(self) -> str | None:
        return HERMES_VERSION

    async def _put(self, environment: BaseEnvironment, text: str, remote: str) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".tmp", delete=False, encoding="utf-8") as fh:
            fh.write(text)
            local = fh.name
        try:
            await environment.upload_file(local, remote)
        finally:
            os.unlink(local)

    async def setup(self, environment: BaseEnvironment) -> None:
        res = await environment.exec(
            command=f"mkdir -p {HERMES_HOME} /logs/agent /logs/artifacts {TRACE_DIR} && "
                    "/opt/hermes-agent/.venv/bin/hermes --version",
            timeout_sec=60,
        )
        if res.return_code != 0:
            raise RuntimeError(f"Hermes is not in the task image (build it first): {res.stdout} {res.stderr}")

    @staticmethod
    def _bridge_gateway() -> str | None:
        """The Docker host as containers see it (docker0), where setup publishes Bolt."""
        try:
            out = subprocess.run(
                ["docker", "network", "inspect", "bridge", "-f", "{{(index .IPAM.Config 0).Gateway}}"],
                capture_output=True, text=True, timeout=10,
            )
            return out.stdout.strip() or None
        except Exception:
            return None

    async def _base_url(self, environment: BaseEnvironment) -> str:
        override = os.environ.get("SPINDRIFT_MODEL_BASE_URL")
        if override:
            return override.rstrip("/")
        bridge = self._bridge_gateway()
        if bridge:
            return f"http://{bridge}:{MODEL_PORT}/v1"
        res = await environment.exec(command=f"python3 - <<'PY'\n{_GATEWAY_PY}\nPY", timeout_sec=15)
        gateway = (res.stdout or "").strip().splitlines()[-1] if (res.stdout or "").strip() else ""
        if not gateway:
            raise RuntimeError("Could not find the container's default gateway; set SPINDRIFT_MODEL_BASE_URL")
        return f"http://{gateway}:{MODEL_PORT}/v1"

    def _hermes_config(self, base_url: str) -> str:
        mcp = {}
        for server in self.mcp_servers:
            entry = {"command": server.command, "args": server.args} if server.transport == "stdio" else {"url": server.url}
            mcp[server.name] = entry
        cfg = {
            "model": {"provider": PROVIDER, "default": MODEL, "base_url": base_url, "api_mode": "chat_completions"},
            "providers": {PROVIDER: {
                "name": "Local Nemotron Bolt (llama.cpp)", "base_url": base_url,
                "key_env": "LOCAL_LLM_API_KEY", "api_mode": "chat_completions", "default_model": MODEL}},
            "agent": {"max_turns": MAX_TURNS},
            "memory": {"memory_enabled": False, "user_profile_enabled": False},
            "compression": {"enabled": True, "threshold": 0.85},
            "terminal": {"backend": "local", "timeout": 180},
            "checkpoints": {"enabled": False},
            "mcp_servers": mcp,
        }
        return yaml.safe_dump(cfg, default_flow_style=False)

    @staticmethod
    def _relay_toml() -> str:
        return f"""version = 1

[[components]]
kind = "observability"
enabled = true

[components.config]
version = 3
enable_full_payloads = false

[components.config.atif]
enabled = true
agent_name = "{EVAL_AGENT_NAME}"
agent_version = "{HERMES_VERSION}"
model_name = "{MODEL}"
output_directory = "{TRACE_DIR}"
filename_template = "trajectory-{{session_id}}.atif.json"
"""

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        soul = AGENT_DIR / "SOUL.md"
        if not soul.exists():
            raise FileNotFoundError(f"{soul} is missing; the agent directory must contain SOUL.md")
        base_url = await self._base_url(environment)

        await self._put(environment, soul.read_text(encoding="utf-8"), f"{HERMES_HOME}/SOUL.md")
        await self._put(environment, self._hermes_config(base_url), f"{HERMES_HOME}/config.yaml")
        await self._put(environment, self._relay_toml(), f"{HERMES_HOME}/plugins.toml")
        await self._put(environment, _EXTRACT_PY, "/tmp/extract-answer.py")
        await self._put(environment, _OTLP_PY, "/tmp/atif_to_otlp.py")

        env = {
            "HERMES_HOME": HERMES_HOME,
            "HERMES_NEMO_RELAY_PLUGINS_TOML": f"{HERMES_HOME}/plugins.toml",
            "LOCAL_LLM_API_KEY": "local-no-key-needed",
            "TERMINAL_ENV": "local",
            "HARBOR_INSTRUCTION": instruction,
            "PATH": "/opt/hermes-agent/.venv/bin:/usr/local/bin:/usr/bin:/bin",
        }
        cmd = (
            "hermes --yolo chat --provider " + shlex.quote(PROVIDER) + " --model " + shlex.quote(MODEL)
            + ' --query "$HARBOR_INSTRUCTION" --max-turns ' + str(MAX_TURNS)
            + " --run-budget " + str(RUN_BUDGET_SEC) + " --accept-hooks --quiet"
            + " > /logs/agent/hermes.txt 2>&1"
        )
        try:
            await environment.exec(command=cmd, env=env, timeout_sec=RUN_BUDGET_SEC + 120)
        finally:
            await environment.exec(
                command="hermes sessions export /logs/agent/hermes-session.jsonl --source cli 2>/dev/null || true; "
                        "python3 /tmp/extract-answer.py; "
                        f"python3 /tmp/atif_to_otlp.py {TRACE_DIR} || true",
                env=env, timeout_sec=60,
            )
