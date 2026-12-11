import test from 'node:test';
import assert from 'node:assert/strict';
import type { PyXrayReportPayload } from '../types/pyxray';
import {
  buildFlamegraphCells,
  decodeFrame,
  filterAppFocusedChain,
  filterProcessTree,
  getChangedFrameIds,
  getSwimlaneCellColor,
  pickPrimaryUserFrame,
} from './replayEngine';
import { buildTopologyModel, describeThreadActivity } from './topologyLayout';

const samplePayload: PyXrayReportPayload = {
  schemaVersion: '1.0',
  meta: {
    serviceName: 'orders-fastapi.service',
    discoveryMode: 'systemd',
    framework: 'FastAPI / ASGI',
    serverType: 'uvicorn',
    hostname: 'test-node',
    pythonVersion: '3.11.2',
    startTimeMs: 1000,
    endTimeMs: 2000,
    durationSec: 1.0,
    sampleIntervalMs: 500,
    totalSnapshots: 2,
    processCount: 1,
    totalThreadCount: 2,
    samplerBackend: 'py-spy',
    compressionStats: {
      rawFrameRefs: 6,
      uniqueFrames: 3,
      uniqueStrings: 6,
      compressionRatio: 0.5,
    },
  },
  strings: [
    'app/api/orders.py',
    'sync_block_erp_lookup',
    'FastAPI Route',
    'requests/sessions.py',
    'send',
    '网络/HTTP IO',
    'selectors.py',
    'select',
    '空闲等待循环',
  ],
  frames: [
    [0, 1, 87, 0, 2],
    [3, 4, 703, 3, 5],
    [6, 7, 468, 6, 8],
  ],
  processes: [
    {
      pid: 20411,
      ppid: 20410,
      role: 'Worker',
      name: 'uvicorn',
      cmdline: 'uvicorn app.main:app',
      framework: 'FastAPI / ASGI',
    },
  ],
  threads: [
    { key: '20411:20411', pid: 20411, tid: 20411, name: 'MainThread', isMain: true },
    { key: '20411:20421', pid: 20411, tid: 20421, name: 'AnyIO-Worker-1', isMain: false },
  ],
  snapshots: [
    {
      t: 0,
      ts: 1000,
      p: { '20411': [12.0, 120.5, 2, 30, 8, 'S'] },
      th: {
        '20411:20411': [3, [2], 6],
        '20411:20421': [3, [2], 6],
      },
    },
    {
      t: 500,
      ts: 1500,
      p: { '20411': [78.5, 121.0, 2, 32, 14, 'R'] },
      th: {
        '20411:20411': [5, [1, 0], 4],
        '20411:20421': [3, [2], 6],
      },
    },
  ],
  diagnostics: {
    healthLevel: 'critical',
    summaryHeadline: 'FastAPI 主事件循环阻塞',
    plainSummary: '测试摘要',
    findings: [],
    hotspots: [],
  },
};

test('decodeFrame unpacks interned strings and frame category accurately', () => {
  const f0 = decodeFrame(samplePayload, 0);
  assert.equal(f0.file, 'app/api/orders.py');
  assert.equal(f0.func, 'sync_block_erp_lookup');
  assert.equal(f0.line, 87);
  assert.equal(f0.category, 0);
  assert.equal(f0.subTag, 'FastAPI Route');
});

test('getChangedFrameIds highlights frames newly introduced at snapshot T', () => {
  const changed = getChangedFrameIds(
    samplePayload.snapshots[0],
    samplePayload.snapshots[1],
    '20411:20411'
  );
  assert.equal(changed.has(1), true);
  assert.equal(changed.has(0), true);
  assert.equal(changed.has(2), false);
});

test('filterProcessTree respects activeOnly, businessOnly, and keyword search', () => {
  const activeOnly = filterProcessTree(samplePayload, 1, {
    searchQuery: '',
    activeOnly: true,
    businessOnly: false,
  });
  assert.equal(activeOnly.length, 1);
  assert.equal(activeOnly[0].threads.length, 1);
  assert.equal(activeOnly[0].threads[0].thread.name, 'MainThread');
  assert.equal(activeOnly[0].threads[0].frames.length, 2);

  const bizOnly = filterProcessTree(samplePayload, 1, {
    searchQuery: 'erp',
    activeOnly: true,
    businessOnly: true,
  });
  assert.equal(bizOnly[0].threads[0].frames.length, 1);
  assert.equal(bizOnly[0].threads[0].frames[0].func, 'sync_block_erp_lookup');
});

test('buildFlamegraphCells aggregates non-idle stacks and supports root filter', () => {
  const fg = buildFlamegraphCells(samplePayload, '');
  assert.equal(fg.totalSamples, 1);
  assert.equal(fg.maxDepth, 2);
  assert.ok(fg.cells.some((c) => c.func === 'sync_block_erp_lookup'));
  assert.ok(fg.cells.some((c) => c.func === 'send'));

  const filteredEmpty = buildFlamegraphCells(samplePayload, 'nonexistent_fn');
  assert.equal(filteredEmpty.totalSamples, 0);
});

test('getSwimlaneCellColor maps blocking states to rose and business to emerald', () => {
  assert.equal(getSwimlaneCellColor(5, 3), '#F43F5E');
  assert.equal(getSwimlaneCellColor(0, 0), '#10B981');
  assert.equal(getSwimlaneCellColor(3, 6), '#232329');
});

test('buildTopologyModel narrates live thread activity and vertical call chains in EN and ZH', () => {
  const topoEn = buildTopologyModel(samplePayload, 1);
  assert.equal(topoEn.processes.length, 1);
  const procEn = topoEn.processes[0];
  assert.equal(procEn.severity, 'critical');
  assert.equal(procEn.threads.length, 2);
  const mainEn = procEn.threads[0];
  assert.match(mainEn.whatDoing, /Event loop blocked/i);
  assert.equal(mainEn.isLooping, true);
  assert.equal(mainEn.chain.length, 2);
  assert.equal(mainEn.chain[0].frame.func, 'sync_block_erp_lookup');
  assert.equal(mainEn.chain[1].frame.func, 'send');

  const idleEn = describeThreadActivity(3, [decodeFrame(samplePayload, 2)], 'en');
  assert.match(idleEn, /idle/i);

  const topoZh = buildTopologyModel(samplePayload, 1, 'zh');
  assert.match(topoZh.processes[0].threads[0].whatDoing, /事件循环阻塞/);
  const idleZh = describeThreadActivity(3, [decodeFrame(samplePayload, 2)], 'zh');
  assert.match(idleZh, /空闲/);
});

test('filterAppFocusedChain and pickPrimaryUserFrame prioritize user code and hide Python/pip/framework boilerplate', () => {
  const stack = [
    { id: 1, file: '/usr/lib/python3.11/asyncio/base_events.py', func: '_run_once', line: 1922, category: 1, subTag: 'Asyncio' },
    { id: 2, file: 'site-packages/uvicorn/protocols/http/h11_impl.py', func: 'run_asgi', line: 408, category: 1, subTag: 'Uvicorn' },
    { id: 3, file: 'site-packages/fastapi/routing.py', func: 'run_endpoint_function', line: 191, category: 1, subTag: 'FastAPI' },
    { id: 4, file: 'app/api/orders.py', func: 'sync_block_erp_lookup', line: 87, category: 0, subTag: '业务代码' },
    { id: 5, file: 'site-packages/requests/sessions.py', func: 'send', line: 703, category: 3, subTag: '网络/HTTP IO' },
    { id: 6, file: 'site-packages/urllib3/connectionpool.py', func: 'urlopen', line: 789, category: 3, subTag: '网络/HTTP IO' },
  ];

  // Primary frame from top-of-stack (callee->caller order) prefers user's own business code
  const primary = pickPrimaryUserFrame([...stack].reverse());
  assert.equal(primary?.func, 'sync_block_erp_lookup');

  // App-focused chain keeps user code + single innermost blocking leaf, hiding 4 redundant lib/framework frames
  const filtered = filterAppFocusedChain(stack, false);
  assert.deepEqual(
    filtered.frames.map((f) => f.func),
    ['sync_block_erp_lookup', 'urlopen']
  );
  assert.equal(filtered.hiddenLibCount, 4);

  // Full mode keeps all frames
  const full = filterAppFocusedChain(stack, true);
  assert.equal(full.frames.length, 6);
  assert.equal(full.hiddenLibCount, 0);
});

