import express from 'express';
import { execFile, spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { promisify } from 'node:util';
import { createServer as createViteServer } from 'vite';

const execFileAsync = promisify(execFile);
const ROOT_DIR = process.cwd();
const REPORTS_DIR = path.resolve(ROOT_DIR, 'reports');
const SAFE_ID_RE = /^[a-zA-Z0-9_-]{1,64}$/;

function resolveReportFile(id: string, ext: '.json' | '.html'): string | null {
  if (!SAFE_ID_RE.test(id)) return null;
  const candidate = path.resolve(REPORTS_DIR, `${id}${ext}`);
  if (!candidate.startsWith(REPORTS_DIR + path.sep)) return null;
  return candidate;
}

async function ensureDemoReports(): Promise<void> {
  const faJson = path.join(REPORTS_DIR, 'fastapi_event_loop_demo.json');
  const djJson = path.join(REPORTS_DIR, 'django_orm_lock_demo.json');
  if (fs.existsSync(faJson) && fs.existsSync(djJson)) return;
  try {
    await execFileAsync('python3', ['-m', 'pyxray.demo_presets'], {
      cwd: ROOT_DIR,
      timeout: 15000,
    });
  } catch (err) {
    console.error('[pyxray server] Failed to initialize demo presets:', err);
  }
}

function listAvailableReports() {
  if (!fs.existsSync(REPORTS_DIR)) return [];
  const files = fs.readdirSync(REPORTS_DIR).filter((f) => f.endsWith('.json'));
  const items = [];
  for (const fname of files) {
    const id = fname.slice(0, -5);
    if (!SAFE_ID_RE.test(id)) continue;
    const jsonPath = path.join(REPORTS_DIR, fname);
    const htmlPath = path.join(REPORTS_DIR, `${id}.html`);
    try {
      const parsed = JSON.parse(fs.readFileSync(jsonPath, 'utf-8'));
      const htmlBytes = fs.existsSync(htmlPath) ? fs.statSync(htmlPath).size : 0;
      items.push({
        id,
        serviceName: parsed.meta?.serviceName || id,
        framework: parsed.meta?.framework || 'Python',
        discoveryMode: parsed.meta?.discoveryMode || 'pid',
        durationSec: parsed.meta?.durationSec || 0,
        totalSnapshots: parsed.meta?.totalSnapshots || 0,
        processCount: parsed.meta?.processCount || 0,
        healthLevel: parsed.diagnostics?.healthLevel || 'healthy',
        htmlBytes,
        isLiveCapture: id.startsWith('live_') || id.startsWith('e2e_live_'),
        mtimeMs: fs.statSync(jsonPath).mtimeMs,
      });
    } catch {
      continue;
    }
  }
  const order: Record<string, number> = {
    fastapi_event_loop_demo: 0,
    django_orm_lock_demo: 1,
  };
  return items.sort((a, b) => {
    const oa = order[a.id] ?? 10;
    const ob = order[b.id] ?? 10;
    if (oa !== ob) return oa - ob;
    return b.mtimeMs - a.mtimeMs;
  });
}

let activeRecording = false;

async function startServer() {
  await ensureDemoReports();

  const app = express();
  app.use(express.json({ limit: '1mb' }));

  app.get('/api/env-check', async (_req, res) => {
    try {
      const { stdout } = await execFileAsync(
        'python3',
        ['-m', 'pyxray', 'env-check', '--json'],
        { cwd: ROOT_DIR, timeout: 10000 }
      );
      res.json(JSON.parse(stdout));
    } catch (err) {
      res.status(500).json({ error: '环境体检执行失败', detail: String(err) });
    }
  });

  app.get('/api/discover', async (_req, res) => {
    try {
      const { stdout } = await execFileAsync(
        'python3',
        ['-m', 'pyxray', 'list', '--json'],
        { cwd: ROOT_DIR, timeout: 10000 }
      );
      res.json({ services: JSON.parse(stdout) });
    } catch (err) {
      res.status(500).json({ error: '扫描本机 Python 服务失败', detail: String(err) });
    }
  });

  app.get('/api/reports', (_req, res) => {
    res.json({ reports: listAvailableReports() });
  });

  app.get('/api/reports/:id', (req, res) => {
    const filePath = resolveReportFile(req.params.id, '.json');
    if (!filePath || !fs.existsSync(filePath)) {
      res.status(404).json({ error: '未找到指定诊断报告' });
      return;
    }
    try {
      const data = JSON.parse(fs.readFileSync(filePath, 'utf-8'));
      res.json(data);
    } catch {
      res.status(500).json({ error: '读取诊断报告数据失败' });
    }
  });

  app.get('/api/reports/:id/html', (req, res) => {
    const filePath = resolveReportFile(req.params.id, '.html');
    if (!filePath || !fs.existsSync(filePath)) {
      res.status(404).send('Report not found');
      return;
    }
    const isDownload = req.query.download === '1';
    res.setHeader('Content-Type', 'text/html; charset=utf-8');
    if (isDownload) {
      res.setHeader(
        'Content-Disposition',
        `attachment; filename="pyxray_${req.params.id}.html"`
      );
    }
    res.sendFile(filePath);
  });

  app.post('/api/targets/record', async (req, res) => {
    if (activeRecording) {
      res.status(409).json({ error: '已有实时采样任务正在执行，请稍候完成后再试。' });
      return;
    }
    const kind = req.body?.targetKind;
    if (kind !== 'fastapi' && kind !== 'django') {
      res.status(400).json({ error: '无效的靶场类型，仅支持 fastapi 或 django。' });
      return;
    }
    const rawDuration = Number(req.body?.durationSec ?? 5);
    const durationSec = Math.max(4, Math.min(12, Math.round(Number.isFinite(rawDuration) ? rawDuration : 5)));

    const scriptRel = kind === 'fastapi'
      ? path.join('examples', 'target_fastapi.py')
      : path.join('examples', 'target_django_style.py');
    const reportId = `live_${kind}_${Date.now()}`;
    const outHtml = resolveReportFile(reportId, '.html');
    const outJson = resolveReportFile(reportId, '.json');
    if (!outHtml || !outJson) {
      res.status(500).json({ error: '生成报告路径异常' });
      return;
    }

    activeRecording = true;
    const targetProc = spawn(
      'python3',
      [scriptRel, '--workers', '2', '--duration', String(durationSec + 6)],
      { cwd: ROOT_DIR, stdio: 'ignore' }
    );

    try {
      await new Promise((resolve) => setTimeout(resolve, 900));
      if (!targetProc.pid) {
        throw new Error('靶场进程启动失败');
      }
      await execFileAsync(
        'python3',
        [
          '-m',
          'pyxray',
          'record',
          '--pid',
          String(targetProc.pid),
          '-d',
          String(durationSec),
          '--interval',
          '350',
          '--stuck-threshold',
          '3',
          '-o',
          outHtml,
          '--json-out',
          outJson,
          '--json-summary',
        ],
        { cwd: ROOT_DIR, timeout: (durationSec + 15) * 1000 }
      );
      const payload = JSON.parse(fs.readFileSync(outJson, 'utf-8'));
      res.json({ reportId, payload });
    } catch (err) {
      res.status(500).json({ error: '实时靶场采样失败', detail: String(err) });
    } finally {
      activeRecording = false;
      try {
        targetProc.kill('SIGTERM');
      } catch {
        // ignore if already exited
      }
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(ROOT_DIR, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  const port = 3000;
  app.listen(port, '0.0.0.0', () => {
    console.log(`[pyxray] Diagnostic & Replay Studio listening on http://0.0.0.0:${port}`);
  });
}

startServer();
