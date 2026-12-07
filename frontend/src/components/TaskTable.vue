<script setup lang="ts">
import { ArrowDownToLine, ArrowUpRight, FileText, LoaderCircle, RotateCcw, X } from '@lucide/vue'
import type { TranslationTask } from '../types'
import { statusLabel, timeLabel, languageLabel, stageLabel } from '../format'

defineProps<{ tasks: TranslationTask[]; busyId: string; loading: boolean }>()
defineEmits<{
  detail: [task: TranslationTask]
  download: [task: TranslationTask]
  retry: [task: TranslationTask]
  cancel: [task: TranslationTask]
}>()
</script>

<template>
  <div class="task-table-wrap" :aria-busy="loading">
    <table class="task-table">
      <thead>
        <tr>
          <th>论文文件</th>
          <th>翻译语言</th>
          <th>状态</th>
          <th>创建时间</th>
          <th class="align-right">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="task in tasks" :key="task.id">
          <td>
            <button class="file-cell" @click="$emit('detail', task)">
              <span class="file-icon small"><FileText :size="20" :stroke-width="1.6" /></span>
              <span
                ><strong :title="task.file_name">{{ task.file_name || '论文文件.pdf' }}</strong>
                <span class="file-subtitle"
                  >{{ task.options.model }}
                  <span v-if="task.cache_hits">· 已复用 {{ task.cache_hits }} 次</span></span
                >
              </span>
            </button>
          </td>
          <td>
            <span class="language-pair"
              >{{ languageLabel(task.options.source) }} <span>→</span>
              {{ languageLabel(task.options.target) }}</span
            >
          </td>
          <td>
            <span class="status-pill" :class="task.status.toLowerCase()"
              ><i :class="{ pulse: task.status === 'RUNNING' }"></i
              >{{ statusLabel(task.status) }}</span
            >
            <span
              v-if="task.status === 'RUNNING' || task.stage === 'retry_wait'"
              class="stage-caption"
              >{{ stageLabel(task.stage) }}</span
            >
          </td>
          <td class="task-date">{{ timeLabel(task.created_at) }}</td>
          <td>
            <div class="row-actions">
              <LoaderCircle v-if="busyId === task.id" :size="17" class="spin" />
              <button
                v-if="task.status === 'SUCCESS'"
                class="icon-button download-action"
                :disabled="busyId === task.id"
                :aria-label="`下载 ${task.file_name || '论文译文'}`"
                title="下载译文"
                @click="$emit('download', task)"
              >
                <ArrowDownToLine :size="18" />
              </button>
              <button
                v-if="['FAILED', 'CANCELLED'].includes(task.status)"
                class="icon-button"
                :disabled="busyId === task.id"
                aria-label="重试任务"
                title="重试任务"
                @click="$emit('retry', task)"
              >
                <RotateCcw :size="17" />
              </button>
              <button
                v-if="['PENDING', 'RUNNING'].includes(task.status)"
                class="icon-button"
                :disabled="busyId === task.id"
                aria-label="取消任务"
                title="取消任务"
                @click="$emit('cancel', task)"
              >
                <X :size="17" />
              </button>
              <button
                class="icon-button"
                aria-label="查看任务详情"
                title="查看详情"
                @click="$emit('detail', task)"
              >
                <ArrowUpRight :size="18" />
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
