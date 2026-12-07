<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  CheckCheck,
  ChevronDown,
  CircleHelp,
  Clock3,
  CloudUpload,
  FileCheck2,
  FileText,
  FolderOpen,
  History,
  Languages,
  LayoutDashboard,
  LoaderCircle,
  LogIn,
  LogOut,
  Menu,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  X,
} from '@lucide/vue'
import AuthDialog from './components/AuthDialog.vue'
import TaskDetail from './components/TaskDetail.vue'
import TaskTable from './components/TaskTable.vue'
import ModelConfigDialog from './components/ModelConfigDialog.vue'
import ModelCombobox from './components/ModelCombobox.vue'
import { ApiError, clearSession, downloadTask, request, session, watchTask } from './api'
import { sizeLabel } from './format'
import type { Metrics, ModelProfile, PublicConfig, TranslationTask } from './types'

type View = 'workspace' | 'history' | 'guide'
const view = ref<View>('workspace')
const mobileMenu = ref(false)
const authOpen = ref(false)
const config = ref<PublicConfig | null>(null)
const health = ref<'checking' | 'ok' | 'down'>('checking')
const tasks = ref<TranslationTask[]>([])
const metrics = ref<Metrics | null>(null)
const loading = ref(false)
const hasMore = ref(false)
const page = ref(0)
const search = ref('')
const filter = ref('')
const searchInput = ref<HTMLInputElement>()
const fileInput = ref<HTMLInputElement>()
const selectedFile = ref<File | null>(null)
const dragging = ref(false)
const source = ref('en')
const target = ref('zh')
const customModel = ref('')
const advanced = ref(false)
const modelConfigOpen = ref(false)
const modelProfiles = ref<ModelProfile[]>([])
const profileId = ref('')
const selectedModel = ref('')
const activeProfile = computed(() =>
  modelProfiles.value.find((profile) => profile.id === profileId.value),
)
const selectableModels = computed(
  () => activeProfile.value?.models || (config.value ? [config.value.default_model] : []),
)
const submitting = ref<'' | 'uploading' | 'creating'>('')
const busyId = ref('')
const selectedTask = ref<TranslationTask | null>(null)
const streamConnected = ref(false)
const notice = ref<{
  message: string
  kind: 'success' | 'error' | 'info'
  requestId?: string
} | null>(null)
let noticeTimer: ReturnType<typeof setTimeout>
let searchTimer: ReturnType<typeof setTimeout>
let interval: ReturnType<typeof setInterval>
let streamController: AbortController | null = null
let refreshSequence = 0
let uploaded: { file: File; id: string } | null = null

const languages = [
  { value: 'en', name: '英语 English' },
  { value: 'zh', name: '简体中文' },
  { value: 'zh-tw', name: '繁体中文' },
  { value: 'ja', name: '日语 日本語' },
  { value: 'ko', name: '韩语 한국어' },
  { value: 'de', name: '德语 Deutsch' },
  { value: 'fr', name: '法语 Français' },
  { value: 'es', name: '西班牙语 Español' },
]
const totalTasks = computed(() =>
  metrics.value ? Object.values(metrics.value.tasks).reduce((a, b) => a + (b || 0), 0) : 0,
)
const activeTasks = computed(
  () => (metrics.value?.tasks.PENDING || 0) + (metrics.value?.tasks.RUNNING || 0),
)
const displayedTasks = computed(() =>
  view.value === 'workspace' ? tasks.value.slice(0, 5) : tasks.value,
)
const title = computed(
  () => ({ workspace: '翻译工作台', history: '我的论文', guide: '使用指南' })[view.value],
)
const maxSize = computed(() =>
  config.value ? sizeLabel(config.value.max_upload_bytes).replace('.0 ', ' ') : '…',
)
const modelLabel = computed(() =>
  activeProfile.value
    ? selectedModel.value || activeProfile.value.default_model
    : customModel.value.trim() ||
      selectedModel.value ||
      config.value?.default_model ||
      '由服务选择',
)

watch(profileId, () => {
  customModel.value = ''
  selectedModel.value = activeProfile.value?.default_model || ''
  advanced.value = false
})

async function loadModelProfiles() {
  if (!session.token) return
  const owner = session.token
  const profiles = await request<ModelProfile[]>('/model-configs')
  if (owner !== session.token) return
  modelProfiles.value = profiles
  if (profileId.value && !profiles.some((profile) => profile.id === profileId.value))
    profileId.value = ''
  if (activeProfile.value && !selectedModel.value) {
    selectedModel.value = activeProfile.value.default_model
  }
}

async function openModelConfig() {
  mobileMenu.value = false
  if (!session.token) {
    authOpen.value = true
    return
  }
  try {
    await loadModelProfiles()
    if (session.token) modelConfigOpen.value = true
  } catch (cause) {
    fail(cause)
  }
}

async function profilesChanged(id?: string) {
  try {
    await loadModelProfiles()
    if (id) {
      profileId.value = id
      selectedModel.value =
        modelProfiles.value.find((profile) => profile.id === id)?.default_model || ''
      customModel.value = ''
    }
  } catch (cause) {
    fail(cause)
  }
}

function notify(message: string, kind: 'success' | 'error' | 'info' = 'info', requestId?: string) {
  clearTimeout(noticeTimer)
  notice.value = { message, kind, requestId }
  noticeTimer = setTimeout(
    () => {
      notice.value = null
    },
    kind === 'error' ? 10_000 : 6000,
  )
}

function fail(cause: unknown) {
  if (cause instanceof ApiError) {
    if (cause.status === 401 && !session.token) authOpen.value = true
    if (cause.status === 503) health.value = 'down'
    notify(cause.message, 'error', cause.requestId)
  } else
    notify(
      cause instanceof Error && cause.name === 'AbortError'
        ? '请求已中断，请稍后重试。'
        : '连接暂时不可用，请检查服务后重试。',
      'error',
    )
}

async function loadConfig() {
  health.value = 'checking'
  try {
    const [settings, response] = await Promise.all([
      request<PublicConfig>('/config'),
      fetch('/health', { signal: AbortSignal.timeout(8000) }),
    ])
    config.value = settings
    health.value = response.ok ? 'ok' : 'down'
  } catch {
    health.value = 'down'
  }
}

async function refresh(quiet = false) {
  if (!session.token) return
  const sequence = ++refreshSequence
  const token = session.token
  if (!quiet) loading.value = true
  const parameters = new URLSearchParams({ offset: String(page.value * 20), limit_count: '21' })
  if (view.value === 'history') {
    if (search.value.trim()) parameters.set('search', search.value.trim())
    if (filter.value) parameters.set('status', filter.value)
  }
  try {
    const [list, summary] = await Promise.all([
      request<TranslationTask[]>(`/tasks?${parameters}`),
      request<Metrics>('/metrics/summary'),
    ])
    if (token !== session.token || sequence !== refreshSequence) return
    hasMore.value = list.length > 20
    tasks.value = list.slice(0, 20)
    metrics.value = summary
    const current = tasks.value.find((task) => task.id === selectedTask.value?.id)
    if (current) selectedTask.value = current
  } catch (cause) {
    if (sequence === refreshSequence && token === session.token && !quiet) fail(cause)
  } finally {
    if (sequence === refreshSequence) loading.value = false
  }
}

function navigate(next: View) {
  if (view.value === next) {
    mobileMenu.value = false
    return
  }
  view.value = next
  page.value = 0
  mobileMenu.value = false
  if (next !== 'guide') void refresh()
}

function pickFile(file?: File) {
  if (!file || submitting.value) return
  if (!file.name.toLowerCase().endsWith('.pdf')) {
    notify('请选择 PDF 格式的论文文件。', 'error')
    return
  }
  if (!config.value) {
    notify('暂时无法获取上传限制，请确认后端服务正常后重试。', 'error')
    return
  }
  if (file.size > config.value.max_upload_bytes) {
    notify(`文件大小超过 ${maxSize.value} 限制，请选择较小的 PDF。`, 'error')
    return
  }
  if (!file.size) {
    notify('文件为空，请选择有效的 PDF。', 'error')
    return
  }
  selectedFile.value = file
  uploaded = null
  if (fileInput.value) fileInput.value.value = ''
}

function clearFile() {
  selectedFile.value = null
  uploaded = null
}

function dropFile(event: DragEvent) {
  dragging.value = false
  if (event.dataTransfer?.files.length !== 1) {
    notify('每次请选择一篇论文进行翻译。', 'info')
    return
  }
  pickFile(event.dataTransfer.files[0])
}

async function submit() {
  if (submitting.value) return
  if (!selectedFile.value) {
    fileInput.value?.click()
    return
  }
  if (!session.token) {
    authOpen.value = true
    return
  }
  if (source.value === target.value) {
    notify('源语言和目标语言不能相同。', 'error')
    return
  }
  if (activeProfile.value && !activeProfile.value.available) {
    notify('请编辑此配置并填写 Base URL 和 API Key。', 'error')
    return
  }
  submitting.value = 'uploading'
  const owner = session.token
  const file = selectedFile.value
  try {
    let fileId = uploaded?.file === file ? uploaded.id : ''
    if (!fileId) {
      const body = new FormData()
      body.append('file', file)
      const result = await request<{ id: string }>('/files/upload', { method: 'POST', body })
      fileId = result.id
      if (session.token !== owner) return
      uploaded = { file, id: fileId }
    }
    submitting.value = 'creating'
    const task = await request<TranslationTask>('/tasks', {
      method: 'POST',
      body: JSON.stringify({
        file_id: fileId,
        source: source.value,
        target: target.value,
        model: activeProfile.value
          ? modelLabel.value
          : customModel.value.trim() || selectedModel.value || null,
        profile_id: profileId.value || null,
      }),
    })
    if (session.token !== owner) return
    selectedTask.value = task
    selectedFile.value = null
    uploaded = null
    notify(
      task.reused
        ? '已找到相同配置的任务，为你复用现有记录。'
        : '论文已加入翻译队列，可以在此实时查看进展。',
      'success',
    )
    page.value = 0
    await refresh(true)
  } catch (cause) {
    fail(cause)
  } finally {
    submitting.value = ''
  }
}

async function action(task: TranslationTask, type: 'cancel' | 'retry' | 'download') {
  if (busyId.value) return
  busyId.value = task.id
  try {
    if (type === 'download') {
      await downloadTask(task)
      notify('译文已准备下载。', 'success')
    } else {
      const result = await request<TranslationTask>(`/tasks/${task.id}/${type}`, { method: 'POST' })
      if (selectedTask.value?.id === task.id) selectedTask.value = result
      notify(type === 'cancel' ? '任务已取消。' : '任务已重新加入翻译队列。', 'success')
      await refresh(true)
    }
  } catch (cause) {
    fail(cause)
  } finally {
    busyId.value = ''
  }
}

function logout() {
  if (submitting.value || busyId.value) return
  selectedTask.value = null
  uploaded = null
  clearSession()
  notify('已退出登录。', 'info')
}

function updateTask(task: TranslationTask) {
  if (selectedTask.value?.id !== task.id) return
  selectedTask.value = task
  const index = tasks.value.findIndex((item) => item.id === task.id)
  if (index !== -1) tasks.value[index] = task
  if (['SUCCESS', 'FAILED', 'CANCELLED'].includes(task.status)) void refresh(true)
}

watch(
  [
    () => selectedTask.value?.id,
    () => selectedTask.value?.generation,
    () => Boolean(selectedTask.value && ['PENDING', 'RUNNING'].includes(selectedTask.value.status)),
    () => session.token,
  ],
  () => {
    streamController?.abort()
    streamConnected.value = false
    if (
      !selectedTask.value ||
      !session.token ||
      !['PENDING', 'RUNNING'].includes(selectedTask.value.status)
    )
      return
    const id = selectedTask.value.id
    const controller = new AbortController()
    streamController = controller
    void (async () => {
      let delay = 2000
      while (!controller.signal.aborted) {
        try {
          await watchTask(id, controller.signal, (task) => {
            streamConnected.value = true
            updateTask(task)
          })
        } catch (cause) {
          if (controller.signal.aborted) return
          if (cause instanceof ApiError && [401, 403, 404].includes(cause.status)) {
            fail(cause)
            return
          }
        }
        if (controller.signal.aborted) return
        streamConnected.value = false
        // 断线后先读取持久化快照，再尝试恢复流；退出时同时清理等待器。
        await new Promise<void>((resolve) => {
          const timer = setTimeout(done, delay)
          function done() {
            clearTimeout(timer)
            controller.signal.removeEventListener('abort', done)
            resolve()
          }
          controller.signal.addEventListener('abort', done, { once: true })
        })
        if (controller.signal.aborted) return
        try {
          updateTask(await request<TranslationTask>(`/tasks/${id}`, { signal: controller.signal }))
        } catch {
          /* 下一轮重新连接，列表刷新也会同步状态。 */
        }
        delay = Math.min(delay * 2, 15_000)
      }
    })()
  },
)

watch(
  () => session.token,
  (token) => {
    refreshSequence++
    uploaded = null
    tasks.value = []
    metrics.value = null
    modelProfiles.value = []
    profileId.value = ''
    selectedModel.value = ''
    customModel.value = ''
    modelConfigOpen.value = false
    page.value = 0
    selectedTask.value = null
    loading.value = false
    if (token) {
      void refresh()
      void loadModelProfiles().catch(fail)
    }
  },
  { immediate: true },
)

watch([search, filter], () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 0
    void refresh()
  }, 350)
})

function paginate(direction: number) {
  page.value += direction
  void refresh()
}

onMounted(() => {
  void loadConfig()
  interval = setInterval(() => {
    if (!document.hidden && !loading.value && view.value !== 'guide') void refresh(true)
  }, 15_000)
})

onUnmounted(() => {
  clearInterval(interval)
  clearTimeout(noticeTimer)
  clearTimeout(searchTimer)
  streamController?.abort()
})
</script>

<template>
  <div class="app-layout">
    <button
      v-if="mobileMenu"
      class="sidebar-overlay"
      aria-label="关闭导航"
      @click="mobileMenu = false"
    ></button>
    <aside class="sidebar" :class="{ 'mobile-open': mobileMenu }">
      <a class="brand" href="#" @click.prevent="navigate('workspace')"
        ><span class="brand-mark"><BookOpen :size="24" :stroke-width="1.7" /></span
        ><span>Paper<span class="brand-accent">Trans</span><small>学术论文翻译平台</small></span></a
      >
      <p class="nav-label">我的阅读空间</p>
      <nav aria-label="主导航">
        <button :class="{ active: view === 'workspace' }" @click="navigate('workspace')">
          <LayoutDashboard :size="18" />翻译工作台<span
            class="nav-current"
            v-if="view === 'workspace'"
          ></span>
        </button>
        <button :class="{ active: view === 'history' }" @click="navigate('history')">
          <FolderOpen :size="18" />我的论文<span
            class="nav-count"
            v-if="session.token && totalTasks"
            >{{ totalTasks }}</span
          >
        </button>
        <button :class="{ active: view === 'guide' }" @click="navigate('guide')">
          <CircleHelp :size="18" />使用指南
        </button>
        <button @click="openModelConfig"><Settings2 :size="18" />模型配置</button>
      </nav>
      <div class="sidebar-bottom">
        <div class="reading-note">
          <span class="note-spark"><Sparkles :size="19" /></span>
          <p>让好奇心走得更远</p>
          <span>少一道语言障碍，<br />多一个学术视角。</span>
          <div class="note-line"></div>
        </div>
        <div class="sidebar-footer">
          <span class="mini-brand"><BookOpen :size="15" />专注每一次阅读</span
          ><span>PaperTrans · v0.1</span>
        </div>
      </div>
    </aside>

    <div class="main-shell">
      <header class="topbar">
        <div class="breadcrumb">
          <button
            class="icon-button mobile-toggle"
            aria-label="打开导航"
            @click="mobileMenu = !mobileMenu"
          >
            <Menu :size="21" /></button
          ><span>我的空间</span><span class="breadcrumb-slash">/</span><strong>{{ title }}</strong>
        </div>
        <div class="header-actions">
          <button
            class="service-status"
            :class="health"
            title="检查后端服务状态"
            @click="loadConfig"
          >
            <i></i
            >{{
              health === 'ok' ? '服务正常' : health === 'checking' ? '正在连接' : '服务未连接'
            }}</button
          ><span class="header-divider"></span>
          <template v-if="session.token"
            ><span class="user-avatar">{{ session.username.slice(0, 1).toUpperCase() }}</span
            ><span class="username">{{ session.username }}</span
            ><button
              class="icon-button"
              aria-label="退出登录"
              title="退出登录"
              :disabled="Boolean(submitting || busyId)"
              @click="logout"
            >
              <LogOut :size="17" /></button
          ></template>
          <button v-else class="login-button" @click="authOpen = true">
            <LogIn :size="16" />登录 / 注册
          </button>
        </div>
      </header>

      <main id="main-content" class="main-content">
        <p v-if="config?.translator === 'fake'" class="environment-banner">
          离线测试环境 · 当前仅复制测试 PDF，不调用翻译模型。
        </p>
        <Transition name="notice"
          ><div v-if="notice" class="notice" :class="notice.kind" role="status" aria-live="polite">
            <Check v-if="notice.kind === 'success'" :size="18" /><CircleHelp v-else :size="18" />
            <div>
              {{ notice.message
              }}<small v-if="notice.requestId">请求编号：{{ notice.requestId }}</small>
            </div>
            <button class="icon-button" aria-label="关闭通知" @click="notice = null">
              <X :size="16" />
            </button></div
        ></Transition>

        <template v-if="view === 'workspace'">
          <section class="page-heading">
            <div>
              <p class="eyebrow"><span></span> BUILT FOR YOUR NEXT DISCOVERY</p>
              <h1>让阅读，<span class="serif-highlight">跨越语言。</span></h1>
              <p class="page-description">
                把时间留给思考。上传一篇论文，让每一个新想法都清晰可读。
              </p>
            </div>
            <span class="heading-decoration" aria-hidden="true">Aa<span>文</span><i>↗</i></span>
          </section>

          <section class="stats-grid" aria-label="论文翻译统计">
            <div class="stat-card">
              <span class="stat-icon peach"><FileText :size="20" /></span>
              <div>
                <span class="stat-label">累计翻译任务</span
                ><strong>{{ session.token ? totalTasks : '—' }}<small>篇</small></strong>
              </div>
              <span class="stat-foot">你的学术阅读足迹</span>
            </div>
            <div class="stat-card">
              <span class="stat-icon green"><FileCheck2 :size="20" /></span>
              <div>
                <span class="stat-label">已完成翻译</span
                ><strong
                  >{{ session.token ? metrics?.tasks.SUCCESS || 0 : '—' }}<small>篇</small></strong
                >
              </div>
              <span class="stat-foot">随时获取完整译文</span>
            </div>
            <div class="stat-card">
              <span class="stat-icon blue"><Clock3 :size="20" /></span>
              <div>
                <span class="stat-label">正在处理</span
                ><strong>{{ session.token ? activeTasks : '—' }}<small>篇</small></strong>
              </div>
              <span class="stat-foot">{{
                activeTasks ? '在后台为你翻译中' : '准备好下一次探索'
              }}</span>
            </div>
          </section>

          <div class="workspace-grid">
            <section class="card upload-card">
              <div class="section-heading">
                <div>
                  <h2>
                    <span class="section-icon"><Plus :size="18" /></span>开启一篇新的阅读
                  </h2>
                  <p>上传论文，获取属于你的母语版本。</p>
                </div>
                <span class="subtle-tag">PDF 文档</span>
              </div>
              <form @submit.prevent="submit">
                <input
                  ref="fileInput"
                  class="visually-hidden"
                  id="pdf-upload"
                  type="file"
                  accept="application/pdf,.pdf"
                  aria-label="选择 PDF 论文"
                  :disabled="Boolean(submitting)"
                  @change="pickFile(($event.target as HTMLInputElement).files?.[0])"
                />
                <div
                  class="drop-zone"
                  :class="{ dragging, 'has-file': selectedFile, disabled: submitting }"
                  @dragover.prevent="dragging = true"
                  @dragleave.prevent="dragging = false"
                  @drop.prevent="dropFile"
                >
                  <template v-if="!selectedFile"
                    ><button
                      class="drop-target"
                      type="button"
                      :disabled="Boolean(submitting)"
                      @click="fileInput?.click()"
                    >
                      <span class="upload-illustration"
                        ><span class="upload-orbit"></span
                        ><FileText :size="33" :stroke-width="1.35" /><span class="upload-cloud"
                          ><CloudUpload :size="19" /></span></span
                      ><strong>把论文拖到这里，开始探索</strong
                      ><span>或 <span class="inline-accent">点击选择文件</span></span>
                    </button>
                    <p class="drop-hint">
                      支持 PDF 格式<span>·</span
                      >{{
                        config ? `最大 ${maxSize}，${config.max_pages} 页以内` : '正在获取文件限制'
                      }}
                    </p></template
                  >
                  <div v-else class="selected-file">
                    <span class="file-icon large"><FileText :size="33" :stroke-width="1.4" /></span
                    ><strong>{{ selectedFile.name }}</strong
                    ><span>{{ sizeLabel(selectedFile.size) }} · 已准备上传</span
                    ><button
                      class="text-button"
                      type="button"
                      :disabled="Boolean(submitting)"
                      @click="clearFile"
                    >
                      更换论文 <RefreshCw :size="12" />
                    </button>
                  </div>
                </div>
                <div class="language-fields">
                  <div class="form-field">
                    <label for="source-language">原文语言</label>
                    <div class="select-wrap">
                      <Languages :size="17" /><select
                        id="source-language"
                        v-model="source"
                        :disabled="Boolean(submitting)"
                      >
                        <option
                          v-for="language in languages"
                          :key="language.value"
                          :value="language.value"
                        >
                          {{ language.name }}
                        </option></select
                      ><ChevronDown :size="14" />
                    </div>
                  </div>
                  <span class="language-arrow"><ArrowRight :size="18" /></span>
                  <div class="form-field">
                    <label for="target-language">译文语言</label>
                    <div class="select-wrap">
                      <Languages :size="17" /><select
                        id="target-language"
                        v-model="target"
                        :disabled="Boolean(submitting)"
                      >
                        <option
                          v-for="language in languages"
                          :key="language.value"
                          :value="language.value"
                        >
                          {{ language.name }}
                        </option></select
                      ><ChevronDown :size="14" />
                    </div>
                  </div>
                </div>
                <div class="configuration-fields">
                  <div class="configuration-heading">
                    <span>翻译配置</span
                    ><button
                      type="button"
                      class="text-button settings-button"
                      @click="openModelConfig"
                    >
                      <Settings2 :size="14" />管理模型配置
                    </button>
                  </div>
                  <div class="model-select-grid">
                    <div class="form-field">
                      <label for="translation-profile">配置方案</label>
                      <div class="select-wrap">
                        <select
                          id="translation-profile"
                          v-model="profileId"
                          :disabled="Boolean(submitting)"
                        >
                          <option value="">服务默认</option>
                          <option
                            v-for="profile in modelProfiles"
                            :key="profile.id"
                            :value="profile.id"
                          >
                            {{ profile.name }}{{ profile.available ? '' : ' · 需补充接口与密钥' }}
                          </option></select
                        ><ChevronDown :size="14" />
                      </div>
                    </div>
                    <div class="form-field">
                      <label for="translation-model">翻译模型</label
                      ><ModelCombobox
                        id="translation-model"
                        v-model="selectedModel"
                        :options="selectableModels"
                        :placeholder="
                          activeProfile?.default_model ||
                          config?.default_model ||
                          '搜索或输入模型 ID'
                        "
                        :disabled="Boolean(submitting)"
                      />
                    </div>
                  </div>
                  <p v-if="activeProfile && !activeProfile.available" class="provider-missing-hint">
                    请在“管理模型配置”中补充此配置的 Base URL 和 API Key。
                  </p>
                  <div v-if="!activeProfile" class="model-line">
                    <span
                      ><span class="model-dot"></span>{{ modelLabel
                      }}<span class="model-caption">当前模型</span></span
                    ><button
                      type="button"
                      class="text-button settings-button"
                      :aria-expanded="advanced"
                      aria-controls="model-settings"
                      @click="advanced = !advanced"
                    >
                      <Settings2 :size="14" />翻译设置<ChevronDown
                        :size="12"
                        :class="{ rotated: advanced }"
                      />
                    </button>
                  </div>
                  <div
                    v-if="advanced && !activeProfile"
                    id="model-settings"
                    class="advanced-settings"
                  >
                    <label for="model">模型名称</label
                    ><input
                      id="model"
                      v-model="customModel"
                      :placeholder="config?.default_model || '使用服务默认模型'"
                      maxlength="120"
                      :disabled="Boolean(submitting)"
                    />
                    <p class="field-hint">
                      留空使用默认模型；其他服务请在“管理模型配置”中添加并选择。
                    </p>
                  </div>
                </div>
                <button
                  class="button primary translate-button"
                  type="submit"
                  :disabled="
                    Boolean(submitting) ||
                    !config ||
                    health === 'down' ||
                    Boolean(activeProfile && !activeProfile.available)
                  "
                >
                  <LoaderCircle v-if="submitting" :size="18" class="spin" /><Sparkles
                    v-else
                    :size="18"
                  />{{
                    submitting === 'uploading'
                      ? '正在上传文档…'
                      : submitting === 'creating'
                        ? '正在创建翻译任务…'
                        : '开始翻译'
                  }}<ArrowRight v-if="!submitting" :size="17" />
                </button>
                <p class="upload-privacy">
                  <ShieldCheck
                    :size="13"
                  />文件仅对你的账号可见<span>·</span>翻译将消耗已配置的模型额度
                </p>
              </form>
            </section>

            <aside class="reading-panel">
              <div class="reading-panel-top">
                <span class="editorial-label">READ WITHOUT BOUNDARIES</span
                ><span class="editorial-cross">✳</span>
                <h2>看见原文的严谨，<br />读懂思想的<span>温度。</span></h2>
                <p>让语言成为桥梁，<br />让研究回到研究本身。</p>
              </div>
              <div class="paper-scene" aria-hidden="true">
                <div class="paper-shadow"></div>
                <div class="paper-back">
                  <span>RESEARCH PAPER</span><i></i><i></i><i></i>
                  <div class="paper-chart"><b></b><b></b><b></b><b></b><b></b></div>
                </div>
                <div class="paper-front">
                  <span class="paper-tab">中文译文 <Check :size="10" /></span
                  ><strong>让知识，自由流动。</strong><span class="paper-mini-heading">摘 要</span
                  ><i></i><i></i><i></i>
                  <div class="paper-formula">E = mc<sup>2</sup></div>
                  <i></i><i></i>
                </div>
                <div class="translation-stamp"><Languages :size="21" /></div>
              </div>
              <div class="reading-benefits">
                <span><CheckCheck :size="15" />尽力保留版式与公式</span
                ><span><CheckCheck :size="15" />后台处理，无需等待页面</span
                ><span><CheckCheck :size="15" />相同论文与配置自动复用</span>
              </div>
              <button class="guide-link" @click="navigate('guide')">
                了解论文翻译流程 <ArrowUpRight :size="16" />
              </button>
            </aside>
          </div>
        </template>

        <section
          v-if="view !== 'guide'"
          class="card tasks-card"
          :class="{ 'history-card': view === 'history' }"
        >
          <div v-if="view === 'history'" class="history-heading">
            <div>
              <p class="eyebrow">YOUR RESEARCH LIBRARY</p>
              <h1>每一次阅读，都有迹可循。</h1>
              <p class="page-description">管理论文译文，继续未完成的探索。</p>
            </div>
            <button class="button primary" @click="navigate('workspace')">
              <Plus :size="17" />翻译新论文
            </button>
          </div>
          <div class="section-heading tasks-heading">
            <div>
              <h2>
                <History :size="18" />{{ view === 'workspace' ? '最近的翻译' : '全部论文任务'
                }}<span v-if="session.token" class="count-label">{{ totalTasks }}</span>
              </h2>
              <p v-if="view === 'workspace'">从这里，继续你的学术探索。</p>
            </div>
            <div class="task-heading-actions">
              <button
                v-if="session.token"
                class="icon-button"
                aria-label="刷新任务列表"
                title="刷新任务列表"
                :disabled="loading"
                @click="refresh()"
              >
                <RefreshCw :size="16" :class="{ spin: loading }" /></button
              ><button v-if="view === 'workspace'" class="text-button" @click="navigate('history')">
                查看全部 <ArrowRight :size="14" />
              </button>
            </div>
          </div>
          <div v-if="view === 'history' && session.token" class="task-toolbar">
            <div class="search-field">
              <Search :size="17" /><input
                ref="searchInput"
                v-model="search"
                placeholder="搜索论文文件名"
                aria-label="搜索论文文件名"
                maxlength="160"
              />
            </div>
            <div class="filter-wrap">
              <select v-model="filter" aria-label="按任务状态筛选">
                <option value="">全部状态</option>
                <option value="PENDING">等待翻译</option>
                <option value="RUNNING">正在翻译</option>
                <option value="SUCCESS">翻译完成</option>
                <option value="FAILED">翻译失败</option>
                <option value="CANCELLED">已取消</option></select
              ><ChevronDown :size="14" />
            </div>
          </div>
          <template v-if="session.token && displayedTasks.length"
            ><TaskTable
              :tasks="displayedTasks"
              :busy-id="busyId"
              :loading="loading"
              @detail="selectedTask = $event"
              @download="action($event, 'download')"
              @retry="action($event, 'retry')"
              @cancel="action($event, 'cancel')"
            />
            <div v-if="view === 'history'" class="pagination">
              <span>第 {{ page + 1 }} 页 · 本页 {{ tasks.length }} 篇</span>
              <div>
                <button
                  class="button secondary compact"
                  :disabled="page === 0 || loading"
                  @click="paginate(-1)"
                >
                  <ArrowLeft :size="14" />上一页</button
                ><button
                  class="button secondary compact"
                  :disabled="!hasMore || loading"
                  @click="paginate(1)"
                >
                  下一页<ArrowRight :size="14" />
                </button>
              </div>
            </div>
          </template>
          <div v-else class="tasks-empty">
            <span class="empty-icon"
              ><component
                :is="loading ? LoaderCircle : session.token ? FolderOpen : BookOpen"
                :size="27"
                :stroke-width="1.4"
                :class="{ spin: loading }"
            /></span>
            <h3>
              {{
                loading
                  ? '正在整理你的论文…'
                  : !session.token
                    ? '你的下一篇发现，从这里开始'
                    : search || filter
                      ? '还没有找到符合条件的论文'
                      : '还没有翻译过的论文'
              }}
            </h3>
            <p>
              {{
                loading
                  ? '稍等片刻，马上就好。'
                  : !session.token
                    ? '登录后，上传第一篇论文。你的译文和阅读记录都会保存在这里。'
                    : search || filter
                      ? '换一个关键词，或尝试其他任务状态。'
                      : '上传一篇感兴趣的论文，让阅读不再受语言限制。'
              }}
            </p>
            <button v-if="!session.token" class="text-button" @click="authOpen = true">
              登录，开启阅读 <ArrowRight :size="14" /></button
            ><button
              v-else-if="!loading && view === 'history' && !search && !filter"
              class="text-button"
              @click="navigate('workspace')"
            >
              上传第一篇论文 <ArrowRight :size="14" />
            </button>
          </div>
        </section>

        <template v-if="view === 'guide'"
          ><section class="page-heading">
            <div>
              <p class="eyebrow">A LITTLE GUIDE, A BIGGER WORLD</p>
              <h1>好的阅读，<span class="serif-highlight">从容开始。</span></h1>
              <p class="page-description">三步获取论文译文，把更多时间留给你的研究。</p>
            </div>
          </section>
          <div class="guide-steps">
            <article
              class="card"
              v-for="(step, i) in [
                {
                  title: '上传你的论文',
                  text: `登录账号后选择 PDF，单次上传一篇，最大 ${maxSize}。不支持加密或损坏的文件。`,
                  icon: CloudUpload,
                },
                {
                  title: '选择语言，开始翻译',
                  text: '选择原文与译文语言，确认模型后提交。任务会在后台执行，可随时回来查看。',
                  icon: Languages,
                },
                {
                  title: '获取译文，继续探索',
                  text: '翻译完成后下载 PDF。相同文档和配置会优先复用已有任务与有效译文。',
                  icon: ArrowDownToLine,
                },
              ]"
              :key="i"
            >
              <span class="guide-number">0{{ i + 1 }}</span
              ><component :is="step.icon" :size="27" />
              <h2>{{ step.title }}</h2>
              <p>{{ step.text }}</p>
            </article>
          </div>
          <section class="card faq-card">
            <h2>你可能想了解</h2>
            <details open>
              <summary>翻译会改变论文的版式吗？</summary>
              <p>
                引擎会尽力保留版面、公式与图表。复杂版面、扫描件或特殊字体可能影响结果，重要内容建议对照原文核查。
              </p>
            </details>
            <details>
              <summary>翻译需要多久？为什么没有百分比？</summary>
              <p>
                时间取决于页数、版面和模型响应。页面显示实际处理阶段，未提供可靠百分比时不估算数值；你可以关闭页面，稍后回来查看。
              </p>
            </details>
            <details>
              <summary>翻译失败后应该怎么做？</summary>
              <p>
                在任务详情查看错误提示。暂时故障会在限次内自动重试；任务最终失败后，可以点击重新翻译。取消会停止当前任务，之后仍可重试。
              </p>
            </details>
            <details>
              <summary>我的文件和模型额度如何处理？</summary>
              <p>
                文件和译文仅允许所属账号访问。翻译内容会发送至已配置的模型服务处理，调用会消耗该服务的
                API 额度；确认论文可以发送后再开始翻译。
              </p>
            </details>
            <button class="button primary" @click="navigate('workspace')">
              开始我的下一篇阅读 <ArrowRight :size="16" />
            </button>
          </section>
        </template>

        <footer class="page-footer">
          <span><BookOpen :size="14" />为每一份求知欲，搭一座桥。</span
          ><span>PaperTrans · 学术阅读，少一道语言障碍</span>
        </footer>
      </main>
    </div>
    <AuthDialog
      :open="authOpen"
      @close="authOpen = false"
      @success="notify('登录成功，欢迎来到你的阅读空间。', 'success')"
    />
    <TaskDetail
      :task="selectedTask"
      :busy-id="busyId"
      :stream-connected="streamConnected"
      @close="selectedTask = null"
      @download="action($event, 'download')"
      @retry="action($event, 'retry')"
      @cancel="action($event, 'cancel')"
    />
    <ModelConfigDialog
      :open="modelConfigOpen"
      :profiles="modelProfiles"
      @close="modelConfigOpen = false"
      @changed="profilesChanged"
    />
  </div>
</template>
