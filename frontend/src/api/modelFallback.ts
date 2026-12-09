/** 只有作品记录明确标为 Mock 且携带后端专用警告时，才识别为真实模型回退。 */
export const modelFallbackPrefix = '真实模型暂不可用，已自动回退 Mock：'

export function modelFallbackWarning(mode: 'mock' | 'real' | null | undefined, warnings?: readonly string[] | null): string {
  if (mode !== 'mock') return ''
  return warnings?.find(warning => warning.startsWith(modelFallbackPrefix)) || ''
}
