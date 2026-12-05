import difflib
import hashlib
import http.client
import ipaddress
import json
import logging
import os
import re
import shlex
import subprocess
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

from ..security import PermissionManager

_LOGGER = logging.getLogger(__name__)


class WorkspaceError(RuntimeError): pass

class Workspace:
    DEFAULT_COMMANDS: ClassVar[set[str]] = {
        "python", "python3", "pytest", "ruff", "mypy", "npm", "pnpm",
        "yarn", "bun", "git", "cargo", "go", "dotnet",
    }
    NETWORK_COMMANDS: ClassVar[set[str]] = {
        "pip", "pip3", "uv", "poetry", "pdm", "conda", "npm", "pnpm",
        "yarn", "bun", "curl", "wget",
    }

    def __init__(
        self, root: str | Path, write_enabled=True, *,
        permission_level: str | None = None,
        allowed_directories: list[str] | None = None,
        allowed_commands: list[str] | None = None,
        max_command_duration_seconds: int = 300,
        network_enabled: bool = False,
        allowed_browser_origins: list[str] | None = None,
        allowed_mcp_origins: list[str] | None = None,
        browser_enabled: bool = False,
        shutdown_behavior: str = "stop",
        approval_required: list[str] | None = None,
    ):
        self.root = Path(root).resolve()
        self.write_enabled = bool(write_enabled)
        self.permissions = PermissionManager(self.root, permission_level, approval_required)
        self.allowed_directories = self._resolve_allowed_directories(allowed_directories)
        self.allowed_commands = {
            str(command).lower() for command in (
                self.DEFAULT_COMMANDS if allowed_commands is None else allowed_commands
            )
        }
        self.max_command_duration_seconds = max(
            1, min(int(max_command_duration_seconds), 600)
        )
        self.network_enabled = bool(network_enabled)
        self.allowed_browser_origins = {
            str(origin).rstrip("/").lower() for origin in (allowed_browser_origins or [])
        }
        self.allowed_mcp_origins = {
            str(origin).rstrip("/").lower() for origin in (allowed_mcp_origins or [])
        }
        self.browser_enabled = bool(browser_enabled)
        if shutdown_behavior not in {"stop", "keep"}:
            raise WorkspaceError("shutdown_behavior must be 'stop' or 'keep'")
        self.shutdown_behavior = shutdown_behavior
        self._started_processes = {}
        self.write_consent = (
            os.getenv("PI2X_WRITES_ENABLED", "").lower() == "true"
            and os.getenv("PI2X_WRITES_CONSENT", "") == "I_ALLOW_WORKSPACE_WRITES"
        )
        self.commands_enabled = os.getenv("PI2X_COMMANDS_ENABLED", "").lower() == "true"
        self.commands_consent = os.getenv("PI2X_COMMANDS_CONSENT", "") == "I_ALLOW_WORKSPACE_COMMANDS"
        self.browser_consent = os.getenv("PI2X_BROWSER_CONSENT", "") == "I_ALLOW_BROWSER_AUTOMATION"
        self.mcp_consent = os.getenv("PI2X_MCP_CONSENT", "") == "I_ALLOW_MCP_SERVERS"
        self.mcp_tool_consent = os.getenv("PI2X_MCP_TOOL_CONSENT", "") == "I_ALLOW_MCP_TOOL_EXECUTION"
        self.requirement_ids = set()
        self.change_log = []
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_allowed_directories(self, directories: list[str] | None) -> tuple[Path, ...]:
        configured = directories if directories is not None else ["."]
        resolved = []
        for directory in configured:
            path = (self.root / directory).resolve()
            if path != self.root and self.root not in path.parents:
                raise WorkspaceError("Allowed directory escapes workspace")
            resolved.append(path)
        if not resolved:
            raise WorkspaceError("At least one allowed workspace directory is required")
        return tuple(resolved)

    def _is_allowed_path(self, path: Path) -> bool:
        return any(path == allowed or allowed in path.parents for allowed in self.allowed_directories)

    def _require_allowed_path(self, path: Path) -> None:
        if not self._is_allowed_path(path):
            self.permissions.record("workspace_path", str(path.relative_to(self.root)), "deny", "outside allowed directories")
            raise WorkspaceError("Path is outside the configured allowed directories")

    def _path(self, relative: str) -> Path:
        p = (self.root / relative).resolve()
        if p != self.root and self.root not in p.parents: raise WorkspaceError("Path escapes workspace")
        return p

    def list_files(self, path=".", limit=200):
        base = self._path(path)
        if base != self.root and not self._is_allowed_path(base):
            self._require_allowed_path(base)
        if not base.exists(): return []
        ignored = {".git", ".pi2x", "node_modules", ".venv", "venv", "dist", "build", "__pycache__"}
        out=[]
        for p in base.rglob("*"):
            if any(part in ignored for part in p.parts): continue
            if p.is_file() and self._is_allowed_path(p) and not self._is_sensitive_path(p):
                out.append(str(p.relative_to(self.root)))
            if len(out)>=max(1,min(limit,500)): break
        self.permissions.record("workspace_list", str(base.relative_to(self.root) or "."), "allow")
        return out

    def _is_sensitive_path(self, path: Path) -> bool:
        parts = [part.lower() for part in path.relative_to(self.root).parts]
        name = path.name.lower()
        if name == ".env.example":
            return False
        if name == ".env" or name.startswith(".env."):
            return True
        if name in {
            ".npmrc", ".pypirc", "credentials", "credentials.json",
            "service-account.json", "id_rsa", "id_ed25519", "id_ecdsa",
            "id_dsa",
        }:
            return True
        if path.suffix.lower() in {".key", ".pem", ".p12", ".pfx"}:
            return True
        return any(part in {".git", ".ssh", ".aws", ".azure"} for part in parts)

    def read_file(self, path, max_chars=30000):
        p=self._path(path)
        self._require_allowed_path(p)
        if self._is_sensitive_path(p): raise WorkspaceError("Reading secret files is blocked")
        if not p.is_file(): raise WorkspaceError("File not found")
        self.permissions.record("workspace_read", str(p.relative_to(self.root)), "allow")
        return p.read_text(encoding="utf-8", errors="replace")[:max_chars]

    def search(self, query, limit=50):
        results=[]
        for name in self.list_files(limit=1000):
            try: lines=self.read_file(name, 100000).splitlines()
            except (WorkspaceError, OSError): continue
            for n,line in enumerate(lines,1):
                if query.casefold() in line.casefold():
                    results.append(f"{name}:{n}: {line[:500]}")
                    if len(results)>=limit: return results
        return results

    def _require_write_consent(self):
        if not self.permissions.authorize(
            "workspace_write", enabled=self.write_enabled,
            consented=self.write_consent, target="workspace",
        ):
            if not self.write_enabled:
                raise WorkspaceError("Workspace writes are disabled by configuration")
            if not self.write_consent:
                raise WorkspaceError(
                    "Workspace writes are disabled. Set PI2X_WRITES_ENABLED=true "
                    "and PI2X_WRITES_CONSENT=I_ALLOW_WORKSPACE_WRITES after reviewing the policy."
                )
            if self.permissions.level.value < 1:
                raise WorkspaceError("Workspace writes require workspace-editing permission")
            raise WorkspaceError("Workspace writes are disabled by configuration")

    def preview_write(self, path, content, requirement_id=None):
        """Return a bounded unified diff without changing the workspace."""
        self._require_write_consent()
        if self.requirement_ids and (not requirement_id or requirement_id not in self.requirement_ids):
            raise WorkspaceError("Every agent write must include a valid requirement_id from the current requirements ledger")
        if requirement_id and not re.fullmatch(r"REQ-[A-Z0-9-]{2,32}", requirement_id):
            raise WorkspaceError("Invalid requirement ID format")
        p = self._path(path)
        self._require_allowed_path(p)
        if self._is_sensitive_path(p):
            raise WorkspaceError("Writing secret files is blocked")
        if not isinstance(content, str):
            raise WorkspaceError("Workspace content must be text")
        before = p.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True) if p.is_file() else []
        after = content.splitlines(keepends=True)
        diff = "".join(difflib.unified_diff(
            before, after, fromfile=f"a/{p.relative_to(self.root)}",
            tofile=f"b/{p.relative_to(self.root)}", n=3,
        ))
        return {
            "path": str(p.relative_to(self.root)),
            "requirement_id": requirement_id,
            "change": "updated" if p.exists() else "created",
            "diff_preview": diff[:20000],
            "preview_truncated": len(diff) > 20000,
            "written": False,
        }

    def write_file(self, path, content, requirement_id=None):
        self._require_write_consent()
        preview = self.preview_write(path, content, requirement_id)
        p = self._path(path)
        self._require_allowed_path(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        backup_id = uuid.uuid4().hex
        backup_root = self.root / ".pi2x" / "backups"
        backup_root.mkdir(parents=True, exist_ok=True)
        backup_path = backup_root / f"{backup_id}.backup"
        existed = p.is_file()
        before_bytes = p.read_bytes() if existed else b""
        before_hash = hashlib.sha256(before_bytes).hexdigest() if existed else None
        if existed:
            backup_path.write_bytes(before_bytes)
        # Write to a sibling temp file and atomically replace the target.
        fd, temp_name = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, p)
            if p.suffix == ".py":
                self._invalidate_python_cache(p)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            if existed and backup_path.exists():
                p.write_bytes(backup_path.read_bytes())
            raise
        after_hash = hashlib.sha256(p.read_bytes()).hexdigest()
        manifest = {
            "backup_id": backup_id,
            "path": str(p.relative_to(self.root)),
            "backup_path": str(backup_path.relative_to(self.root)) if existed else None,
            "existed_before": existed,
            "before_sha256": before_hash,
            "after_sha256": after_hash,
            "requirement_id": requirement_id,
            "created_at": datetime.now(UTC).isoformat(),
        }
        manifest_path = backup_root / f"{backup_id}.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        record = {
            **{k: v for k, v in manifest.items() if k not in {"backup_path"}},
            "bytes": p.stat().st_size,
            "change": preview["change"],
            "diff_preview": preview["diff_preview"],
            "written": True,
        }
        self.change_log.append(record)
        return record

    def _invalidate_python_cache(self, source: Path) -> None:
        cache_dir = source.parent / "__pycache__"
        try:
            resolved_cache_dir = cache_dir.resolve(strict=True)
        except OSError:
            return
        if (
            resolved_cache_dir == self.root
            or self.root not in resolved_cache_dir.parents
            or not self._is_allowed_path(resolved_cache_dir)
        ):
            return
        for cached in resolved_cache_dir.iterdir():
            if (
                cached.is_symlink()
                or not cached.name.startswith(f"{source.stem}.")
                or cached.suffix != ".pyc"
            ):
                continue
            try:
                cached.unlink()
            except OSError:
                continue

    def rollback_write(self, backup_id):
        """Restore a previous version only if the target still matches this write."""
        self._require_write_consent()
        if not re.fullmatch(r"[0-9a-f]{32}", str(backup_id)):
            raise WorkspaceError("Invalid backup ID")
        backup_root = self.root / ".pi2x" / "backups"
        manifest_path = backup_root / f"{backup_id}.json"
        if not manifest_path.is_file():
            raise WorkspaceError("Backup manifest not found")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        target = self._path(manifest["path"])
        self._require_allowed_path(target)
        if self._is_sensitive_path(target):
            raise WorkspaceError("Rollback of secret files is blocked")
        current_hash = hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
        if current_hash != manifest["after_sha256"]:
            raise WorkspaceError("Rollback refused: target changed after the recorded write")
        if manifest["existed_before"]:
            backup_path = self._path(manifest["backup_path"])
            if not backup_path.is_file():
                raise WorkspaceError("Backup payload is missing")
            payload = backup_path.read_bytes()
            if hashlib.sha256(payload).hexdigest() != manifest["before_sha256"]:
                raise WorkspaceError("Backup integrity check failed")
            fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.rollback.", dir=str(target.parent))
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_name, target)
            except Exception:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise
        else:
            target.unlink()
        manifest["rolled_back_at"] = datetime.now(UTC).isoformat()
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return {"backup_id": backup_id, "path": manifest["path"], "rolled_back": True}

    def run_command(self, command: str, timeout=300):
        args, _executable = self._validated_command(command)
        command_timeout = min(timeout, self.max_command_duration_seconds, 600)
        proc=subprocess.run(args,check=False,cwd=self.root,capture_output=True,text=True,timeout=command_timeout,shell=False)
        return {"returncode":proc.returncode,"stdout":self._redact_output(proc.stdout[-20000:]),"stderr":self._redact_output(proc.stderr[-10000:])}

    def _validated_command(self, command: str):
        if not self.permissions.authorize(
            "command_execute", enabled=self.commands_enabled,
            consented=self.commands_consent, target="command",
        ):
            raise WorkspaceError(
                "Workspace command execution is disabled. Set "
                "PI2X_COMMANDS_ENABLED=true and "
                "PI2X_COMMANDS_CONSENT=I_ALLOW_WORKSPACE_COMMANDS to enable it."
            )
        args=shlex.split(command)
        if not args: raise WorkspaceError("Empty command")
        if any(x in command for x in [";", "&&", "||", "|", ">", "<", "`", "$(`"]):
            raise WorkspaceError("Shell operators are blocked; run one command at a time")
        executable=Path(args[0]).name.lower()
        if executable not in self.allowed_commands:
            self.permissions.record("command_execute", executable, "deny", "not allowlisted")
            raise WorkspaceError(f"Command not allowlisted: {executable}")
        subcommand = args[1].lower() if len(args) > 1 else ""
        package_network_ops = {"install", "ci", "add", "update", "publish", "audit", "download", "login", "view", "search"}
        network_operation = (
            executable in {"curl", "wget"}
            or executable in {"pip", "pip3", "uv", "poetry", "pdm", "conda"} and subcommand in package_network_ops
            or executable in {"npm", "pnpm", "yarn", "bun"} and subcommand in package_network_ops
            or executable == "git" and subcommand in {"clone", "fetch", "pull", "push", "ls-remote"}
        )
        if not self.network_enabled and network_operation:
            self.permissions.record("network_access", executable, "deny", "network disabled by policy")
            raise WorkspaceError("Network-capable command blocked by workspace policy")
        if executable=="git" and subcommand in {"commit","push","merge","reset","clean","checkout","switch","tag"}:
            self.permissions.record("command_execute", executable, "deny", "privileged git operation")
            raise WorkspaceError("Git write/release commands require human approval and are blocked by default")
        self.permissions.record("command_execute", executable, "allow")
        return args, executable

    @staticmethod
    def _redact_output(text: str) -> str:
        text = re.sub(r"(?i)(api[_-]?key|token|secret|password)(\s*[:=]\s*)[^\s,;]+", r"\1\2[REDACTED]", text)
        return re.sub(r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|github_pat_[A-Za-z0-9_]{12,})", "[REDACTED_TOKEN]", text)

    def start_process(
        self, command: str, cwd: str = ".", ready_url: str | None = None,
        ready_timeout_seconds: float = 30,
    ) -> dict:
        args, executable = self._validated_command(command)
        working_directory = self._path(cwd)
        self._require_allowed_path(working_directory)
        timeout = max(0.1, min(float(ready_timeout_seconds), 300))
        if ready_url:
            parsed = urlsplit(ready_url)
            host = parsed.hostname or ""
            try:
                is_loopback = ipaddress.ip_address(host).is_loopback
            except ValueError:
                is_loopback = host.lower() == "localhost"
            if parsed.scheme not in {"http", "https"} or not is_loopback:
                raise WorkspaceError("Process readiness checks are restricted to loopback HTTP URLs")
        process_logs = self.root / ".pi2x" / "processes"
        process_logs.mkdir(parents=True, exist_ok=True)
        log_path = process_logs / f"{uuid.uuid4().hex}.log"
        log_handle = log_path.open("a", encoding="utf-8")
        try:
            process = subprocess.Popen(
                args, cwd=working_directory, shell=False, stdin=subprocess.DEVNULL,
                stdout=log_handle, stderr=subprocess.STDOUT,
            )
        except Exception:
            log_handle.close()
            raise
        log_handle.close()
        self._started_processes[process.pid] = {"process": process, "log_path": log_path, "command": executable}
        self.permissions.record("process_start", executable, "allow")
        deadline = time.monotonic() + timeout
        ready = ready_url is None
        readiness_error = None
        while ready_url and not ready and time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                parsed = urlsplit(ready_url)
                port = parsed.port or (443 if parsed.scheme == "https" else 80)
                connection_type = (
                    http.client.HTTPSConnection
                    if parsed.scheme == "https"
                    else http.client.HTTPConnection
                )
                connection = connection_type(
                    parsed.hostname,
                    port,
                    timeout=min(1.0, max(0.1, deadline - time.monotonic())),
                )
                try:
                    target = parsed.path or "/"
                    if parsed.query:
                        target = f"{target}?{parsed.query}"
                    connection.request("GET", target)
                    response = connection.getresponse()
                    ready = response.status < 500
                finally:
                    connection.close()
            except (http.client.HTTPException, TimeoutError, OSError, ValueError) as exc:
                ready = False
                readiness_error = f"{type(exc).__name__}: {exc}"
            if not ready:
                time.sleep(0.2)
        if ready_url and not ready:
            status = self.process_status(process.pid)
            self.stop_process(process.pid)
            raise WorkspaceError(
                "Application did not become ready before timeout; "
                f"last readiness error: {readiness_error}; process status: {status}"
            )
        return {"pid": process.pid, "command": executable, "started": process.poll() is None, "ready": ready, "log_path": str(log_path.relative_to(self.root))}

    def process_status(self, pid: int | None = None) -> dict:
        if pid is not None and pid not in self._started_processes:
            raise WorkspaceError("Process was not started by this PI²: X session")
        selected = self._started_processes.items() if pid is None else [(pid, self._started_processes[pid])]
        statuses = []
        for process_id, entry in selected:
            process = entry["process"]
            exit_code = process.poll()
            log_path = entry["log_path"]
            try:
                output = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            except OSError:
                output = ""
            statuses.append({
                "pid": process_id, "command": entry["command"],
                "running": exit_code is None, "exit_code": exit_code,
                "crashed": exit_code is not None and exit_code != 0,
                "output_tail": self._redact_output(output),
            })
        return {"processes": statuses}

    def stop_process(self, pid: int) -> dict:
        entry = self._started_processes.get(pid)
        if entry is None:
            raise WorkspaceError("Process was not started by this PI²: X session")
        process = entry["process"]
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        self.permissions.record("process_stop", str(pid), "allow")
        return self.process_status(pid)["processes"][0]

    def stop_started_processes(self) -> None:
        if self.shutdown_behavior == "stop":
            failures = []
            for pid, entry in list(self._started_processes.items()):
                if entry["process"].poll() is None:
                    try:
                        self.stop_process(pid)
                    except Exception as exc:
                        failures.append((pid, exc))
                        _LOGGER.exception("Failed to stop workspace child process %s", pid)
            if failures:
                raise WorkspaceError(
                    f"Failed to stop {len(failures)} workspace child process(es)."
                ) from failures[0][1]
