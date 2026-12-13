"""Named synthetic AutoCAD adapter. No arbitrary paths, commands, documents or UI.

Uses existing ToolRun authority and Task13 non-replay recovery. Local user-data
isolation is not an OS security sandbox; installed Autodesk code remains trusted.
"""

import hashlib
import os
import re
import stat
import subprocess
import time
from fractions import Fraction
from pathlib import Path

from app.config import get_settings
from app.models import Plan, PlanStep, ToolRun
from app.providers.base import check_execution_deadline, current_execution
from app.services import cad_preview, calculation_receipts, permission_center

CONTRACT = "autocad-synthetic-roundtrip/1"
TOOL = "autocad_dxf_roundtrip"
EXE = Path("C:/Program Files/Autodesk/AutoCAD 2024/accoreconsole.exe")
EXE_SHA256 = "31e0d1e73acba026bd435a9b4861a3a5f0132f6d42618b3208f5a3f64c07d71f"
MAX_BYTES = 2 * 1024 * 1024
MAX_SECONDS = 90
# No interpolated source, expressions, paths or CAD commands from the caller.
TEMPLATE = EXE.parent / "UserDataCache/en-us/Template/acadiso.dwt"
TEMPLATE_SHA256 = "f0e66d3480ff39aee4e7c98c06702c4349da456d5fde8adb7fece45f3cd4452e"


class CadApplicationFailure(ValueError):
    def __init__(self):
        super().__init__("CAD application operation failed or requires owner resolution.")


def digest(value):
    return hashlib.sha256(calculation_receipts.canonical(value)).hexdigest()


def source_fingerprint(cad_revision, decimal_revision):
    return digest({"source": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                   "cad": cad_revision, "decimal": decimal_revision})


def _preview(request, cad_revision, decimal_revision):
    result = cad_preview.preview(request, expected_revision=cad_revision, calculation_revision=decimal_revision)
    if any(Fraction(v) > 10000 for v in result["request"].values()):
        raise CadApplicationFailure()
    return result


def _export_script(output):
    # Paths are adapter-created, checked and quoted, never caller commands.
    if any(c in str(output) for c in ('"', '\r', '\n', '\0')):
        raise CadApplicationFailure()
    return ("FILEDIA\n0\nCMDECHO\n0\n_.DXFOUT\n\"" + output.as_posix()
            + "\"\n16\n_.QUIT\n_Y\n")


def _bootstrap_script(preview, output):
    width, height = preview["geometry"]["vertices_mm"][2]
    return ("_.TILEMODE\n1\n_.UCS\n_W\nOSMODE\n0\nPLINEWID\n0\nELEVATION\n0\nTHICKNESS\n0\n"
            "_.PLINE\n0,0\n" + width + ",0\n" + width + "," + height + "\n0," + height + "\n_C\n"
            + _export_script(output))


def _safe(path):
    for part in [path, *path.parents]:
        if part.exists() and (part.is_symlink() or getattr(part.lstat(), "st_file_attributes", 0) & 0x400):
            raise CadApplicationFailure()
    if path.exists() and (not stat.S_ISREG(path.stat().st_mode) or path.stat().st_nlink != 1):
        raise CadApplicationFailure()
    return path


def _folder(run_id):
    if type(run_id) is not str or re.fullmatch(r"[0-9a-f-]{36}", run_id) is None:
        raise CadApplicationFailure()
    root = Path(get_settings().attachments_dir).absolute() / "cad-application" / run_id
    # Check directories separately: _safe also checks ordinary files.
    for part in [root, *root.parents]:
        if part.exists() and (not part.is_dir() or part.is_symlink()
                             or getattr(part.lstat(), "st_file_attributes", 0) & 0x400):
            raise CadApplicationFailure()
    return root


def _read(path):
    _safe(path)
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise CadApplicationFailure()
    return data


def _guard(db, run_id):
    from app.services import tool_registry
    check_execution_deadline()
    state = current_execution()
    if state is not None and state.blocked_reason:
        raise CadApplicationFailure()
    db.expire_all()
    if type(run_id) is not str:
        raise CadApplicationFailure()
    run = db.get(ToolRun, run_id)
    if (run is None or run.tool_name != TOOL or run.status != "running"
            or tool_registry.authorization_error(db, TOOL, True)
            or not permission_center.check(db, "file_write").allowed):
        raise CadApplicationFailure()
    steps = db.query(PlanStep).filter(PlanStep.execution_json["runs"].as_string().contains(run_id)).limit(2).all()
    if len(steps) > 1:
        raise CadApplicationFailure()
    for step in steps:
        if (run_id not in (step.execution_json or {}).get("runs", [])
                or db.get(Plan, step.plan_id).status != "active"):
            raise CadApplicationFailure()


def _identity():
    if os.name != "nt" or hashlib.sha256(_read_executable()).hexdigest() != EXE_SHA256:
        raise CadApplicationFailure()
    return EXE_SHA256


def _read_executable():
    # Pin the installed, Authenticode-verified Autodesk24.3.152.0 executable.
    _safe(EXE)
    if EXE.stat().st_size > 1024 * 1024:
        raise CadApplicationFailure()
    return EXE.read_bytes()


def _template_bytes():
    raw = _read(TEMPLATE)
    if hashlib.sha256(raw).hexdigest() != TEMPLATE_SHA256:
        raise CadApplicationFailure()
    return raw


def _memory_ready():
    import ctypes
    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                    *[(name, ctypes.c_ulonglong) for name in
                      ("total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "extended")]]
    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))) and memory.available >= 4 * 1024**3


class _OwnedProcess:
    """Suspend before assigning a kill-on-close Job; never capture another PID.

    A failed Job assignment terminates the still-suspended process. Closing the
    job kills remaining descendants, including after normal console completion.
    """

    def __init__(self, args, folder, env):
        import _winapi
        import ctypes
        import msvcrt
        from ctypes import wintypes as w
        self.api = _winapi
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
        self.k.CreateJobObjectW.restype = w.HANDLE
        self.k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        self.k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        self.k.CloseHandle.argtypes = [w.HANDLE]
        self.k.ResumeThread.argtypes = [w.HANDLE]
        self.k.ResumeThread.restype = w.DWORD
        self.k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
        class Basic(ctypes.Structure):
            _fields_ = [("time_process", ctypes.c_int64), ("time_job", ctypes.c_int64),
                        ("flags", w.DWORD), ("min_work", ctypes.c_size_t), ("max_work", ctypes.c_size_t),
                        ("active", w.DWORD), ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("schedule", w.DWORD)]
        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6),
                        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                        ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]
        self.job = self.k.CreateJobObjectW(None, None)
        self.handle = None
        self.thread = None
        self.logfile = self.nullfile = None
        limits = Extended()
        limits.basic.flags = 0x2000 | 0x200 | 0x8  # kill-on-close, job memory, active process cap
        limits.basic.active = 4
        limits.job_memory = 2 * 1024**3
        try:
            if not self.job or not self.k.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise CadApplicationFailure()
            self.logfile = _safe(folder / "console.log").open("xb")
            self.nullfile = open(os.devnull, "rb")
            output_handle = msvcrt.get_osfhandle(self.logfile.fileno())
            input_handle = msvcrt.get_osfhandle(self.nullfile.fileno())
            for handle in (output_handle, input_handle):
                os.set_handle_inheritable(handle, True)
            startup = subprocess.STARTUPINFO()
            startup.dwFlags = subprocess.STARTF_USESTDHANDLES
            startup.hStdInput = input_handle
            startup.hStdOutput = startup.hStdError = output_handle
            startup.lpAttributeList = {"handle_list": [output_handle, input_handle]}
            try:
                self.handle, self.thread, _pid, _tid = _winapi.CreateProcess(str(EXE), subprocess.list2cmdline(args),
                    None, None, True, 0x08000000 | 0x4, env, str(folder), startup)
            finally:
                for handle in (output_handle, input_handle):
                    os.set_handle_inheritable(handle, False)
            try:
                if not self.k.AssignProcessToJobObject(self.job, self.handle):
                    _winapi.TerminateProcess(self.handle, 1)
                    raise CadApplicationFailure()
                if self.k.ResumeThread(self.thread) == 0xFFFFFFFF:
                    raise CadApplicationFailure()
            finally:
                _winapi.CloseHandle(self.thread)
                self.thread = None
        except BaseException:
            self.close()
            raise

    def poll(self):
        return None if self.api.WaitForSingleObject(self.handle, 0) == 258 else self.api.GetExitCodeProcess(self.handle)

    def close(self):
        if self.job:
            self.k.TerminateJobObject(self.job, 1)
            self.k.CloseHandle(self.job)
            self.job = None
        if self.handle:
            # Setup may fail after creation but before Job assignment. The owned
            # still-suspended process must also be terminated in that case.
            if self.api.WaitForSingleObject(self.handle, 1000) == 258:
                self.api.TerminateProcess(self.handle, 1)
                self.api.WaitForSingleObject(self.handle, 4000)
            self.api.CloseHandle(self.handle)
            self.handle = None
        if self.thread:
            self.api.CloseHandle(self.thread)
            self.thread = None
        for name in ("logfile", "nullfile"):
            handle = getattr(self, name, None)
            if handle:
                handle.close()
                setattr(self, name, None)


def _run_native(folder, guard, *, input_name="input.dxf"):
    if input_name not in {"input.dxf", "template.dwt"}:
        raise CadApplicationFailure()
    """Fixed process, finite deadline, own PID only. Never attaches to desktop CAD."""
    if not _memory_ready():
        raise CadApplicationFailure()
    _identity()
    guard()
    env = {k: v for k, v in os.environ.items() if k.upper() in
           {"SYSTEMROOT", "WINDIR", "COMSPEC", "PROGRAMFILES", "PROGRAMFILES(X86)",
            "PROGRAMDATA", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"}}
    env["PATH"] = str(EXE.parent) + os.pathsep + str(Path(env.get("SYSTEMROOT", "C:/Windows")) / "System32")
    # No stdin/shell, no caller-controlled CLI. /isolate is the installed console's
    # documented per-user-data isolation option; no existing document is opened.
    process = _OwnedProcess([str(EXE), "/i", input_name, "/s", str(folder / "operation.scr"), "/l", "en-US",
                             "/isolate", "EchoSynthetic", str(folder / "profile")], folder, env)
    try:
        started = time.monotonic()
        try:
            while process.poll() is None:
                guard()
                if time.monotonic() - started >= MAX_SECONDS:
                    raise CadApplicationFailure()
                if sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) > 64 * 1024 * 1024:
                    raise CadApplicationFailure()
                if (folder / "console.log").exists() and (folder / "console.log").stat().st_size > MAX_BYTES:
                    raise CadApplicationFailure()
                time.sleep(0.1)
            if process.poll() != 0:
                raise CadApplicationFailure()
            guard()
        finally:
            process.close()
    except BaseException:
        process.close()
        raise


def _number(text):
    check_execution_deadline()
    if (len(text) > 36 or re.fullmatch(r"[+-]?[0-9]{1,12}(\.[0-9]{1,16})?([eE][+-]?[0-9]{1,2})?", text) is None):
        raise CadApplicationFailure()
    return Fraction(text)


def geometry(raw):
    """Independently inspect native ASCII DXF, never execute its contents."""
    if len(raw) > MAX_BYTES:
        raise CadApplicationFailure()
    lines = raw.decode("ascii").splitlines()
    if len(lines) % 2 or len(lines) > 100000:
        raise CadApplicationFailure()
    pairs = []
    for i in range(0, len(lines), 2):
        if i % 1024 == 0:
            check_execution_deadline()
        code = lines[i].strip()
        if re.fullmatch(r"[0-9]{1,4}", code) is None or int(code) > 1071:
            raise CadApplicationFailure()
        pairs.append((int(code), lines[i + 1].strip()))
    # Parse the whole document, not the first matching ENTITIES-looking value.
    sections, cursor = {}, 0
    allowed = {"HEADER", "CLASSES", "TABLES", "BLOCKS", "ENTITIES", "OBJECTS", "THUMBNAILIMAGE", "ACDSDATA"}
    while cursor < len(pairs) - 1:
        check_execution_deadline()
        if pairs[cursor] != (0, "SECTION") or cursor + 1 >= len(pairs) or pairs[cursor + 1][0] != 2:
            raise CadApplicationFailure()
        name = pairs[cursor + 1][1]
        if name not in allowed or name in sections:
            raise CadApplicationFailure()
        cursor += 2
        start = cursor
        while cursor < len(pairs) and pairs[cursor] != (0, "ENDSEC"):
            if cursor % 1024 == 0:
                check_execution_deadline()
            if pairs[cursor] in {(0, "SECTION"), (0, "EOF")}:
                raise CadApplicationFailure()
            cursor += 1
        if cursor == len(pairs):
            raise CadApplicationFailure()
        sections[name] = pairs[start:cursor]
        cursor += 1
    if pairs[cursor:] != [(0, "EOF")] or not {"HEADER", "ENTITIES"}.issubset(sections):
        raise CadApplicationFailure()
    header = sections["HEADER"]
    units = [header[i + 1] for i, p in enumerate(header[:-1]) if p == (9, "$INSUNITS")]
    if units != [(70, "4")]:
        raise CadApplicationFailure()
    entity = sections["ENTITIES"]
    if [v for k, v in entity if k == 0] != ["LWPOLYLINE"]:
        raise CadApplicationFailure()
    if [v for k, v in entity if k == 90] != ["4"] or [v for k, v in entity if k == 70] != ["1"]:
        raise CadApplicationFailure()
    if any(_number(v) != 0 for k, v in entity if k in {38, 39, 40, 41, 42, 43, 210, 220}):
        raise CadApplicationFailure()
    if any(_number(v) != 1 for k, v in entity if k == 230):
        raise CadApplicationFailure()
    vertices = []
    for i, (code, value) in enumerate(entity):
        check_execution_deadline()
        if code == 10:
            if i + 1 >= len(entity) or entity[i + 1][0] != 20:
                raise CadApplicationFailure()
            vertices.append((_number(value), _number(entity[i + 1][1])))
        elif code == 20 and (i == 0 or entity[i - 1][0] != 10):
            raise CadApplicationFailure()
    if len(vertices) != 4:
        raise CadApplicationFailure()
    return vertices


def _postcondition(raw, preview):
    vertices = geometry(raw)
    expected = [[Fraction(v) for v in point] for point in preview["geometry"]["vertices_mm"]]
    if any(abs(actual - wanted) > Fraction(1, 1000000)
           for point, target in zip(vertices, expected, strict=True)
           for actual, wanted in zip(point, target, strict=True)):
        raise CadApplicationFailure()


def execute(db, request, *, revision, cad_revision, decimal_revision):
    from app.services import tool_registry
    try:
        if revision != source_fingerprint(cad_revision, decimal_revision):
            raise CadApplicationFailure()
        run_id = tool_registry.current_tool_run()
        _guard(db, run_id)
        preview = _preview(request, cad_revision, decimal_revision)
        identity = _identity()
        folder = _folder(run_id)
        # An existing reservation directory is ambiguous: never overwrite/retry.
        folder.mkdir(parents=True, exist_ok=False)
        started = time.monotonic()
        def guard():
            if time.monotonic() - started >= MAX_SECONDS:
                raise CadApplicationFailure()
            _guard(db, run_id)
        # Bootstrap only from the pinned vendor blank template, copied to this
        # exclusive reservation. No existing drawing or user template is opened.
        template = _template_bytes()
        bootstrap = folder / "bootstrap"
        bootstrap.mkdir()
        with _safe(bootstrap / "template.dwt").open("xb") as f:
            f.write(template)
        with _safe(bootstrap / "operation.scr").open("x", encoding="ascii", newline="\n") as f:
            f.write(_bootstrap_script(preview, bootstrap / "input.dxf"))
        _run_native(bootstrap, guard, input_name="template.dwt")
        native_input = _read(bootstrap / "input.dxf")
        _postcondition(native_input, preview)
        with _safe(folder / "input.dxf").open("xb") as f:
            f.write(native_input)
        with _safe(folder / "operation.scr").open("x", encoding="ascii", newline="\n") as f:
            f.write(_export_script(folder / "roundtrip.dxf"))
        _run_native(folder, guard)
        raw = _read(folder / "roundtrip.dxf")
        _postcondition(raw, preview)
        _guard(db, run_id)
        core = {"contract": CONTRACT, "run_id": run_id, "revision": revision,
                "preview_sha256": preview["receipt_sha256"], "executable_sha256": identity,
                "native_input_sha256": hashlib.sha256(native_input).hexdigest(),
                "output_sha256": hashlib.sha256(raw).hexdigest(), "output_bytes": len(raw),
                "native_roundtrip": True, "native_invocations": 2, "template_sha256": TEMPLATE_SHA256, "tolerance_mm": "0.000001", "design_certification": False}
        return {**core, "receipt_sha256": digest(core)}
    except Exception:
        raise CadApplicationFailure() from None


def verify(db, request, output, *, revision, cad_revision, decimal_revision):
    try:
        if not permission_center.check(db, "file_write").allowed:
            return False
        if revision != source_fingerprint(cad_revision, decimal_revision) or type(output) is not dict:
            return False
        run = db.get(ToolRun, output["run_id"])
        if run is None or run.tool_name != TOOL or run.input_json != request or run.status not in {"running", "completed"}:
            return False
        preview = _preview(request, cad_revision, decimal_revision)
        native_input = _read(_folder(run.id) / "input.dxf")
        _postcondition(native_input, preview)
        raw = _read(_folder(run.id) / "roundtrip.dxf")
        _postcondition(raw, preview)
        core = {"contract": CONTRACT, "run_id": run.id, "revision": revision,
                "preview_sha256": preview["receipt_sha256"], "executable_sha256": _identity(),
                "native_input_sha256": hashlib.sha256(native_input).hexdigest(),
                "output_sha256": hashlib.sha256(raw).hexdigest(), "output_bytes": len(raw),
                "native_roundtrip": True, "native_invocations": 2, "template_sha256": TEMPLATE_SHA256, "tolerance_mm": "0.000001", "design_certification": False}
        return output == {**core, "receipt_sha256": digest(core)}
    except Exception:
        return False
