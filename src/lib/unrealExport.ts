type Options = { signal?: AbortSignal; onProgress?: (loaded: number, total: number) => void }
type Result = { blob: Blob; name: string }
type Exporter = { makeUnrealPackage: (model: Blob, options?: Options) => Promise<Result> }

export async function packageForUnreal(model: Blob, options?: Options): Promise<Result> {
  const source = new URL('/test-unreal-worldifact/unreal-export/package.mjs', window.location.origin)
  const { makeUnrealPackage }: Exporter = await import(/* @vite-ignore */ source.href)
  return makeUnrealPackage(model, options)
}
