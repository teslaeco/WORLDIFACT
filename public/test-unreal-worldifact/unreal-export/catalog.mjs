// Only model payloads explicitly listed for public distribution in the gallery are selectable.
export function safePath(path, family, ext) {
  return typeof path === 'string' && !path.includes('..') && path.startsWith(family + '/') &&
    /^[a-zA-Z0-9_./-]+$/.test(path) && path.toLowerCase().endsWith(ext);
}
export function canExportCatalogRow(row) {
  return !!row?.name && /^[a-f0-9]{64}$/.test(row.glb_sha256) &&
    (safePath(row.glb, 'models', '.glb') || safePath(row.glb, 'scenes', '.glb') ||
     row.glb === 'canopy-flight/models/ram-air-canopy/ram-air-canopy.glb');
}
