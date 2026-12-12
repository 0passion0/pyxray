# Changelog

本项目版本遵循 [Semantic Versioning](https://semver.org/)，变更记录格式遵循 [Keep a Changelog](https://keepachangelog.com/)。

## [1.0.0] - 2026-12-12

### 工作台与离线分析

- 新增 `pyxray serve`，默认通过 `127.0.0.1:3000` 提供本地进程发现、实时监控、报告库与独立模拟示例。前端资源内置在 Python 包中。
- 共享 React 回放界面支持缩放、选区、倍速播放、异常跳转、进程树、调用栈、拓扑、火焰图、内存峰值及版本化源码。新增中英文偏好、可调整分栏及窄屏抽屉。
- 默认保留最近 60 秒。保存现场和定时录制可独立进行。多个浏览器页面共享一个采样会话。

### 采样与证据

- Windows 和 Linux 使用结构化 py-spy 采样，修复 Windows 终端启动、盘符路径和不受支持的 dump 参数。采样失败时保留系统指标并标记失败原因，严格模式会停止。
- 按进程创建时间识别 PID 复用。复用进程树，限制并发数量，缓存栈帧。系统指标根据平台和权限显示，首次 CPU 差值以及缺失指标标记不可用。
- 分析逻辑读取不可变快照。热点指向实际栈帧，异常包含证据时间区间。内存增长与共享问题按实测值和假设分别呈现。

### 导出及迁移

- 新报告使用 schema 2.0。可导入 1.0 JSON 只读回放，旧 HTML 保持独立。新 HTML 与 JSON 逐文件原子写入。
- `--source-root` 可重复授权项目目录，报告可包含完整业务源码和敏感启动参数。完整导出要求确认。非交互脚本须指定 `--confirm-sensitive-export` 或 `--redact`。
- `--interval` 单位为毫秒，其余时间参数使用秒。Express 接口迁移到 FastAPI `/api/v1`，开发模式使用 `npm run dev` 监听前端构建并单独启动 Python 服务。
- 新增 Linux 与 Windows Python 3.10–3.13 测试矩阵、浏览器回放验证、长期采样与 wheel 安装检查。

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
