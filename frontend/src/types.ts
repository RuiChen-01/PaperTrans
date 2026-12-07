export type TaskStatus = 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED'

export interface TranslationTask {
  id: string
  file_id: string
  file_name: string
  file_size: number
  status: TaskStatus
  stage: string
  error: string | null
  attempts: number
  generation: number
  created_at: number
  updated_at: number
  duration: number
  cache_hits: number
  progress: number | null
  reused?: boolean
  options: {
    source: string
    target: string
    model: string
    translator: string
    provider?: string
    provider_name?: string
    profile_name?: string
    profile_id?: string | null
  }
}

export interface PublicConfig {
  default_model: string
  max_upload_bytes: number
  max_pages: number
  max_active_tasks: number
  translator: string
}

export interface Metrics {
  tasks: Partial<Record<TaskStatus, number>>
  cache_hits: number
  execution_seconds: number
  success_rate: number | null
}

export interface ModelProfile {
  id: string
  name: string
  provider: string
  models: string[]
  default_model: string
  base_url: string
  available: boolean
  has_api_key: boolean
  api_key_masked: string
}

export interface ModelDiscovery {
  base_url: string
  models: string[]
  models_signature: string
  count: number
  truncated: boolean
  elapsed_ms: number
}
