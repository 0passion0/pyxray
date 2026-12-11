import test from 'node:test';
import assert from 'node:assert/strict';
import {
  clampScale,
  computeFitTransform,
  computeFocusTransform,
  computeMinimapViewportRect,
  minimapPointToTransform,
  zoomAtPoint,
} from './topologyViewport';

test('zoomAtPoint preserves exact world coordinate under cursor', () => {
  const initial = { x: 120, y: 40, scale: 0.8 };
  const cursorX = 480;
  const cursorY = 260;

  const worldBeforeX = (cursorX - initial.x) / initial.scale;
  const worldBeforeY = (cursorY - initial.y) / initial.scale;

  const zoomed = zoomAtPoint(initial, 1.6, cursorX, cursorY);
  const worldAfterX = (cursorX - zoomed.x) / zoomed.scale;
  const worldAfterY = (cursorY - zoomed.y) / zoomed.scale;

  assert.equal(zoomed.scale, 1.6);
  assert.ok(Math.abs(worldAfterX - worldBeforeX) < 1e-6);
  assert.ok(Math.abs(worldAfterY - worldBeforeY) < 1e-6);
});

test('clampScale enforces min and max bounds safely', () => {
  assert.equal(clampScale(0.01), 0.2);
  assert.equal(clampScale(10), 2.8);
  assert.equal(clampScale(Number.NaN), 1);
});

test('computeFitTransform scales down wide multi-process topology to fit container', () => {
  const fit = computeFitTransform(3200, 620, 1200, 560, 32);
  assert.ok(fit.scale < 0.4 && fit.scale >= 0.2);
  // Centered horizontally
  assert.ok(Math.abs(fit.x - (1200 - 3200 * fit.scale) / 2) < 1e-6);
});

test('computeFocusTransform centers target node in viewport', () => {
  const target = { x: 1400, y: 200, w: 220, h: 240 };
  const tf = computeFocusTransform(target, 1000, 560, 1.1);
  const screenCx = tf.x + (target.x + target.w / 2) * tf.scale;
  const screenCy = tf.y + (target.y + target.h / 2) * tf.scale;

  assert.ok(Math.abs(screenCx - 500) < 1e-6);
  assert.ok(Math.abs(screenCy - 280) < 1e-6);
});

test('minimapPointToTransform and computeMinimapViewportRect round-trip accurately', () => {
  const contentW = 2400;
  const contentH = 800;
  const viewportW = 1000;
  const viewportH = 500;
  const minimapW = 180;
  const minimapH = 90;

  const tf = minimapPointToTransform(
    135,
    45,
    minimapW,
    minimapH,
    contentW,
    contentH,
    viewportW,
    viewportH,
    1.2
  );
  const rect = computeMinimapViewportRect(
    tf,
    contentW,
    contentH,
    viewportW,
    viewportH,
    minimapW,
    minimapH
  );

  // Center of viewport rect on minimap should be near (135, 45)
  assert.ok(Math.abs(rect.x + rect.w / 2 - 135) < 2);
  assert.ok(Math.abs(rect.y + rect.h / 2 - 45) < 2);
});
