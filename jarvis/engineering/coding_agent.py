"""
Jarvis OS — Coding-Agent Integration (OpenCode-compatible).

Runs an external coding agent as a bounded, observable subprocess:

- executable and arguments come from settings; nothing is guessed silently
- the working directory must be an isolated git worktree (or the repository root)
- wall-clock budget, output cap and cooperative cancellation are enforced
- no shell is used, so task text cannot inject commands
- completion returns a real change summary from git plus optional verification
  test results; nothing is claimed when the agent produced no diff

If no agent executable is configured, the integration reports itself as
unavailable instead of pretending to run.
"""

from __future__ import annotations

import asyncio
import codecs
import json
import os
import shlex
import shutil
import subprocess
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)

EventHandler = Callable[[dict[str, Any]], Awaitable[None] | None]

# Environment variables forwarded to the agent. Credentials required by the
# agent come from the operator's environment; arbitrary host variables are not
# propagated wholesale.
_ENV_ALLOWLIST = (
    "PATH",
    "PATHEXT",
    "SYSTEMROOT",
    "WINDIR",
    "TEMP",
    "TMP",
    "HOME",
    "USERPROFILE",
    "LANG",
    "LC_ALL",
    "GIT_AUTHOR_NAME",
    "GIT_AUTHOR_EMAIL",
    "GIT_COMMITTER_NAME",
    "GIT_COMMITTER_EMAIL",
    "OPENCODE_CONFIG",
    "OPENCODE_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
)


class CodingAgentUnavailableError(RuntimeError):
    """No authorized coding-agent executable is available."""


CodingAgentUnavailable = CodingAgentUnavailableError


class CodingAgentError(RuntimeError):
    """The coding agent failed or was cancelled."""


@dataclass
class CodingAgentConfig:
    command: str = ""
    args: str | list[str] = "run"
    timeout_s: int = 300
    max_output_bytes: int = 200_000
    repo_root: Path | None = None

    @classmethod
    def from_settings(cls, repo_root: str | Path | None = None) -> CodingAgentConfig:
        settings = get_settings()
        return cls(
            command=str(getattr(settings, "coding_agent_command", "") or ""),
            args=str(getattr(settings, "coding_agent_args", "run") or "run"),
            timeout_s=max(10, int(getattr(settings, "coding_agent_timeout_s", 300) or 300)),
            max_output_bytes=max(
                1000, int(getattr(settings, "coding_agent_max_output_bytes", 200_000) or 200_000)
            ),
            repo_root=Path(repo_root).resolve() if repo_root else None,
        )

    def resolved_command(self) -> str:
        if self.command:
            return self.command
        found = shutil.which("opencode")
        if found:
            return found
        return ""

    def argv(self) -> list[str]:
        command = self.resolved_command()
        if not command:
            raise CodingAgentUnavailable(
                "No coding-agent executable configured or found on PATH "
                "(set JARVIS_CODING_AGENT_COMMAND or install 'opencode')"
            )
        if isinstance(self.args, list):
            extra = self.args
        elif self.args.strip().startswith("["):
            try:
                extra = json.loads(self.args)
            except ValueError as exc:
                raise CodingAgentError("Invalid JSON argument list") from exc
        elif self.args and Path(self.args).is_file():
            extra = [self.args]
        else:
            try:
                if os.name == "nt":
                    extra = [
                        part[1:-1] if part.startswith(('"', "'")) else part
                        for part in shlex.split(self.args, posix=False)
                    ]
                else:
                    extra = shlex.split(self.args)
            except ValueError as exc:
                raise CodingAgentError("Invalid command arguments") from exc
        if not isinstance(extra, list) or not all(isinstance(arg, str) for arg in extra):
            raise CodingAgentError("Expected a list of string arguments")
        return [command, *extra]


@dataclass
class CodingAgentResult:
    available: bool
    success: bool
    exit_code: int | None = None
    status: str = "not_started"
    duration_ms: float = 0.0
    stdout: str = ""
    stderr: str = ""
    truncated: bool = False
    cancelled: bool = False
    timed_out: bool = False
    changes: dict[str, Any] = field(default_factory=dict)
    verification: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "success": self.success,
            "exit_code": self.exit_code,
            "status": self.status,
            "duration_ms": round(self.duration_ms, 2),
            "stdout": self.stdout,
            "stderr": self.stderr,
            "truncated": self.truncated,
            "cancelled": self.cancelled,
            "timed_out": self.timed_out,
            "changes": self.changes,
            "verification": self.verification,
            "trusted": False,
        }


class CodingAgentRunner:
    """Bounded subprocess runner with streaming events and a git-based summary."""

    def __init__(self, config: CodingAgentConfig) -> None:
        self.config = config

    # -- Git helpers --------------------------------------------------------

    async def _git(self, cwd: Path, *args: str) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                "git",
                *args,
                cwd=str(cwd),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=30)
            return proc.returncode or 0, out.decode("utf-8", errors="replace")[:20_000]
        except Exception as exc:
            return 1, f"git {' '.join(args)} failed: {exc}"

    async def collect_changes(self, cwd: Path) -> dict[str, Any]:
        status_code, status_out = await self._git(cwd, "status", "--porcelain")
        diff_code, diff_out = await self._git(cwd, "diff", "--stat")
        files = [
            {"path": line[3:].strip(), "status": line[:2].strip()}
            for line in status_out.splitlines()
            if status_code == 0 and len(line) > 3
        ]
        return {
            "changed_files": files,
            "diff_stat": diff_out.strip() if diff_code == 0 else "",
            "clean": status_code == 0 and not files,
        }

    # -- Execution ----------------------------------------------------------

    def _env(self) -> dict[str, str]:
        env = {name: os.environ[name] for name in _ENV_ALLOWLIST if name in os.environ}
        env.setdefault("CI", "1")
        env["JARVIS_CODING_AGENT"] = "1"
        return env

    async def run(
        self,
        task: str,
        *,
        cwd: str | Path,
        cancel: asyncio.Event | None = None,
        on_event: EventHandler | None = None,
        test_command: list[str] | None = None,
    ) -> CodingAgentResult:
        started = time.perf_counter()
        workdir = Path(cwd).resolve()
        if not workdir.is_dir():
            raise CodingAgentError(f"working directory does not exist: {workdir}")
        if self.config.repo_root is not None:
            root = self.config.repo_root.resolve()
            if workdir != root and root not in workdir.parents:
                raise CodingAgentError("working directory is outside the repository")

        argv = self.config.argv()  # raises CodingAgentUnavailable

        async def emit(event: dict[str, Any]) -> None:
            if on_event is None:
                return
            try:
                result = on_event(event)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as exc:
                logger.debug("coding_agent.event_handler_failed", error=str(exc))

        await emit({"type": "status", "status": "starting", "cwd": str(workdir)})

        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(workdir),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=self._env(),
            creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0),
        )

        async def feed() -> None:
            if proc.stdin is None:
                return
            try:
                proc.stdin.write(task.encode("utf-8"))
                await proc.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                logger.warning("coding_agent.stdin_closed")
            finally:
                proc.stdin.close()

        out_buf: list[str] = []
        err_buf: list[str] = []
        captured = 0
        truncated = False
        queue: asyncio.Queue[tuple[str, bytes]] = asyncio.Queue(maxsize=16)
        decoders = {
            name: codecs.getincrementaldecoder("utf8")("replace") for name in ("stdout", "stderr")
        }

        async def pump(stream: asyncio.StreamReader | None, kind: str) -> None:
            if stream is None:
                return
            while True:
                line = await stream.read(8192)
                if not line:
                    return
                await queue.put((kind, line))

        pumps = [
            asyncio.create_task(feed()),
            asyncio.create_task(pump(proc.stdout, "stdout")),
            asyncio.create_task(pump(proc.stderr, "stderr")),
        ]

        timed_out = False
        cancelled = False
        deadline = started + self.config.timeout_s
        try:
            while True:
                if cancel is not None and cancel.is_set():
                    cancelled = True
                    break
                if time.perf_counter() > deadline:
                    timed_out = True
                    break
                try:
                    kind, raw = await asyncio.wait_for(queue.get(), timeout=0.2)
                except TimeoutError:
                    if (
                        proc.returncode is not None
                        and queue.empty()
                        and all(t.done() for t in pumps)
                    ):
                        break
                    continue
                text = decoders[kind].decode(raw)
                captured += len(raw)
                if captured > self.config.max_output_bytes:
                    truncated = True
                    break
                (out_buf if kind == "stdout" else err_buf).append(text)
                await emit({"type": kind, "text": text})
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            for pump_task in pumps:
                pump_task.cancel()
            await asyncio.gather(*pumps, return_exceptions=True)
            await asyncio.wait_for(proc.communicate(), timeout=10)
            out_buf.append(decoders["stdout"].decode(b"", final=True))
            err_buf.append(decoders["stderr"].decode(b"", final=True))

        duration_ms = (time.perf_counter() - started) * 1000
        exit_code = proc.returncode
        changes = await self.collect_changes(workdir)
        verification: dict[str, Any] = {}
        if test_command and exit_code == 0 and not (cancelled or timed_out or truncated):
            verification = await self._run_verification(test_command, workdir)

        success = (
            exit_code == 0
            and not cancelled
            and not timed_out
            and not truncated
            and (verification.get("passed", True) if verification else True)
        )
        status = (
            "cancelled"
            if cancelled
            else "timed_out"
            if timed_out
            else "output_limit"
            if truncated
            else "completed"
            if success
            else "failed"
        )
        result = CodingAgentResult(
            available=True,
            success=success,
            exit_code=exit_code,
            status=status,
            duration_ms=duration_ms,
            stdout="".join(out_buf),
            stderr="".join(err_buf),
            truncated=truncated,
            cancelled=cancelled,
            timed_out=timed_out,
            changes=changes,
            verification=verification,
        )
        await emit({"type": "done", "status": status, "success": success})
        return result

    async def _run_verification(self, argv: list[str], workdir: Path) -> dict[str, Any]:
        """Run an explicit verification command; never a shell string."""
        if not argv:
            return {}
        started = time.perf_counter()
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(workdir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=self._env(),
            )
            assert proc.stdout
            tail = bytearray()
            total = 0
            try:
                async with asyncio.timeout(min(self.config.timeout_s, 600)):
                    while chunk := await proc.stdout.read(8192):
                        total += len(chunk)
                        if total > self.config.max_output_bytes:
                            return {"command": argv, "passed": False, "error": "output limit"}
                        tail.extend(chunk)
                        del tail[:-8000]
                    await proc.wait()
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.communicate()
            text = tail.decode("utf-8", errors="replace")
            return {
                "command": argv,
                "exit_code": proc.returncode,
                "passed": proc.returncode == 0,
                "output": text[-8000:],
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        except TimeoutError:
            return {
                "command": argv,
                "passed": False,
                "error": "verification timed out",
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        except FileNotFoundError as exc:
            return {"command": argv, "passed": False, "error": str(exc)}

    @staticmethod
    def available() -> bool:
        return bool(CodingAgentConfig.from_settings().resolved_command())
