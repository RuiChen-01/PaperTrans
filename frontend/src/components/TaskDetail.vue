<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowDownToLine, Check, Clock3, FileText, LoaderCircle, RotateCcw, X } from '@lucide/vue'
import type { TranslationTask } from '../types'
import { languageLabel, sizeLabel, stageLabel, statusLabel, timeLabel } from '../format'
import { taskError } from '../api'

const props = defineProps<{
  task: TranslationTask | null
  busyId: string
  streamConnected: boolean
}>()
const emit = defineEmits<{
  close: []
  download: [task: TranslationTask]
  retry: [task: TranslationTask]
  cancel: [task: TranslationTask]
}>()
const dialog = ref<HTMLDialogElement>()
const providerNames: Record<string, string> = {
  deepseek: 'DeepSeek',
  kimi: 'Kimi',
  compatible: 'OpenAI 兼容服务',
}
const active = computed(() => props.task && ['PENDING', 'RUNNING'].includes(props.task.status))
watch(
  () => props.task?.id,
  (id) => {
    if (id) dialog.value?.showModal()
    else dialog.value?.close()
  },
  { flush: 'post' },
)
</script>

<template>
  <dialog
    ref="dialog"
    class="detail-dialog"
    aria-labelledby="detail-title"
    @cancel.prevent="emit('close')"
    @click="
      (event) => {
        if (event.target === event.currentTarget) emit('close')
      }
    "
  >
    <div v-if="task" class="detail-body">
      <button class="icon-button dialog-close" aria-label="关闭任务详情" @click="emit('close')">
        <X :size="19" />
      </button>
      <p class="eyebrow">TRANSLATION DETAILS</p>
      <h2 id="detail-title">你的论文阅读进展</h2>
      <div class="detail-file">
        <span class="file-icon"><FileText :size="25" /></span>
        <div>
          <h3>{{ task.file_name || '论文文件.pdf' }}</h3>
          <p class="muted">
            {{ task.file_size ? sizeLabel(task.file_size) + ' · ' : ''
            }}{{ timeLabel(task.created_at) }} 创建
          </p>
        </div>
      </div>
      <div class="detail-status" :class="task.status.toLowerCase()">
        <LoaderCircle v-if="active" :size="24" class="spin" /><Check
          v-else-if="task.status === 'SUCCESS'"
          :size="24"
        /><Clock3 v-else :size="24" />
        <div>
          <strong>{{ statusLabel(task.status) }}</strong>
          <p>
            {{
              task.status === 'SUCCESS'
                ? '译文已经准备好，开始下一段探索吧。'
                : stageLabel(task.stage)
            }}
          </p>
        </div>
      </div>
      <p v-if="active" class="stream-label">
        <i :class="{ connected: streamConnected }"></i
        >{{ streamConnected ? '实时状态已连接' : '正在同步任务状态'
        }}<span>以实际处理阶段更新</span>
      </p>
      <p v-if="task.error" class="form-error" role="alert">
        {{ taskError(task.error) }} <small>错误标识：{{ task.error }}</small>
      </p>
      <dl class="detail-grid">
        <div v-if="task.options.profile_name">
          <dt>配置方案</dt>
          <dd>{{ task.options.profile_name }}</dd>
        </div>
        <div v-if="task.options.provider">
          <dt>模型供应商</dt>
          <dd>
            {{
              task.options.provider_name ||
              providerNames[task.options.provider] ||
              task.options.provider
            }}
          </dd>
        </div>
        <div>
          <dt>翻译方向</dt>
          <dd>
            {{ languageLabel(task.options.source) }} → {{ languageLabel(task.options.target) }}
          </dd>
        </div>
        <div>
          <dt>翻译模型</dt>
          <dd>{{ task.options.model }}</dd>
        </div>
        <div>
          <dt>执行次数</dt>
          <dd>{{ task.attempts }} 次</dd>
        </div>
        <div>
          <dt>累计执行时间</dt>
          <dd>{{ task.duration.toFixed(1) }} 秒</dd>
        </div>
      </dl>
      <p class="task-identifier">
        任务编号 <span>{{ task.id }}</span>
      </p>
      <div class="detail-actions">
        <button
          v-if="active"
          class="button secondary"
          :disabled="busyId === task.id"
          @click="emit('cancel', task)"
        >
          <X :size="16" />取消任务
        </button>
        <button
          v-if="['FAILED', 'CANCELLED'].includes(task.status)"
          class="button primary"
          :disabled="busyId === task.id"
          @click="emit('retry', task)"
        >
          <RotateCcw :size="16" />重新翻译
        </button>
        <button
          v-if="task.status === 'SUCCESS'"
          class="button primary"
          :disabled="busyId === task.id"
          @click="emit('download', task)"
        >
          <ArrowDownToLine :size="17" />下载翻译 PDF
        </button>
        <button class="button secondary" @click="emit('close')">返回工作台</button>
      </div>
    </div>
  </dialog>
</template>
