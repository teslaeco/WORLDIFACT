import type { StudioPhoto } from './studioProtocol.ts'

function waitForVideo(video: HTMLVideoElement, event: 'loadedmetadata' | 'seeked', start: () => void) {
  return new Promise<void>((resolve, reject) => {
    const finish = (error?: Error) => {
      clearTimeout(timer)
      video.removeEventListener(event, ready)
      video.removeEventListener('error', failed)
      if (error) reject(error)
      else resolve()
    }
    const ready = () => finish()
    const failed = () => finish(new Error('The browser could not decode this video. Try a supported MP4 or WebM, or attach still images.'))
    const timer = setTimeout(failed, 15_000)
    video.addEventListener(event, ready)
    video.addEventListener('error', failed)
    try { start() } catch { failed() }
  })
}

/** Sample representative times in the browser. The original video and its audio stay local. */
export async function videoReferencePhotos(file: File): Promise<StudioPhoto[]> {
  const url = URL.createObjectURL(file)
  const video = document.createElement('video')
  video.preload = 'auto'
  video.muted = true
  video.playsInline = true
  try {
    await waitForVideo(video, 'loadedmetadata', () => { video.src = url })
    const { videoWidth: width, videoHeight: height, duration } = video
    if (!width || !height || width * height > 80 * 1024 * 1024 || !Number.isFinite(duration) || duration <= 0) {
      throw new Error('Use a video with a known duration and valid frame dimensions.')
    }
    const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('This browser cannot prepare video frames.')
    const scale = Math.min(1, 1024 / Math.max(width, height))
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    const result: StudioPhoto[] = []
    for (const fraction of [0.1, 0.5, 0.9]) {
      const seconds = duration * fraction
      await waitForVideo(video, 'seeked', () => { video.currentTime = seconds })
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
      const dataUrl = canvas.toDataURL('image/jpeg', 0.85)
      if (!dataUrl.startsWith('data:image/jpeg;base64,') || dataUrl.length > 2 * 1024 * 1024) {
        throw new Error('The video frame could not be prepared within the reference size limit.')
      }
      result.push({ name: `${file.name.slice(0, 80)} · ${seconds.toFixed(2)} s.jpg`,
        view: 'other', dataUrl, textureMaxSize: 4096 })
    }
    return result
  } finally {
    video.removeAttribute('src')
    video.load()
    URL.revokeObjectURL(url)
  }
}
