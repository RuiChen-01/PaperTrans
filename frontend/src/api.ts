import { reactive } from 'vue'
import type { TranslationTask } from './types'

export const session = reactive({
  token: sessionStorage.getItem('papertrans.token') || '',
  username: sessionStorage.getItem('papertrans.username') || '',
})

export function setSession(token: string, username: string) {
  session.token = token
  session.username = username
  sessionStorage.setItem('papertrans.token', token)
  sessionStorage.setItem('papertrans.username', username)
}

export function clearSession() {
  session.token = ''
  session.username = ''
  sessionStorage.removeItem('papertrans.token')
  sessionStorage.removeItem('papertrans.username')
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId = '',
  ) {
    super(message)
  }
}

const friendlyErrors: Record<string, string> = {
  model_api_key_missing: '翻译服务尚未配置模型密钥，请联系管理员。',
  translation_timeout: '本次翻译超时，可以重试任务。',
  engine_transient: '模型服务暂时不可用，系统会在限次内自动重试。',
  model_unauthorized: '模型服务拒绝了密钥。请更新配置后重新提交任务。',
  model_forbidden: '当前密钥没有调用权限，请检查账号权限和接口区域。',
  model_quota: '模型账户额度不足，请检查余额或配额。',
  model_not_found: '接口路径或模型不可用，请检查地址和模型 ID 后重新提交。',
  model_bad_request: '模型服务未接受此次生成请求，请检查地址及模型参数兼容性。',
  model_rate_limited: '模型服务正在限流，请稍后再试。',
  model_timeout: '模型服务响应超时，请检查网络或稍后重试。',
  model_unavailable: '模型服务暂时不可用，请稍后重试。',
  model_truncated: '模型达到输出长度上限，段落译文不完整。请换用其他模型或缩短输入。',
  model_refused: '模型拒绝生成该段译文，请检查输入或更换模型。',
  model_invalid_response: '接口未返回完整的对话生成结果，请检查模型协议兼容性。',
  engine_output_empty: '模型返回了空译文，请检查模型配置。',
  engine_failed: '翻译引擎未能完成处理，请检查文件或稍后重试。',
  worker_error: '翻译过程中发生错误，可以稍后重试。',
  worker_lease_expired: '任务执行中断，系统正在按重试策略恢复。',
  engine_output_missing: '翻译引擎没有生成有效文件，请重试。',
  provider_config_changed: '服务接口配置已变更，请用当前配置重新提交任务。',
  test_permanent: '离线测试任务按设定失败，可使用重试检查恢复流程。',
  test_transient: '离线测试任务正在验证自动重试。',
}

export function taskError(code: string | null) {
  return code ? friendlyErrors[code] || '任务未能完成，请稍后重试。' : ''
}

async function checked(response: Response) {
  if (response.ok) return response
  const payload = await response.json().catch(() => ({}))
  if (response.status === 401 && !response.url.includes('/auth/')) clearSession()
  throw new ApiError(
    response.status,
    payload.error?.code || 'request_failed',
    payload.error?.message || '请求未能完成，请稍后重试。',
    payload.error?.request_id || '',
  )
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (session.token) headers.set('Authorization', `Bearer ${session.token}`)
  if (options.body && !(options.body instanceof FormData))
    headers.set('Content-Type', 'application/json')
  const response = await checked(
    await fetch(`/api/v1${path}`, {
      ...options,
      headers,
      signal: options.signal ?? AbortSignal.timeout(60_000),
    }),
  )
  return response.json()
}

export async function downloadTask(task: TranslationTask) {
  const response = await checked(
    await fetch(`/api/v1/tasks/${task.id}/download`, {
      headers: { Authorization: `Bearer ${session.token}` },
      signal: AbortSignal.timeout(60_000),
    }),
  )
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${(task.file_name || 'paper').replace(/\.pdf$/i, '')}-${task.options.target}.pdf`
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

// 使用 fetch 读取 SSE，认证信息始终放在请求头，不放进 URL。
export async function watchTask(
  id: string,
  signal: AbortSignal,
  update: (task: TranslationTask) => void,
) {
  const response = await checked(
    await fetch(`/api/v1/tasks/${id}/events`, {
      headers: { Authorization: `Bearer ${session.token}` },
      signal,
    }),
  )
  if (!response.body) throw new Error('浏览器不支持流式读取')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary: number
      while ((boundary = buffer.indexOf('\n\n')) !== -1) {
        const event = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const data = event
          .split('\n')
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n')
        if (event.startsWith('event: error')) throw new Error('实时连接暂时中断')
        if (data && event.startsWith('event: task')) update(JSON.parse(data))
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
