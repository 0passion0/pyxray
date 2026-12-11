export interface ViewportTransform {
  x: number;
  y: number;
  scale: number;
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export const MIN_TOPOLOGY_SCALE = 0.2;
export const MAX_TOPOLOGY_SCALE = 2.8;

export function clampScale(
  scale: number,
  minScale: number = MIN_TOPOLOGY_SCALE,
  maxScale: number = MAX_TOPOLOGY_SCALE
): number {
  if (!Number.isFinite(scale)) return 1;
  return Math.max(minScale, Math.min(maxScale, scale));
}

/**
 * Zoom smoothly around a specific viewport point (cursorX, cursorY) so that
 * the world coordinate under the cursor stays visually pinned.
 */
export function zoomAtPoint(
  current: ViewportTransform,
  nextScaleRaw: number,
  cursorX: number,
  cursorY: number,
  minScale: number = MIN_TOPOLOGY_SCALE,
  maxScale: number = MAX_TOPOLOGY_SCALE
): ViewportTransform {
  const nextScale = clampScale(nextScaleRaw, minScale, maxScale);
  if (Math.abs(nextScale - current.scale) < 1e-6) {
    return current;
  }
  const worldX = (cursorX - current.x) / current.scale;
  const worldY = (cursorY - current.y) / current.scale;
  return {
    scale: nextScale,
    x: cursorX - worldX * nextScale,
    y: cursorY - worldY * nextScale,
  };
}

/**
 * Compute a centered "fit-to-view" transform for a graph of size (contentW, contentH)
 * inside a container of size (viewportW, viewportH).
 */
export function computeFitTransform(
  contentW: number,
  contentH: number,
  viewportW: number,
  viewportH: number,
  padding: number = 32,
  maxInitialScale: number = 1.05
): ViewportTransform {
  if (contentW <= 0 || contentH <= 0 || viewportW <= 0 || viewportH <= 0) {
    return { x: 0, y: 0, scale: 1 };
  }
  const availW = Math.max(80, viewportW - padding * 2);
  const availH = Math.max(80, viewportH - padding * 2);
  const rawScale = Math.min(availW / contentW, availH / contentH, maxInitialScale);
  const scale = clampScale(rawScale, MIN_TOPOLOGY_SCALE, MAX_TOPOLOGY_SCALE);
  const x = (viewportW - contentW * scale) / 2;
  const y = Math.max(padding * 0.5, (viewportH - contentH * scale) / 2);
  return { x, y, scale };
}

/**
 * Center the viewport on a specific world-space rectangle (e.g., a selected thread
 * or process group) at an ergonomic inspection scale.
 */
export function computeFocusTransform(
  target: Rect,
  viewportW: number,
  viewportH: number,
  preferredScale: number = 1.08
): ViewportTransform {
  if (viewportW <= 0 || viewportH <= 0) {
    return { x: 0, y: 0, scale: 1 };
  }
  const fitW = target.w > 0 ? (viewportW * 0.72) / target.w : preferredScale;
  const fitH = target.h > 0 ? (viewportH * 0.72) / target.h : preferredScale;
  const scale = clampScale(Math.min(preferredScale, fitW, fitH), 0.5, MAX_TOPOLOGY_SCALE);
  const cx = target.x + target.w / 2;
  const cy = target.y + target.h / 2;
  return {
    scale,
    x: viewportW / 2 - cx * scale,
    y: viewportH / 2 - cy * scale,
  };
}

/**
 * Compute the viewport indicator rectangle in minimap coordinates, clamped to minimap bounds.
 */
export function computeMinimapViewportRect(
  transform: ViewportTransform,
  contentW: number,
  contentH: number,
  viewportW: number,
  viewportH: number,
  minimapW: number,
  minimapH: number
): Rect {
  if (contentW <= 0 || contentH <= 0 || minimapW <= 0 || minimapH <= 0 || transform.scale <= 0) {
    return { x: 0, y: 0, w: minimapW, h: minimapH };
  }
  const mapScale = Math.min(minimapW / contentW, minimapH / contentH);
  const offsetX = (minimapW - contentW * mapScale) / 2;
  const offsetY = (minimapH - contentH * mapScale) / 2;

  const visWorldX = -transform.x / transform.scale;
  const visWorldY = -transform.y / transform.scale;
  const visWorldW = viewportW / transform.scale;
  const visWorldH = viewportH / transform.scale;

  const rawX = offsetX + visWorldX * mapScale;
  const rawY = offsetY + visWorldY * mapScale;
  const rawW = visWorldW * mapScale;
  const rawH = visWorldH * mapScale;

  const x1 = Math.max(0, Math.min(minimapW - 10, rawX));
  const y1 = Math.max(0, Math.min(minimapH - 10, rawY));
  const x2 = Math.max(x1 + 10, Math.min(minimapW, rawX + rawW));
  const y2 = Math.max(y1 + 10, Math.min(minimapH, rawY + rawH));

  return { x: x1, y: y1, w: x2 - x1, h: y2 - y1 };
}

/**
 * Convert a click or drag point inside the minimap into a pan transform that centers
 * that world coordinate in the main viewport.
 */
export function minimapPointToTransform(
  mapX: number,
  mapY: number,
  minimapW: number,
  minimapH: number,
  contentW: number,
  contentH: number,
  viewportW: number,
  viewportH: number,
  scale: number
): ViewportTransform {
  if (contentW <= 0 || contentH <= 0 || minimapW <= 0 || minimapH <= 0) {
    return { x: 0, y: 0, scale };
  }
  const mapScale = Math.min(minimapW / contentW, minimapH / contentH);
  const offsetX = (minimapW - contentW * mapScale) / 2;
  const offsetY = (minimapH - contentH * mapScale) / 2;

  const worldX = (mapX - offsetX) / mapScale;
  const worldY = (mapY - offsetY) / mapScale;

  return {
    scale,
    x: viewportW / 2 - worldX * scale,
    y: viewportH / 2 - worldY * scale,
  };
}
