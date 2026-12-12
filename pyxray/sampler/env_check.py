"""Check installed capabilities. Only an actual dump can establish target access."""

import importlib.util
import platform
import shutil
import sys
import sysconfig
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EnvironmentCheckResult:
    pyspy_path: str | None
    has_psutil: bool

    @property
    def ready_for_pyspy(self):
        return self.pyspy_path is not None

    def to_dict(self):
        result = dict(
            platform=platform.system(),
            pyspyPath=self.pyspy_path,
            readyForPyspy=self.ready_for_pyspy,
            hasPsutil=self.has_psutil,
        )
        if sys.platform == "linux":
            try:
                status = Path("/proc/self/status").read_text()
                result["hasCapSysPtrace"] = bool(int(status.split("CapEff:")[1].split()[0], 16) & (1 << 19))
                result["ptraceScope"] = int(Path("/proc/sys/kernel/yama/ptrace_scope").read_text())
            except (OSError, IndexError, ValueError):
                pass
        return result


def check_sampling_environment(pyspy_bin="py-spy"):
    path = shutil.which(pyspy_bin, path=sysconfig.get_path("scripts")) if pyspy_bin == "py-spy" else None
    path = path or shutil.which(pyspy_bin)
    return EnvironmentCheckResult(path, importlib.util.find_spec("psutil") is not None)


def format_env_diagnostics_text(result, lang="zh"):
    title = "环境体检" if lang == "zh" else "Environment check"
    hint = (
        ("权限以实际采样结果为准" if lang == "zh" else "Access depends on the target")
        if result.ready_for_pyspy
        else "pip install py-spy"
    )
    return "\n".join([title, *(f"{k} = {v}" for k, v in result.to_dict().items()), hint])
