/** Optional: align W×H to a chosen orientation when the client asks for it. */
export function alignSizeToOrientation(
  widthMm: number,
  heightMm: number,
  orientation: 'portrait' | 'landscape' | string | undefined | null,
): { widthMm: number; heightMm: number } {
  const w = Number(widthMm) || 0
  const h = Number(heightMm) || 0
  const orient = (orientation || '').toLowerCase()
  if (orient === 'portrait' && w > h) return { widthMm: h, heightMm: w }
  if (orient === 'landscape' && h > w) return { widthMm: h, heightMm: w }
  return { widthMm: w, heightMm: h }
}
