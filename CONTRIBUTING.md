# 贡献与 Git 工程规范（CONTRIBUTING）

感谢关注并参与 `pyxray` 开发。为保证代码质量、提交历史清晰可追溯以及生产诊断工具的绝对安全性，请遵循以下 Git 工作流与工程规范。

---

## 1. 分支管理规范

采用精简 Git Flow 模型，所有分支名称统一使用**小写字母 + 短横线（kebab-case）**：

| 分支前缀 | 用途 | 命名示例 | 合并目标 |
| :--- | :--- | :--- | :--- |
| `main` | 生产稳定发布分支，禁止直接 push | `main` | — |
| `develop` | 日常集成测试分支 | `develop` | `main` |
| `feat/` | 新功能开发 | `feat/memory-cow-forensics` | `develop` / `main` |
| `fix/` | 缺陷修复 | `fix/pyspy-idle-thread-parse` | `develop` / `main` |
| `perf/` | 采样性能与报告体积优化 | `perf/compact-frame-interning` | `develop` / `main` |
| `refactor/` | 重构（不改变外部行为） | `refactor/topology-svg-layout` | `develop` / `main` |
| `docs/` | 文档与注释更新 | `docs/add-git-conventions` | `develop` / `main` |
| `test/` | 测试用例补充与靶场优化 | `test/add-smaps-unit-tests` | `develop` / `main` |
| `chore/` | 构建脚本、依赖、CI 配置 | `chore/setup-github-ci` | `develop` / `main` |
| `hotfix/` | 线上紧急故障修复 | `hotfix/procfs-permission-guard` | `main` & `develop` |

---

## 2. Commit Message 规范（Conventional Commits）

所有提交信息必须遵循 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/) 格式：

```text
<type>(<scope>): <subject>

[可选正文：说明改动动机与前后对比]

[可选页脚：关联 Issue 或破坏性变更说明，如 Closes #42 / BREAKING CHANGE: ...]
```

### 允许的 `<type>`

- `feat`：新增功能或诊断能力
- `fix`：修复 Bug 或误报
- `perf`：性能优化（采样开销、渲染帧率、报告压缩率）
- `refactor`：代码重构（既非新增功能也非修复 Bug）
- `style`：代码格式与 UI 视觉美化（不影响业务逻辑）
- `docs`：文档更新（README、CONTRIBUTING、注释）
- `test`：新增或完善单元测试 / 故障靶场
- `build`：构建系统或依赖配置变更（`pyproject.toml`、`package.json`、`vite.config.ts`）
- `ci`：CI/CD 工作流或 Git 钩子变更
- `chore`：杂项维护任务
- `revert`：回滚历史提交

### 推荐的 `<scope>`

- `cli`：命令行入口与参数解析
- `discovery`：`systemd` / `supervisor` / `/proc` 服务发现
- `sampler`：`py-spy` 采样、环境检查、滑动窗口
- `analyzer`：Django / FastAPI 诊断规则与栈帧分类
- `memory`：PSS / USS / CoW 真实内存剖析
- `topology`：并发进程-线程-调用链拓扑图
- `report`：单文件离线 HTML 报告模板与压缩导出
- `ui`：React Web 诊断工作台前端
- `server`：FastAPI 本机接口与采样会话
- `repo`：Git 规范、文档、CI 与仓库配置

### 提交示例

```bash
# 推荐写法
feat(memory): add Linux /proc/smaps PSS and CoW duplication analyzer
feat(topology): render live concurrent process-thread call-stack graph
fix(analyzer): avoid misclassifying gunicorn arbiter sleep as stuck thread
docs(repo): add README, CONTRIBUTING, and Git commit hook templates

# 禁止写法（过于模糊或缺少 type）
update code
修复bug
美化界面
```

### 本地自动校验

运行以下命令即可自动配置提交模板（`.gitmessage`）与 `commit-msg` 格式校验钩子：

```bash
bash scripts/install-git-hooks.sh
```

---

## 3. 代码安全与核心红线

评审任何 PR 时，以下 4 条为**一票否决项**：

1. **零侵入红线**：严禁向目标业务进程注入代码、挂载 `sys.settrace` 或调用会暂停进程的 `gdb`。
2. **零 CDN 离线报告红线**：`pyxray/report/generator.py` 生成的离线 HTML 不得包含任何外部 `http://` 或 `https://` 资源引用，内嵌 JSON 必须转义 `<`, `>`, `&`, `\u2028`, `\u2029`。
3. **命令执行安全红线**：后端与采集器调用子进程必须使用参数数组（`subprocess.run([...])`），严禁 `shell=True` 与未校验路径拼接。
4. **敏感信息红线**：严禁提交 `.env`、密钥、生产业务真实业务堆栈导出文件或个人临时日志。

---

## 4. Pull Request 提交流程

1. 从最新主干拉取特性分支并保持提交粒度清晰（建议合入前使用 `git rebase` 整理零碎提交）。
2. 本地执行完整验证并全部通过：
   ```bash
   python -m pip install -e '.[test,browser]'
   npm ci
   npm test
   npm run lint
   npm run build
   python -m unittest discover -s tests -v
   python -m pyxray.demo_presets
   python scripts/check_studio.py --channel chrome
   ```
3. 按 PR 模板填写改动背景、验证结果与截图（涉及 UI 改动时必须附带截图）。
4. 至少获得 1 位维护者 Review Approve 且 CI 全绿后，使用 **Squash and merge** 合并入主分支。
