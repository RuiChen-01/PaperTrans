import type { TaskStatus } from './types'

export const statusLabel = (status: TaskStatus) =>
  ({
    PENDING: '等待翻译',
    RUNNING: '正在翻译',
    SUCCESS: '翻译完成',
    FAILED: '翻译失败',
    CANCELLED: '已取消',
  })[status]

export function languageLabel(language: string) {
  return (
    (
      {
        en: '英语',
        zh: '简体中文',
        'zh-tw': '繁体中文',
        ja: '日语',
        ko: '韩语',
        de: '德语',
        fr: '法语',
        es: '西班牙语',
      } as Record<string, string>
    )[language] || language
  )
}

export function stageLabel(stage: string) {
  return (
    (
      {
        queued: '等待执行',
        preparing: '准备文档',
        translating: '处理论文与译文',
        saving: '保存译文',
        completed: '译文已就绪',
        retry_wait: '等待自动重试',
        failed: '处理未完成',
        cancelled: '已停止处理',
        test_copy: '离线测试处理中',
      } as Record<string, string>
    )[stage] || '处理中'
  )
}

export function timeLabel(timestamp: number) {
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(timestamp * 1000))
}

export function sizeLabel(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
