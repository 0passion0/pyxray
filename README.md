# pyxray

> 生产级、绝对无侵入的 Python 实时运行诊断、真实内存剖析与交互式回放工具。

`pyxray` 面向线上多进程 Python 服务（特别是 **Django / Gunicorn / uWSGI** 与 **FastAPI / Uvicorn / ASGI**），在不中断、不重启、不修改业务代码、不注入探针的前提下，通过外部无阻塞采样持续记录最近 60 秒（可配置）的进程树、线程调用栈与 Linux 真实内存拓扑，并一键导出**零 CDN、单文件可离线运行的交互式 HTML 诊断回放报告**。

---

## 核心特性

- **绝对无侵入与生产安全**
  - 严禁修改目标代码，严禁使用会暂停进程的 `gdb` 或 `sys.settrace`。
  - 底层优先封装 `py-spy --nonblocking --idle --subprocesses`，并结合 `psutil` 与 Linux `/proc` 采集 CPU、真实内存、线程数、打开文件句柄（FD）与 TCP 连接数。
  - 环境缺少 `py-spy` 或缺少 `CAP_SYS_PTRACE` 权限时，输出清晰的中文原因说明与一键修复命令，不直接崩溃，并可自动降级为只读 `/proc` 观测模式。
- **开箱即用的多进程服务发现**
  - 原生支持 `--systemd <service_name>`（自动解析 `MainPID` 与 `cgroup`）、`--supervisor <program_name>`（兼容单个进程与 `myapi:*` 进程组）、`--pid <pid>` 及 `--match <关键字>`。
  - 自动还原 `Master -> Worker -> Subprocess` 进程树，识别框架与服务器类型（Django / FastAPI / Celery / Gunicorn / Uvicorn）。
- **并发进程 · 线程 · 调用链实时运行拓扑图**
  - 按 `Master / P1 — 并发执行 — P2` 结构直观展现多进程并发状态、各进程 CPU% / 真实内存 PSS / FD / TCP、向下分叉的线程节点（带事件等待/阻塞自环 `↻` 及通俗中文「现在在干嘛」状态）与下方展开的实时调用链。
  - 与 60 秒时间轴滑块和 `0.5x / 1x / 2x / 5x` 回放器实时联动，点击任意节点即刻聚焦详情。
- **真实内存占用与形态剖析（PSS / USS / CoW）**
  - 通过只读 Linux `/proc/<pid>/smaps_rollup` 与 `/proc/<pid>/smaps`，精准区分**服务真实物理内存（PSS）**与虚高叠加的**表观 RSS**。
  - 自动识别并归类内存占用形态：**内存持续堆积（疑似泄漏）**、**多进程重复定义 / CoW 失效**、**瞬时大对象峰值**、**原生 C 扩展（`.so`）**与**线程栈 / FD / TCP 缓冲**，给出可执行优化建议。
- **Python / Django / FastAPI 智能体检引擎**
  - 自动检测 FastAPI 主事件循环同步阻塞、Django ORM 慢 SQL 查询、多线程锁竞争、疑似卡死线程、CPU 业务热点函数与内存异常增长。
- **零外部依赖单文件交互式 HTML 报告**
  - 采用字符串与栈帧整型字典去重压缩（典型去重率 > 98%），将 60 秒全量多进程回放数据内嵌为单个离线 `.html` 文件，支持任意浏览器双击直接打开与分享。

---

## 系统架构

```text
                      ┌──────────────────────────────────────────┐
                      │         Target Python Service            │
                      │  Master (Gunicorn / Uvicorn / Celery)    │
                      │    ├── Worker P1 (MainThread + Pool...)  │
                      │    └── Worker P2 (MainThread + Pool...)  │
                      └───────────────────┬──────────────────────┘
                                          │ Non-blocking Read Only
                  ┌───────────────────────┴───────────────────────┐
                  ▼                                               ▼
    py-spy (--nonblocking --idle                    Linux /proc & psutil
            --subprocesses)                     (smaps_rollup / smaps / task)
                  │                                               │
                  └───────────────────────┬───────────────────────┘
                                          ▼
                   ┌─────────────────────────────────────────────┐
                   │   Sliding Window RingBuffer (Default 60s)   │
                   └──────────────────────┬──────────────────────┘
                                          ▼
            ┌─────────────────────────────┴─────────────────────────────┐
            ▼                                                           ▼
  Stack & Framework Rules Engine                          Real Memory Forensics Engine
  (Event Loop / ORM / Lock / Stuck / CPU)                 (PSS/USS/CoW / Leak vs Duplicate)
            │                                                           │
            └─────────────────────────────┬─────────────────────────────┘
                                          ▼
            ┌─────────────────────────────┴─────────────────────────────┐
            ▼                                                           ▼
  Standalone Zero-CDN HTML Report                         Web Diagnostics & Replay Studio
  (Swimlane + Live Topology + Memory + Flamegraph)        (React + Express Local Server)
```

---

## 目录结构

```text
.
├── pyxray/                     # Python 核心诊断引擎与 CLI
│   ├── cli.py                  # CLI 入口（list / watch / record / env-check）
│   ├── models.py               # 数据模型、滑动窗口 RingBuffer 与字典压缩编码器
│   ├── demo_presets.py         # 60 秒 FastAPI / Django 多进程示例报告生成器
│   ├── discovery/              # 服务发现与资源采集（systemd / supervisor / procfs / memory）
│   ├── sampler/                # 无阻塞采样器（py-spy 解析、环境检测、/proc 降级）
│   ├── analyzer/               # 智能体检规则引擎（框架栈帧分类、阻塞/热点与内存剖析）
│   ├── ui/                     # 终端 watch 实时看板（支持快捷键 e 无卡顿导出）
│   └── report/                 # 零 CDN 单文件 HTML 报告生成器与内嵌模板
├── src/                        # Web 诊断与回放工作台（React + TypeScript + Tailwind）
│   ├── components/             # 概览、泳道回放、实时拓扑图、调用栈分栏、内存剖析、火焰图
│   ├── utils/                  # 前端回放引擎、拓扑布局与 node:test 单元测试
│   └── types/                  # 前后端共享报告数据结构定义
├── examples/                   # 生产故障注入靶场（FastAPI 事件循环阻塞 / Django ORM 与锁竞争）
├── tests/                      # Python 单元测试套件
├── scripts/                    # Git Hook 安装等工程脚本
├── server.ts                   # 本地全栈 Express API 服务
└── reports/                    # 生成的离线 HTML 与 JSON 诊断报告
```

---

## 快速开始

### 1. Python CLI 安装与使用

要求 Python `>= 3.10`（建议在 Linux 生产环境安装 `py-spy` 与 `psutil` 获得完整栈帧采集能力）：

```bash
pip install -e .
```

常用诊断命令：

```bash
# 1. 自动发现当前机器运行的 Python / Django / FastAPI 服务
pyxray list

# 2. 检查当前环境是否具备 py-spy 与 CAP_SYS_PTRACE 权限
pyxray env-check

# 3. 实时监控 systemd 服务（终端内按 e 一键导出最近 60 秒离线 HTML 报告）
sudo pyxray watch --systemd orders-fastapi.service --window 60

# 4. 定向无侵入录制 supervisor 进程组 60 秒并生成报告
sudo pyxray record --supervisor "ecommerce_django:*" --duration 60 --output reports/django.html

# 5. 通过 PID 或命令行关键字兜底采样
sudo pyxray record --pid 20410 --duration 60 --output reports/service.html
sudo pyxray record --match uvicorn --duration 60 --output reports/uvicorn.html
```

### 2. 启动 Web 诊断与回放工作台

要求 Node.js `>= 20`：

```bash
npm install
python3 -m pyxray.demo_presets   # 生成 FastAPI & Django 60s 演示报告
npm run dev                      # 启动工作台：http://localhost:3000
```

在 Web 工作台中可以：
- 切换查看 60 秒 FastAPI / Django 诊断报告，或前往「服务发现与采样」页一键启动靶场进行实时采样录制。
- 使用「时间轴模拟回放」「真实内存与占用诊断」「60s 聚合火焰图与热点」三个视图交互式排查。
- 点击右上角「导出单文件 HTML」直接下载零外部依赖的离线交互报告。

---

## 生产环境权限说明

外部无阻塞读取目标 Python 进程内存栈通常需要 `root` 或 `CAP_SYS_PTRACE` 能力：

```bash
# 方式一：使用 sudo 执行
sudo pyxray record --systemd myapi.service --duration 60

# 方式二：仅为 py-spy 授予只读 ptrace 能力（无需全程 root）
sudo setcap cap_sys_ptrace=ep "$(which py-spy)"

# Docker / Kubernetes 容器内排查需添加 SYS_PTRACE 能力
docker run --cap-add=SYS_PTRACE ...
```

---

## 测试与校验

提交代码前请确保以下全部检查通过：

```bash
# Python 核心引擎、服务发现、内存剖析与零 CDN 报告单元测试
python3 -m unittest discover -s tests -v

# TypeScript 回放引擎与拓扑布局单元测试
npx --yes tsx --test src/utils/replayEngine.test.ts

# TypeScript 严格类型检查与生产构建
npm run lint
npm run build
```

---

## Git 规范与贡献指南

本项目严格遵循 **Conventional Commits** 提交规范与分支管理流程，详细说明见 [CONTRIBUTING.md](./CONTRIBUTING.md) 与 [CHANGELOG.md](./CHANGELOG.md)。

一键初始化本地提交模板与 `commit-msg` 校验钩子：

```bash
bash scripts/install-git-hooks.sh
```

## License

Apache-2.0
