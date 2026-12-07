<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, useId } from 'vue'
import { Check, ChevronDown, Search } from '@lucide/vue'

const props = defineProps<{
  modelValue: string
  options: string[]
  id: string
  placeholder?: string
  disabled?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const root = ref<HTMLElement>()
const open = ref(false)
const searching = ref(false)
const active = ref(-1)
const listId = useId()
const filtered = computed(() =>
  props.options
    .filter(
      (model) => !searching.value || model.toLowerCase().includes(props.modelValue.toLowerCase()),
    )
    .slice(0, 100),
)

function focus() {
  open.value = true
  searching.value = false
}

function choose(model: string) {
  emit('update:modelValue', model)
  open.value = false
  searching.value = false
  active.value = -1
}
function input(event: Event) {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
  searching.value = true
  open.value = true
  active.value = -1
}
function keyboard(event: KeyboardEvent) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    open.value = true
    active.value = Math.max(
      0,
      Math.min(filtered.value.length - 1, active.value + (event.key === 'ArrowDown' ? 1 : -1)),
    )
  } else if (
    event.key === 'Enter' &&
    open.value &&
    active.value >= 0 &&
    filtered.value[active.value]
  ) {
    event.preventDefault()
    choose(filtered.value[active.value]!)
  } else if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    event.stopPropagation()
    open.value = false
  } else if (event.key === 'Tab') open.value = false
}
function outside(event: PointerEvent) {
  if (!root.value?.contains(event.target as Node)) open.value = false
}
onMounted(() => document.addEventListener('pointerdown', outside))
onUnmounted(() => document.removeEventListener('pointerdown', outside))
</script>

<template>
  <div ref="root" class="model-combobox">
    <div class="model-combobox-input">
      <Search :size="15" /><input
        :id="id"
        :value="modelValue"
        role="combobox"
        aria-autocomplete="list"
        :aria-controls="listId"
        :aria-expanded="open"
        :aria-activedescendant="active >= 0 ? `${listId}-${active}` : undefined"
        :placeholder="placeholder || '搜索或手动输入模型 ID'"
        :disabled="disabled"
        autocomplete="off"
        maxlength="200"
        @input="input"
        @focus="focus"
        @keydown="keyboard"
      /><ChevronDown :size="14" />
    </div>
    <div v-if="open && !disabled" class="model-combobox-popover">
      <ul :id="listId" role="listbox" aria-label="可用模型">
        <li
          v-for="(model, index) in filtered"
          :id="`${listId}-${index}`"
          :key="model"
          role="option"
          :aria-selected="modelValue === model"
          :class="{ highlighted: active === index }"
          @pointerdown.prevent="choose(model)"
        >
          <span>{{ model }}</span><Check v-if="modelValue === model" :size="13" />
        </li>
      </ul>
      <p v-if="!filtered.length">
        {{
          options.length ? '没有匹配项，可直接输入模型 ID。' : '尚无已获取的模型，可手动填写 ID。'
        }}
      </p>
      <small v-if="filtered.length">支持输入关键词搜索，也可手动指定模型 ID。</small>
    </div>
  </div>
</template>
