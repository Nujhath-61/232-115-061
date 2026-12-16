#!/usr/bin/env python3
"""Local teaching UI for the C Minor compiler. Run from WSL/Linux."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime
import json
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
UI = ROOT / "frontend" / "index.html"
RUNS = ROOT / "workflow-output" / "frontend"
MAX_SOURCE = 32 * 1024


def run(cmd, timeout=30):
    try:
        p = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=timeout)
        return {"ok": p.returncode == 0, "stdout": p.stdout, "stderr": p.stderr,
                "returncode": p.returncode}
    except subprocess.TimeoutExpired as e:
        return {"ok": False, "stdout": e.stdout or "", "stderr": "Command timed out.", "returncode": 124}


def compile_program(source, filename):
    if not isinstance(source, str) or len(source.encode("utf-8")) > MAX_SOURCE:
        return {"error": "Source must be text no larger than 32 KiB."}, 400
    safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", Path(filename or "program.cm").stem)[:40] or "program"
    run_dir = RUNS / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + safe_name)
    run_dir.mkdir(parents=True, exist_ok=False)
    src = run_dir / (safe_name + ".cm")
    src.write_text(source, encoding="utf-8")
    rel_src = src.relative_to(ROOT).as_posix()
    stages = [{"name": "Source", "file": src.name, "text": source, "ok": True}]
    actions = [
        ("Tokens", "--dump-tokens", "01_tokens.txt"),
        ("AST", "--dump-ast", "02_ast.txt"),
        ("Symbols", "--dump-symbols", "03_symbols.txt"),
        ("Student IR", "--dump-ir", "04_student_ir.txt"),
        ("LLVM IR", "--emit-backend-ir", "05_llvm_ir.ll"),
    ]
    failed = False
    for label, action, outname in actions:
        result = run([sys.executable, "cminorcc.py", action, rel_src])
        (run_dir / outname).write_text(result["stdout"], encoding="utf-8")
        stage = {"name": label, "file": outname, "text": result["stdout"], "ok": result["ok"],
                 "diagnostic": result["stderr"]}
        stages.append(stage)
        if not result["ok"]:
            failed = True
            break

    native = {"available": False, "message": "Not attempted because a frontend stage failed."}
    if not failed:
        asm_name, obj_name = "06_assembly.s", "07_object.o"
        result = run([sys.executable, "cminorcc.py", rel_src, "-o", str(run_dir / asm_name)])
        if result["ok"]:
            asm_path = run_dir / asm_name
            asm = asm_path.read_text(encoding="utf-8")
            stages.append({"name": "Assembly", "file": asm_name, "text": asm, "ok": True})
            result = run(["gcc", "-c", str(run_dir / asm_name), "-o", str(run_dir / obj_name)])
            stages.append({"name": "Object", "file": obj_name,
                           "text": "Object file created." if result["ok"] else result["stderr"], "ok": result["ok"]})
            if result["ok"]:
                exe_path = run_dir / safe_name
                link = run(["gcc", "-no-pie", str(run_dir / obj_name), "-o", str(exe_path)])
                stages.append({"name": "Executable", "file": safe_name,
                               "text": "Executable linked." if link["ok"] else link["stderr"], "ok": link["ok"]})
                if link["ok"]:
                    executed = run([str(exe_path)])
                    run_text = executed["stdout"] or f"Program finished with exit status {executed['returncode']} (this C Minor profile has no print/I/O statement)."
                    stages.append({"name": "Run", "file": "process result",
                                   "text": run_text, "ok": True,
                                   "exit_status": executed["returncode"]})
                    native = {"available": True, "message": "Linux executable built and run.",
                              "exit_status": executed["returncode"]}
                else:
                    native = {"available": False, "message": link["stderr"]}
            else:
                native = {"available": False, "message": result["stderr"]}
        else:
            stages.append({"name": "Assembly", "file": asm_name, "text": result["stderr"], "ok": False})
            native = {"available": False, "message": result["stderr"]}
    for stage in stages:
        stage["path"] = str(run_dir / stage["file"])
    return {"stages": stages, "native": native, "run_dir": str(run_dir)}, 200


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        data = UI.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/compile":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_SOURCE * 2:
                payload, status = {"error": "Request too large."}, 413
            else:
                body = json.loads(self.rfile.read(length))
                payload, status = compile_program(body.get("source"), body.get("filename", "program.cm"))
        except Exception as e:
            payload, status = {"error": str(e)}, 500
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print("[frontend] " + fmt % args)


if __name__ == "__main__":
    if not UI.is_file():
        raise SystemExit("Frontend file missing: frontend/index.html")
    print("C Minor teaching frontend: http://127.0.0.1:8000")
    print("Run from Ubuntu/WSL to enable LLVM, GNU assembler, and linker stages.")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
