export function fromSilhouettes(
  photos: { view: 'front' | 'right' | 'left' | 'back'; dataUrl: string }[],
  detail: 'basic' | 'hq' | 'full',
  pixels: 1024 | 4096 | 8192,
): Promise<Blob>
