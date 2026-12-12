# pyxray 1.0

[English](README.md) · [架构与报告格式](docs/architecture.md) · [变更记录](CHANGELOG.md)

用一个本机工作台排查运行中的 Python 服务。选择服务后，pyxray 持续保留最近一分钟。遇到卡顿时保存窗口，点击异常对齐线程、调用栈与源码，再将现场打包成可离线打开的 HTML。

![模拟订单服务在第 6 秒出现事件循环阻塞，工作台定位到 orders.py 第 22 行](docs/images/studio.png)

## 在本机启动

在 Linux 或 Windows 上使用 Python 3.10–3.13。建议先激活独立的虚拟环境，在本仓库根目录执行以下命令。前端已随包构建，日常运行无需 Node.js。

```bash
python -m pip install .
pyxray env-check
pyxray serve --source-root ./my-project
```

把 `./my-project` 换成已有的业务项目目录。未指定源码目录时直接运行 `pyxray serve`，仍可查看栈帧位置。可重复传入 `--source-root`。当前版本尚未发布到 PyPI，可在仓库中依次运行 `python -m pip install build`、`python -m build --wheel` 和 `python -m pip install ./dist/pyxray-1.0.0-py3-none-any.whl`，构建并安装 wheel。

打开 [本机工作台](http://127.0.0.1:3000)。`--port` 可更换端口，服务只绑定 IPv4 回环地址。只在受信任的单用户机器上运行，避免代理或转发这个端口。本机其他用户或程序也可能访问工作台。

## 从卡顿定位到代码

1. 在「进程发现」搜索服务名、PID、框架或命令行。核对进程树，点击「启动实时监控」。默认每 500 ms 采样一次。可在设置中更改下一次会话的间隔、窗口和严格模式。
2. 刚发生的问题用「保存现场」。可复现的问题用「定时录制」，从现在起录制 1–1800 秒，也可提前结束。多个页面共享一个会话。切换页面或关闭浏览器后继续采样，点「停止监控」结束采样，业务进程继续运行。
3. 点击异常或时间轴标记，查看相应线程和代码位置。拖动时间轴逐帧定位，按住 Shift 拖出区间。滚轮缩放，超过 6 个线程时按住 Ctrl 滚动缩放。焦点在工作区时按空格播放或暂停，方向键逐帧查看。「实时」回到最新窗口。
4. [拓扑](docs/images/topology.png)展示调用关系，[火焰图](docs/images/flame.png)按整个窗口汇总活跃栈，[内存视图](docs/images/memory.png)支持跳到进程 RSS 峰值。源码面板可搜索、切换文件，点击已采样的行回到对应快照。拖动分隔条调整栏宽，[窄屏](docs/images/mobile.png)通过抽屉查看进程与源码。
5. 在「报告库」搜索、按健康状态筛选、导入 JSON、下载 HTML 或 JSON、确认删除。默认目录为 `~/.pyxray/reports`，可通过 `--reports-dir` 更改。旧版 schema 1.0 JSON 可只读回放，历史 HTML 仍可独立打开。

没有合适的业务进程时，可在「示例」使用模拟数据，或下载仓库内的 [FastAPI](reports/fastapi_event_loop_demo.html) 和 [Django](reports/django_orm_lock_demo.html) 单文件示例后双击打开。

## 分享前检查内容

**完整报告保留主机名、路径和原始启动参数，可能包含密码、令牌、密钥及完整业务源码。** 工作台会在保存、录制与下载前提示。请限制报告库及导出文件的访问权限。`pyxray list --json` 也会输出启动命令。

- 仅采集授权目录内、命中栈帧的 `.py` 和 `.pyw` 文件，跳过常见虚拟环境及第三方包目录。记录采样时磁盘上的文件内容和 SHA-256 版本。磁盘文件与已经载入的代码可能不同。
- 不采集环境变量和运行时局部变量。脱敏副本移除源码、主机名、服务名与启动命令，仍可能包含路径、函数名、线程名和业务标识。分享前请复核。
- 完整 CLI 导出需要交互确认。非交互任务须明确选择 `--confirm-sensitive-export` 或 `--redact`。两项互斥。导出路径存在时会以原子替换方式覆盖。

## 命令行

```bash
pyxray list
pyxray watch --pid 1234 --window 60 --interval 500
pyxray record --pid 1234 -d 30 --source-root ./my-project -o incident.html --json-out incident.json
pyxray record --match orders.py -d 10 --redact -o share.html
pyxray watch --systemd orders.service
pyxray record --supervisor "orders:*" -d 30 --strict-pyspy --redact
```

- `--interval` 使用毫秒，范围为 100–60000。`--duration`、`--window`、`--stuck-threshold` 使用秒。`watch` 中按 `e` 导出当前窗口，按 `q` 退出。
- `--pid` 精确选择进程，`--match` 会匹配多个 Python 进程。Linux 可指定 systemd 或 Supervisor，Windows 服务通过发现页或 PID 选择。
- 工作台和报告默认跟随浏览器语言，CLI 跟随系统区域设置。界面右上角切换中英文。CLI 通过 `pyxray list --lang zh`、`--lang en` 或 `--lang auto` 记住偏好或恢复自动选择。

## 数据边界

| 指标 | Linux | Windows |
| --- | --- | --- |
| 进程树、CPU、线程、TCP、Python 栈 | 支持 | 支持 |
| 常驻内存和系统资源 | RSS、文件描述符 | 工作集、句柄 |
| USS | 视权限而定 | 视权限而定 |
| PSS、共享页与映射 | 读取 smaps，视权限而定 | 不可用 |

首次采样尚无 CPU 差值。缺失指标显示为横线。若系统禁止读取 Python 栈，会展示可用的系统指标和失败原因。严格模式在栈采样失败时停止。环境检查只能确认工具是否可用，最终权限取决于目标和系统配置。

采样有时间间隔，短调用可能被漏过。热点比例代表样本频率。调用栈停滞、内存增长和高私有页占比提供排查线索，不能单独证明死锁、泄漏、重复加载量或写时复制失效。

[构建、测试与 API 说明](docs/architecture.md) · [贡献指南](CONTRIBUTING.md) · [Apache-2.0](LICENSE)
