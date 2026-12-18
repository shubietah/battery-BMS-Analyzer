"""battery-BMS-Analyzer — custom test scripts (read / log sequences) with a deliberately small API.

A script is a short Python file that gets ONE object, `pack`, and nothing else useful:
    pack.read("Voltage") | pack.read(0x09)   -> int   standard SBS word read (names from the Registers tab)
    pack.read_block(0x21)                    -> bytes (DIY bridge v3+ only)
    pack.log("text")                         -> appears in the Custom script log
    pack.sleep(seconds)                      -> wait (max 60 s per call, stops when you press Stop)
    pack.action("unseal"|"fullaccess"|"seal"|"reset"|"pfclear")
                                             -> the app's own documented action: asks YOU to confirm every time, needs the
                                                authorised-servicing box, uses the keys typed under Device Control,
                                                writes only ManufacturerAccess (0x00) and reads the result back. Max 3 per run.
    pack.stop_requested                      -> True after Stop
There is no raw register write, no raw SMBus access, and no key-reading function.

HONEST LIMIT: this is a guard rail for YOUR OWN scripts, not a security boundary against hostile code. It runs in-process with
a whitelist of imports (math, statistics, time, json, re, collections), no open/exec/eval/getattr, no underscore attributes,
a step limit and a time limit. Do not run scripts you did not read. An OS-level sandbox (no network / no files) is not
provided by this app; if you need one, run the whole app under your OS's sandbox.
"""
import ast
import builtins
import sys
import threading
import time

import bms_sbs as sbs

ALLOWED_IMPORTS = {"math", "statistics", "time", "json", "re", "collections"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals", "locals", "vars",
                "dir", "input", "breakpoint", "memoryview", "help", "exit", "quit", "type", "super", "object"}
ACTIONS = ("unseal", "fullaccess", "seal", "reset", "pfclear")
MAX_ACTIONS = 3
MAX_STEPS = 2_000_000
MAX_SECONDS = 600
SAFE_BUILTINS = ["abs", "all", "any", "bool", "bytes", "chr", "dict", "divmod", "enumerate", "filter", "float", "format",
                 "hex", "int", "isinstance", "len", "list", "map", "max", "min", "oct", "ord", "pow", "print", "range",
                 "repr", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip", "bin", "True", "False", "None",
                 "Exception", "ValueError", "RuntimeError", "KeyError", "IndexError", "TypeError", "StopIteration",
                 "ZeroDivisionError", "ArithmeticError"]


class ScriptError(Exception):
    pass


def validate(source):
    """Raise ScriptError (with a line number) for anything outside the allowed subset."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        raise ScriptError("syntax error line %s: %s" % (e.lineno, e.msg))
    for n in ast.walk(tree):
        ln = getattr(n, "lineno", "?")
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    raise ScriptError("line %s: import %s is not allowed (allowed: %s)" % (ln, a.name, ", ".join(sorted(ALLOWED_IMPORTS))))
        elif isinstance(n, ast.ImportFrom):
            if n.level or (n.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                raise ScriptError("line %s: import from %s is not allowed" % (ln, n.module))
        elif isinstance(n, ast.Name) and (n.id in BANNED_NAMES or (n.id.startswith("__"))):
            raise ScriptError("line %s: name %r is not allowed" % (ln, n.id))
        elif isinstance(n, ast.Attribute) and n.attr.startswith("_"):
            raise ScriptError("line %s: attribute %r is not allowed" % (ln, n.attr))
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            raise ScriptError("line %s: global/nonlocal not allowed" % ln)
        elif isinstance(n, (ast.AsyncFunctionDef, ast.Await)):
            raise ScriptError("line %s: async not allowed" % ln)
    return tree


class Pack:
    """The only object a script receives."""

    def __init__(self, adapter, log, confirm_action, stop_event):
        self.__dict__["_a"] = adapter
        self.__dict__["_log"] = log
        self.__dict__["_confirm"] = confirm_action
        self.__dict__["_stop"] = stop_event
        self.__dict__["_n_actions"] = 0
        self.__dict__["_names"] = {r[1].lower(): r[0] for r in sbs.REGS}

    def __setattr__(self, k, v):
        raise AttributeError("read-only")

    @property
    def stop_requested(self):
        return self._stop.is_set()

    def _check(self):
        if self._stop.is_set():
            raise ScriptError("stopped")

    def _cmd(self, reg):
        if isinstance(reg, str):
            c = self._names.get(reg.lower())
            if c is None:
                raise ValueError("unknown register name %r" % reg)
            return c
        if isinstance(reg, int) and not isinstance(reg, bool) and 0 <= reg <= 0xFF:
            return reg
        raise ValueError("register must be a name or 0..255")

    def read(self, reg):
        self._check()
        return int(self._a.read_word(self._cmd(reg))) & 0xFFFF

    def read_block(self, reg):
        self._check()
        return bytes(self._a.read_block(self._cmd(reg)))

    def log(self, *parts):
        self._log(" ".join(str(p) for p in parts)[:500])

    def sleep(self, seconds):
        end = time.time() + max(0.0, min(float(seconds), 60.0))
        while time.time() < end:
            self._check()
            time.sleep(min(0.1, max(0.0, end - time.time())))

    def action(self, name):
        self._check()
        if name not in ACTIONS:
            raise ValueError("action must be one of %s" % ", ".join(ACTIONS))
        if self._n_actions >= MAX_ACTIONS:
            raise ScriptError("at most %d actions per run" % MAX_ACTIONS)
        self.__dict__["_n_actions"] = self._n_actions + 1
        res = self._confirm(name)           # the app asks the user, checks the notice, runs svc.run_action
        if res is None:
            raise ScriptError("action %s declined or not permitted" % name)
        return bool(res.get("confirmed"))


def _import(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name.split(".")[0] not in ALLOWED_IMPORTS:
        raise ImportError("import %s is not allowed" % name)
    return builtins.__import__(name, globals, locals, fromlist, level)


def run(source, adapter, log, confirm_action, stop_event=None, max_seconds=MAX_SECONDS, max_steps=MAX_STEPS):
    """Validate and run. Returns 'ok' or raises ScriptError. Runs in the CALLING thread (call it from a worker thread)."""
    tree = validate(source)
    stop_event = stop_event or threading.Event()
    pack = Pack(adapter, log, confirm_action, stop_event)
    bi = {k: getattr(builtins, k) for k in SAFE_BUILTINS if hasattr(builtins, k)}
    bi["__import__"] = _import
    bi["print"] = lambda *a, **k: pack.log(*a)
    env = {"__builtins__": bi, "pack": pack, "__name__": "script"}
    code = compile(tree, "<script>", "exec")
    deadline = time.time() + max_seconds
    steps = [0]

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != "<script>":
            return None
        def local(frame, event, arg):
            if event == "line":
                steps[0] += 1
                if steps[0] > max_steps:
                    raise ScriptError("step limit reached (possible endless loop)")
                if steps[0] % 1000 == 0 and time.time() > deadline:
                    raise ScriptError("time limit reached")
                if stop_event.is_set():
                    raise ScriptError("stopped")
            return local
        return local

    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        exec(code, env)  # noqa: S102 - validated, restricted builtins, see module docstring
    except ScriptError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ScriptError("%s: %s" % (type(e).__name__, e))
    finally:
        sys.settrace(old)
    return "ok"


EXAMPLE = '''# Example: read voltage 5 times, one per second, and report the spread.
vals = []
for i in range(5):
    v = pack.read("Voltage")          # mV
    vals.append(v)
    pack.log("sample", i + 1, v, "mV")
    pack.sleep(1)
pack.log("spread", max(vals) - min(vals), "mV")
'''
