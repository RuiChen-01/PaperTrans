<script setup lang="ts">
import { nextTick, reactive, ref, watch } from 'vue'
import {
  Check,
  ChevronRight,
  Eye,
  EyeOff,
  LoaderCircle,
  PlugZap,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from '@lucide/vue'
import { request } from '../api'
import type { ModelDiscovery, ModelProfile } from '../types'
import ModelCombobox from './ModelCombobox.vue'

const props = defineProps<{ open: boolean; profiles: ModelProfile[] }>()
const emit = defineEmits<{ close: []; changed: [id?: string] }>()
const dialog = ref<HTMLDialogElement>()
const editingId = ref('')
const busy = ref(false)
const connecting = ref<'' | 'test' | 'discover'>('')
const error = ref('')
const success = ref('')
const saved = ref(false)
const visibleKey = ref(false)
const hasStoredKey = ref(false)
const fetchedModels = ref<string[]>([])
const modelsSignature = ref<string | null>(null)
const draft = reactive({ name: '', base_url: '', api_key: '', default_model: '' })
let hydrating = false
let originalBaseUrl = ''
let requestVersion = 0
let controller: AbortController | null = null

function invalidateConnection() {
  controller?.abort()
  requestVersion++
  connecting.value = ''
  fetchedModels.value = []
  modelsSignature.value = null
  draft.default_model = ''
  error.value = ''
  success.value = ''
  saved.value = false
}

watch(
  [() => draft.base_url, () => draft.api_key],
  () => {
    if (!hydrating) invalidateConnection()
  },
  { flush: 'sync' },
)

function fill(profile?: ModelProfile) {
  controller?.abort()
  requestVersion++
  hydrating = true
  editingId.value = profile?.id || ''
  originalBaseUrl = profile?.base_url || ''
  Object.assign(draft, {
    name: profile?.name || '',
    base_url: originalBaseUrl,
    api_key: '',
    default_model: profile?.default_model || '',
  })
  hasStoredKey.value = Boolean(profile?.has_api_key)
  fetchedModels.value = profile?.has_api_key ? [...profile.models] : []
  modelsSignature.value = null
  connecting.value = ''
  error.value = ''
  success.value = ''
  saved.value = false
  visibleKey.value = false
  hydrating = false
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      fill()
      dialog.value?.showModal()
      await nextTick()
      dialog.value?.querySelector('input')?.focus()
    } else {
      controller?.abort()
      requestVersion++
      dialog.value?.close()
      draft.api_key = ''
    }
  },
  { flush: 'post' },
)

function close() {
  if (!busy.value) emit('close')
}

async function connect(type: 'test' | 'discover') {
  if (busy.value || connecting.value) return
  if (!draft.base_url.trim()) {
    error.value = '请先输入 Base URL。'
    return
  }
  if (!draft.api_key.trim() && !hasStoredKey.value) {
    error.value = '请输入 API Key；修改接口地址后需重新输入密钥。'
    return
  }
  connecting.value = type
  saved.value = false
  error.value = ''
  success.value = ''
  const sequence = ++requestVersion
  controller = new AbortController()
  try {
    const result = await request<ModelDiscovery>(
      `/model-configs/${type === 'test' ? 'test-connection' : 'discover'}`,
      {
        method: 'POST',
        signal: controller.signal,
        body: JSON.stringify({
          base_url: draft.base_url.trim(),
          api_key: draft.api_key.trim() || null,
          profile_id: editingId.value || null,
        }),
      },
    )
    if (sequence !== requestVersion) return
    hydrating = true
    draft.base_url = result.base_url
    hydrating = false
    fetchedModels.value = result.models
    modelsSignature.value = result.models_signature
    if (!draft.default_model) draft.default_model = result.models[0] || ''
    success.value = `${type === 'test' ? '连接成功' : '模型列表已刷新'} · 接口实际返回 ${result.count} 个模型 · ${result.elapsed_ms} ms${result.truncated ? '（展示前 1000 个）' : ''}`
  } catch (cause) {
    if (sequence !== requestVersion) return
    fetchedModels.value = []
    modelsSignature.value = null
    error.value = cause instanceof Error ? cause.message : '连接失败，请检查接口和密钥。'
  } finally {
    if (sequence === requestVersion) connecting.value = ''
  }
}

async function save() {
  if (busy.value || connecting.value) return
  busy.value = true
  error.value = ''
  try {
    const profile = await request<ModelProfile>(
      `/model-configs${editingId.value ? '/' + editingId.value : ''}`,
      {
        method: editingId.value ? 'PUT' : 'POST',
        body: JSON.stringify({
          name: draft.name.trim(),
          base_url: draft.base_url.trim(),
          api_key: draft.api_key.trim() || null,
          models: fetchedModels.value,
          models_signature: modelsSignature.value,
          default_model: draft.default_model.trim(),
        }),
      },
    )
    fill(profile)
    saved.value = true
    emit('changed', profile.id)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '保存失败，请重试。'
  } finally {
    busy.value = false
  }
}

async function remove() {
  if (!editingId.value || busy.value) return
  busy.value = true
  try {
    await request(`/model-configs/${editingId.value}`, { method: 'DELETE' })
    fill()
    emit('changed')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除失败，请重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog
    ref="dialog"
    class="model-config-dialog"
    aria-labelledby="model-config-title"
    @cancel.prevent="close"
    @click="
      (event) => {
        if (event.target === event.currentTarget) close()
      }
    "
  >
    <div class="model-config-header">
      <div>
        <p class="eyebrow">CONNECT YOUR OWN API</p>
        <h2 id="model-config-title">管理翻译模型配置</h2>
        <p class="muted">连接任意 OpenAI 兼容接口，获取真实模型列表。</p>
      </div>
      <button class="icon-button" aria-label="关闭模型配置" :disabled="busy" @click="close">
        <X :size="19" />
      </button>
    </div>
    <div class="model-config-layout">
      <aside class="profile-list">
        <p class="profile-list-label">
          已保存的配置 <span>{{ profiles.length }} / 20</span>
        </p>
        <button
          v-for="profile in profiles"
          :key="profile.id"
          class="profile-option"
          :class="{ selected: editingId === profile.id }"
          :disabled="busy"
          @click="fill(profile)"
        >
          <span
            ><strong>{{ profile.name }}</strong
            ><small>{{ profile.base_url || '需要重新填写接口与密钥' }}</small></span
          ><ChevronRight :size="15" />
        </button>
        <p v-if="!profiles.length" class="profile-list-empty">
          填写接口地址与密钥，<br />保存你的第一套配置。
        </p>
        <button
          class="button secondary new-profile-button"
          :disabled="busy || profiles.length >= 20"
          @click="fill()"
        >
          <Plus :size="15" />新增配置
        </button>
        <p class="profile-default-note">密钥经后端加密保存。<br />编辑时留空可保留原密钥。</p>
      </aside>
      <form class="profile-editor" @submit.prevent="save">
        <label for="profile-name">配置名称</label
        ><input
          id="profile-name"
          v-model="draft.name"
          maxlength="80"
          required
          :disabled="busy"
          placeholder="为这套接口起一个名称"
        />
        <label for="profile-base-url">Base URL</label
        ><input
          id="profile-base-url"
          v-model="draft.base_url"
          type="url"
          maxlength="2048"
          required
          :disabled="busy"
          placeholder="填写服务商提供的 API 根地址"
          autocomplete="off"
        />
        <p class="field-hint">
          支持带 /v1 的地址及自定义前缀，不需要填写 /models 或 /chat/completions。
        </p>
        <label for="profile-api-key"
          >API Key <span v-if="hasStoredKey" class="label-detail">已保存：••••••••</span></label
        >
        <div class="password-field">
          <input
            id="profile-api-key"
            v-model="draft.api_key"
            :type="visibleKey ? 'text' : 'password'"
            maxlength="8192"
            :disabled="busy"
            :placeholder="hasStoredKey ? '留空保留原密钥；输入新值可替换' : '请输入 API Key'"
            autocomplete="new-password"
            spellcheck="false"
          /><button
            type="button"
            class="icon-button"
            :aria-label="visibleKey ? '隐藏 API Key' : '显示 API Key'"
            @click="visibleKey = !visibleKey"
          >
            <component :is="visibleKey ? EyeOff : Eye" :size="16" />
          </button>
        </div>
        <div class="connection-actions">
          <button
            type="button"
            class="button secondary compact"
            :disabled="busy || Boolean(connecting)"
            @click="connect('test')"
          >
            <LoaderCircle v-if="connecting === 'test'" :size="14" class="spin" /><PlugZap
              v-else
              :size="14"
            />测试连接</button
          ><button
            type="button"
            class="button secondary compact"
            :disabled="busy || Boolean(connecting)"
            @click="connect('discover')"
          >
            <LoaderCircle v-if="connecting === 'discover'" :size="14" class="spin" /><RefreshCw
              v-else
              :size="14"
            />刷新模型列表
          </button>
        </div>
        <p class="field-hint">
          请求由后端发送，不在浏览器中直连服务商。测试使用模型列表接口，不发送论文或生成文本。
        </p>
        <p v-if="success" class="profile-save-success" role="status">
          <Check :size="14" />{{ success }}
        </p>
        <label for="profile-default"
          >默认模型
          <span class="label-detail">{{
            fetchedModels.length ? `${fetchedModels.length} 个接口返回模型` : '支持手动输入'
          }}</span></label
        ><ModelCombobox
          id="profile-default"
          v-model="draft.default_model"
          :options="fetchedModels"
          :disabled="busy"
          placeholder="搜索模型，或直接填写模型 ID"
        />
        <p class="field-hint">
          服务不支持 /models 时，可手动填写模型 ID 后保存。修改地址或密钥将清除旧列表。
        </p>
        <p v-if="saved" class="profile-save-success" role="status">
          <Check :size="14" />配置已保存，密钥不会回传浏览器。
        </p>
        <p v-if="error" class="form-error" role="alert">{{ error }}</p>
        <div class="profile-editor-actions">
          <button
            v-if="editingId"
            class="text-button danger-text"
            type="button"
            :disabled="busy"
            @click="remove"
          >
            <Trash2 :size="14" />删除配置</button
          ><button
            class="button primary"
            type="submit"
            :disabled="
              busy ||
              Boolean(connecting) ||
              !draft.name.trim() ||
              !draft.base_url.trim() ||
              !draft.default_model.trim()
            "
          >
            <LoaderCircle v-if="busy" :size="15" class="spin" />{{
              busy ? '正在保存…' : '保存配置'
            }}
          </button>
        </div>
      </form>
    </div>
  </dialog>
</template>
