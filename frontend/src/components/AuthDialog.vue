<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { ArrowRight, BookOpen, Eye, EyeOff, LoaderCircle, X } from '@lucide/vue'
import { request, setSession } from '../api'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: []; success: [] }>()
const dialog = ref<HTMLDialogElement>()
const usernameInput = ref<HTMLInputElement>()
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const visible = ref(false)
const busy = ref(false)
const error = ref('')

watch(
  () => props.open,
  async (open) => {
    if (open) {
      error.value = ''
      dialog.value?.showModal()
      await nextTick()
      usernameInput.value?.focus()
    } else {
      dialog.value?.close()
      password.value = ''
    }
  },
  { flush: 'post' },
)

function close() {
  if (!busy.value) emit('close')
}

function switchMode() {
  mode.value = mode.value === 'login' ? 'register' : 'login'
  error.value = ''
  password.value = ''
}

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const body = JSON.stringify({ username: username.value, password: password.value })
    if (mode.value === 'register') await request('/auth/register', { method: 'POST', body })
    const result = await request<{ access_token: string }>('/auth/login', { method: 'POST', body })
    setSession(result.access_token, username.value)
    emit('success')
    emit('close')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '暂时无法登录，请稍后重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog
    ref="dialog"
    class="auth-dialog"
    aria-labelledby="auth-title"
    @cancel.prevent="close"
    @click="
      (event) => {
        if (event.target === event.currentTarget) close()
      }
    "
  >
    <div class="auth-body">
      <button
        class="icon-button dialog-close"
        aria-label="关闭登录窗口"
        :disabled="busy"
        @click="close"
      >
        <X :size="19" />
      </button>
      <div class="brand-mark auth-mark"><BookOpen :size="25" :stroke-width="1.8" /></div>
      <p class="eyebrow">YOUR READING JOURNEY</p>
      <h2 id="auth-title">
        {{ mode === 'login' ? '欢迎回到 PaperTrans' : '开启你的学术阅读空间' }}
      </h2>
      <p class="muted">
        {{
          mode === 'login'
            ? '登录后，继续你的论文阅读之旅。'
            : '创建账号，保存并管理每一篇论文译文。'
        }}
      </p>
      <form @submit.prevent="submit">
        <label for="username">用户名</label>
        <input
          id="username"
          ref="usernameInput"
          v-model="username"
          name="username"
          autocomplete="username"
          required
          minlength="3"
          maxlength="80"
          pattern="[a-zA-Z0-9_.\-]+"
          placeholder="请输入用户名"
          :disabled="busy"
        />
        <p v-if="mode === 'register'" class="field-hint">
          至少 3 位，支持字母、数字、下划线、短横线和点
        </p>
        <label for="password">密码</label>
        <div class="password-field">
          <input
            id="password"
            v-model="password"
            :type="visible ? 'text' : 'password'"
            name="password"
            required
            minlength="10"
            maxlength="128"
            :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
            placeholder="至少 10 位密码"
            :disabled="busy"
          />
          <button
            type="button"
            class="icon-button"
            :aria-label="visible ? '隐藏密码' : '显示密码'"
            @click="visible = !visible"
          >
            <component :is="visible ? EyeOff : Eye" :size="17" />
          </button>
        </div>
        <p v-if="error" class="form-error" role="alert">{{ error }}</p>
        <button class="button primary auth-submit" type="submit" :disabled="busy">
          <LoaderCircle v-if="busy" class="spin" :size="17" />
          {{ busy ? '正在处理…' : mode === 'login' ? '登录工作台' : '创建账号并登录' }}
          <ArrowRight v-if="!busy" :size="17" />
        </button>
      </form>
      <p class="auth-switch">
        {{ mode === 'login' ? '还没有账号？' : '已经有账号？' }}
        <button class="text-button" :disabled="busy" @click="switchMode">
          {{ mode === 'login' ? '立即注册' : '前往登录' }}
        </button>
      </p>
      <p class="auth-footer">你的论文与译文，仅属于你的账号。</p>
    </div>
  </dialog>
</template>
