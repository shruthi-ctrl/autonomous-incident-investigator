"""Parse Python tracebacks and JS (Node) stack traces; extract error type/message/frames/timestamps."""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
from app.security.redaction import redact_secrets

_PY_FRAME = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')
_PY_ERR = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Warning|Exit|Interrupt)):?\s*(.*)$", re.M)
_JS_FRAME = re.compile(r"at (?:(?:async )?([\w$.<>\[\] ]+?) )?\(?([^\s():]+\.(?:js|jsx|ts|tsx|mjs|cjs)):(\d+)(?::\d+)?\)?")
_JS_ERR = re.compile(r"^(?:Uncaught )?((?:[A-Z]\w*)?(?:Error|Exception)):\s*(.*)$", re.M)
_TS = re.compile(r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)")

CATEGORY = {
    "ZeroDivisionError": "arithmetic", "IndexError": "index_out_of_range", "KeyError": "missing_key",
    "AttributeError": "null_or_missing_attribute", "TypeError": "type_or_argument",
    "ImportError": "dependency", "ModuleNotFoundError": "dependency", "ConnectionError": "connection",
    "ConnectionRefusedError": "connection", "FileNotFoundError": "missing_file_or_config",
    "ValueError": "invalid_value", "NameError": "undefined_name", "RangeError": "index_out_of_range",
    "ReferenceError": "undefined_name", "OperationalError": "database",
}


@dataclass
class Frame:
    file: str
    line: int
    function: str


@dataclass
class LogAnalysis:
    language: str = "unknown"
    error_type: str = ""
    error_message: str = ""
    category: str = "unknown"
    frames: list[Frame] = field(default_factory=list)
    timestamps: list[str] = field(default_factory=list)
    failure_location: Frame | None = None  # innermost frame = most likely failure site
    redacted_secret_types: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def analyse_log(raw: str) -> LogAnalysis:
    text, secrets = redact_secrets(raw)
    a = LogAnalysis(redacted_secret_types=secrets, timestamps=_TS.findall(text)[:5])
    py = [Frame(f, int(l), fn) for f, l, fn in _PY_FRAME.findall(text)]
    if py or "Traceback (most recent call last)" in text:
        a.language, a.frames = "python", py
        errs = _PY_ERR.findall(text)
        if errs:
            a.error_type, a.error_message = errs[-1][0].split(".")[-1], errs[-1][1].strip()
        if py:
            a.failure_location = py[-1]  # Python prints the innermost frame last
    else:
        js = [Frame(f, int(l), (fn or "<anonymous>").strip()) for fn, f, l in _JS_FRAME.findall(text)]
        errs = _JS_ERR.findall(text)
        if js or errs:
            a.language, a.frames = "javascript", js
            if errs:
                a.error_type, a.error_message = errs[0][0], errs[0][1].strip()
            if js:
                a.failure_location = next((f for f in js if "node_modules" not in f.file), js[0])
    # Node's "Cannot read properties of undefined" is a TypeError => null reference
    if "Cannot read properties of" in a.error_message or "undefined" in a.error_message and a.language == "javascript":
        a.category = "null_or_missing_attribute"
    else:
        a.category = CATEGORY.get(a.error_type, "unknown")
    return a
