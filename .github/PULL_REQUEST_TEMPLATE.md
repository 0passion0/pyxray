## 变更说明

<!-- 简述本次 PR 解决的问题、核心设计思路与用户可见变化 -->

关联 Issue：Closes #

## 变更类型

- [ ] `feat` 新功能
- [ ] `fix` 缺陷修复
- [ ] `perf` 性能优化
- [ ] `refactor` 代码重构
- [ ] `docs` 文档 / 规范更新
- [ ] `test` 测试用例 / 靶场补充
- [ ] `chore` 构建、依赖或 CI 配置

## 自检清单（合并前必查）

- [ ] 提交信息遵循 Conventional Commits（`<type>(<scope>): <subject>`）
- [ ] 未对目标 Python 进程引入任何侵入式注入或阻塞逻辑
- [ ] 单文件 HTML 报告（`pyxray/report/template.py`）保持零外部 CDN 链接
- [ ] 已执行 `python3 -m unittest discover -s tests -v` 并全部通过
- [ ] 已执行 `npx --yes tsx --test src/utils/replayEngine.test.ts` 并全部通过
- [ ] 已执行 `npm run lint` 与 `npm run build` 并全部通过

## 截图或效果对比（涉及前端 / HTML 报告变更时必填）

<!-- 粘贴变更后的界面或离线 HTML 报告截图 -->
