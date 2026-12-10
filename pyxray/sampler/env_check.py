"""Environment preflight checks for py-spy, CAP_SYS_PTRACE, Yama ptrace_scope, and psutil."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import shutil
from typing import Dict, List, Optional


@dataclass
class EnvIssue:
    code: str
    severity: str  # "error" | "warning"
    title: str
    explanation: str
    fix_command: str


@dataclass
class EnvironmentCheckResult:
    pyspy_path: Optional[str]
    has_psutil: bool
    has_rich: bool
    has_typer: bool
    is_root: bool
    has_cap_sys_ptrace: bool
    ptrace_scope: Optional[int]
    ready_for_pyspy: bool
    issues: List[EnvIssue] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "pyspyPath": self.pyspy_path,
            "hasPsutil": self.has_psutil,
            "hasRich": self.has_rich,
            "hasTyper": self.has_typer,
            "isRoot": self.is_root,
            "hasCapSysPtrace": self.has_cap_sys_ptrace,
            "ptraceScope": self.ptrace_scope,
            "readyForPyspy": self.ready_for_pyspy,
            "issues": [
                {
                    "code": i.code,
                    "severity": i.severity,
                    "title": i.title,
                    "explanation": i.explanation,
                    "fixCommand": i.fix_command,
                }
                for i in self.issues
            ],
        }


def _check_cap_sys_ptrace() -> bool:
    """Bit 19 in Linux CapEff represents CAP_SYS_PTRACE."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("CapEff:"):
                    hex_val = line.split(":", 1)[1].strip()
                    cap_eff = int(hex_val, 16)
                    return bool(cap_eff & (1 << 19))
    except OSError:
        pass
    return os.geteuid() == 0 if hasattr(os, "geteuid") else False


def _read_ptrace_scope() -> Optional[int]:
    try:
        with open("/proc/sys/kernel/yama/ptrace_scope", "r", encoding="utf-8") as f:
            val = f.read().strip()
            return int(val) if val.isdigit() else None
    except OSError:
        return None


def _has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except ImportError:
        return False


def check_sampling_environment(pyspy_bin: str = "py-spy") -> EnvironmentCheckResult:
    """Inspect host readiness for non-blocking py-spy sampling and emit Chinese fix tips."""
    pyspy_path = shutil.which(pyspy_bin)
    has_psutil = _has_module("psutil")
    has_rich = _has_module("rich")
    has_typer = _has_module("typer")
    is_root = os.geteuid() == 0 if hasattr(os, "geteuid") else False
    has_cap = _check_cap_sys_ptrace()
    ptrace_scope = _read_ptrace_scope()

    issues: List[EnvIssue] = []

    if pyspy_path is None:
        issues.append(
            EnvIssue(
                code="MISSING_PYSPY",
                severity="error",
                title="未检测到外部无阻塞采样器 py-spy",
                explanation=(
                    "pyxray 依赖 py-spy (--nonblocking --idle --subprocesses) 从目标进程内存安全读取 "
                    "Python 调用栈，不会暂停或侵入线上业务。当前 PATH 中未找到 py-spy 可执行文件；"
                    "在未安装时可自动切换至 /proc 线程内核态观测降级模式。"
                ),
                fix_command="pip install py-spy && py-spy --version",
            )
        )

    if not is_root and not has_cap:
        issues.append(
            EnvIssue(
                code="MISSING_CAP_SYS_PTRACE",
                severity="error",
                title="缺少 CAP_SYS_PTRACE 或 root 采样权限",
                explanation=(
                    "Linux 内核要求读取其他进程内存时具备 root 权限或 CAP_SYS_PTRACE 能力。"
                    "若运行在 Docker / Kubernetes 容器中，请为诊断容器添加 SYS_PTRACE 能力。"
                ),
                fix_command="sudo setcap cap_sys_ptrace=ep $(which py-spy)  # 或使用 sudo pyxray ...",
            )
        )

    if ptrace_scope is not None and ptrace_scope >= 1 and not is_root and not has_cap:
        issues.append(
            EnvIssue(
                code="YAMA_PTRACE_RESTRICTED",
                severity="warning",
                title=f"系统 Yama ptrace_scope={ptrace_scope} 限制跨进程观测",
                explanation=(
                    "内核安全策略限制非父进程调用 process_vm_readv 读取目标进程堆栈。"
                ),
                fix_command="sudo sysctl -w kernel.yama.ptrace_scope=0",
            )
        )

    if not has_psutil:
        issues.append(
            EnvIssue(
                code="MISSING_PSUTIL",
                severity="warning",
                title="未安装 psutil，已自动启用原生 Linux /proc 采集兜底",
                explanation=(
                    "安装 psutil 可进一步丰富跨平台网络连接与进程指标；当前已无缝启用原生 /proc 解析。"
                ),
                fix_command="pip install psutil rich typer",
            )
        )

    ready = pyspy_path is not None and (is_root or has_cap)
    return EnvironmentCheckResult(
        pyspy_path=pyspy_path,
        has_psutil=has_psutil,
        has_rich=has_rich,
        has_typer=has_typer,
        is_root=is_root,
        has_cap_sys_ptrace=has_cap,
        ptrace_scope=ptrace_scope,
        ready_for_pyspy=ready,
        issues=issues,
    )


def format_env_diagnostics_text(result: EnvironmentCheckResult) -> str:
    """Render clean, actionable Chinese diagnostics for CLI output."""
    lines = [
        "=== pyxray 采样环境体检 ===",
        f"• py-spy 路径      : {result.pyspy_path or '未安装 (将支持 /proc 降级观测)'}",
        f"• 权限/能力        : {'root' if result.is_root else '非 root'} | CAP_SYS_PTRACE={'已具备' if result.has_cap_sys_ptrace else '缺失'}",
        f"• ptrace_scope     : {result.ptrace_scope if result.ptrace_scope is not None else '未知'}",
        f"• psutil / rich    : psutil={'OK' if result.has_psutil else '/proc兜底'} | rich={'OK' if result.has_rich else '纯文本兜底'}",
    ]
    if result.issues:
        lines.append("")
        lines.append("诊断提示与一键修复命令：")
        for idx, issue in enumerate(result.issues, 1):
            tag = "[需处理]" if issue.severity == "error" else "[建议]"
            lines.append(f"  {idx}. {tag} {issue.title}")
            lines.append(f"     原因: {issue.explanation}")
            lines.append(f"     修复: {issue.fix_command}")
    else:
        lines.append("• 状态             : 环境完全就绪，支持零侵入 py-spy 非阻塞采样。")
    return "\n".join(lines)
