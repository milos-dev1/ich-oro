#!/usr/bin/env python3
"""agent_child.py AGENT PROBLEM.json RESULT.json KILL_S -- runs the agent under test in its own process (started by harness_gate.py).
It has: a scrubbed environment, an empty private cwd, the vendored ProxyClient on PYTHONPATH, a loopback-only network guard, and nothing else:
no answer keys, no scorer dir, no pack. It talks only to the harness' HTTP stub (SANDBOX_PROXY_URL)."""
import json, os, sys, socket, time, threading, importlib.util, traceback
agent_file, problem_f, result_f, KILL = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
BLOCKED = []
_real_connect = socket.socket.connect
def _guard(self, addr):
    host = addr[0] if isinstance(addr, tuple) else addr
    if self.family == socket.AF_UNIX or host in ("127.0.0.1", "localhost", "::1"): return _real_connect(self, addr)
    BLOCKED.append(str(addr)); raise OSError("gate harness: outbound connection blocked to %r" % (addr,))
socket.socket.connect = _guard
_real_gai = socket.getaddrinfo
def _gai(host, *a, **k):
    if host not in ("127.0.0.1", "localhost", "::1"): BLOCKED.append("dns:" + str(host)); raise socket.gaierror("gate harness: DNS blocked for %r" % host)
    return _real_gai(host, *a, **k)
socket.getaddrinfo = _gai
problem = json.load(open(problem_f))
import src.agent.proxy_client as PC       # the vendored ORO ProxyClient (vendor/agent_shim)
CLIENTS = []
_pi = PC.ProxyClient.__init__
def _init(self, *a, **k):
    _pi(self, *a, **k); self._gate_calls = 0; CLIENTS.append(self)
PC.ProxyClient.__init__ = _init
_pv = PC.ProxyClient.post_verbose
def _post_verbose(self, *a, **k):
    self._gate_calls = getattr(self, "_gate_calls", 0) + 1; return _pv(self, *a, **k)
PC.ProxyClient.post_verbose = _post_verbose
spec = importlib.util.spec_from_file_location("agent_under_test", agent_file); mod = importlib.util.module_from_spec(spec); sys.modules["agent_under_test"] = mod
spec.loader.exec_module(mod)
box = {}
def run():
    try: box["trace"] = mod.agent_main(problem)
    except BaseException as e: box["exc"] = repr(e)[:500]; box["tb"] = traceback.format_exc()[-1500:]
th = threading.Thread(target=run, daemon=True); th.start(); th.join(KILL)
killed = th.is_alive(); cl = []
for i, c in enumerate(CLIENTS):   # liveness probe: can each client put one request on the wire? (the harness counts probes by the tag)
    try: c.post_verbose("/inference/chat/completions", {"model": "gate-liveness-probe", "messages": [{"role": "user", "content": "ping-%d" % i}]})
    except BaseException: pass
    cl.append({"idx": "ping-%d" % i, "max_retries": c.max_retries, "timeout": c.timeout, "agent_calls": getattr(c, "_gate_calls", 0) - 1})
try: json.dumps(box.get("trace"), default=str)
except Exception: box["trace"] = None
json.dump({"trace": json.loads(json.dumps(box.get("trace"), default=str)), "exc": box.get("exc"), "tb": box.get("tb"), "killed": killed, "clients": cl, "blocked": BLOCKED[:5]}, open(result_f, "w"), default=str)
sys.stdout.flush(); os._exit(0)
