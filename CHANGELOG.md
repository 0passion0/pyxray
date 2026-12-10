# Changelog

本项目版本遵循 [Semantic Versioning](https://semver.org/)，变更记录格式遵循 [Keep a Changelog](https://keepachangelog.com/)。

## [0.1.0] - 2026-12-10

### Added
- **无侵入采样与服务发现引擎（`pyxray`）**
  - 支持 `--systemd`、`--supervisor`（含进程组 `:*`）、`--pid`、`--match` 自动发现并还原 `Master -> Worker -> Subprocess` 进程树。
  - 集成 `py-spy --nonblocking --idle --subprocesses` 采样解析、Linux `/proc` 只读降级观测、权限环境体检与 60 秒滑动时间窗环形缓冲区。
  - 提供 `pyxray list`、`pyxray watch`（支持快捷键 `e` 后台导出）、`pyxray record` 与 `pyxray env-check` 完整 CLI。
- **并发进程 · 线程 · 调用链实时运行拓扑图**
  - 按多进程并发关系展示每个节点的实时 CPU%、真实内存 PSS/RSS、FD/TCP、线程自环 `↻`、通俗中文执行状态与垂直调用链，与时间轴回放实时联动。
- **真实内存与占用诊断引擎（PSS / USS / CoW）**
  - 解析 Linux `/proc/<pid>/smaps_rollup` 与 `smaps`，对比真实物理内存（PSS）与表观 RSS。
  - 自动归因「内存持续堆积」「多进程重复定义 / CoW 失效」「瞬时大对象峰值」「原生 C 扩展」与「线程栈/IO 缓冲」。
- **框架智能诊断与零 CDN 单文件 HTML 报告**
  - 内置 Python / Django（WSGI）/ FastAPI（ASGI）诊断规则、60 秒聚合火焰图与 Obsidian Carbon 风格 Web 诊断工作台及离线单文件 HTML 模板。
- **Git 工程规范与仓库治理**
  - 补充 `README.md`、`CONTRIBUTING.md`、`.gitattributes`、`.gitmessage`、GitHub PR/Issue 模板、CI 工作流与本地 Commit Hook 安装脚本。
