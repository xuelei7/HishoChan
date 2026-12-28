<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import type { Task, Change, TaskFields } from './useWalk'
import { displayTime, japanDateTime } from './taskRows'

const props = defineProps<{
  day: string; task?: Task; latest?: Task
  busy: boolean; saving: boolean; error: string; loadError: string; uncertain: boolean; conflict: boolean
}>()
const emit = defineEmits<{
  close: []; commit: [change: Change]; retry: []; refresh: []; rebase: [task: Task]
}>()
const dialog = ref<HTMLDialogElement>()
const confirmation = ref<'delete' | 'discard' | null>(null)
const initial = {
  title: props.task?.title ?? '',
  date: props.day,
  start: props.task?.start_time ?? '',
  duration: props.task?.duration_min ?? '',
  deadline: props.task?.deadline_at ? japanDateTime(new Date(props.task.deadline_at)) : '',
  notice: props.task?.notice_time ?? ''
}
const form = reactive({ ...initial })
const changed = computed(() => JSON.stringify(form) !== JSON.stringify(initial))
const invalidTitle = computed(() => form.title.length > 0 && !form.title.trim())

onMounted(() => dialog.value?.showModal())
onBeforeUnmount(() => dialog.value?.close())

async function confirmAction(type: 'delete' | 'discard' | null) {
  confirmation.value = type
  await nextTick()
  dialog.value?.querySelector<HTMLElement>(type ? '.secondary' : 'input')?.focus()
}

function cancel() {
  if (props.busy) return
  if (confirmation.value) confirmAction(null)
  else if (changed.value) confirmAction('discard')
  else emit('close')
}

function save() {
  if (props.busy || props.loadError || props.conflict || !form.title.trim()) return
  const fields: TaskFields = {
    title: form.title.trim(), planned_on: form.date, start_time: form.start || null,
    duration_min: form.duration === '' ? null : Number(form.duration),
    deadline_at: form.deadline ? new Date(form.deadline + '+09:00').toISOString() : null,
    notice_time: form.notice || null
  }
  emit('commit', props.task ? { action: 'update', task_id: props.task.task_id, fields }
    : { action: 'create', fields })
}
</script>

<template>
  <dialog ref="dialog" aria-labelledby="editor-heading" @cancel.prevent="cancel">
    <div v-if="error || loadError" class="sync-error" role="alert">
      {{ loadError || error }}
      <button v-if="uncertain" :disabled="saving" @click="$emit('retry')">同じ操作を再試行</button>
      <button v-else-if="loadError" :disabled="busy" @click="$emit('refresh')">一覧を再取得</button>
      <template v-else-if="conflict && latest">
        <p>最新の予定　{{ latest.planned_on }} {{ displayTime(latest.start_time) }}　{{ latest.title }}
          （{{ latest.status === 'done' ? '完了' : '未完了' }}）</p>
        <p>所要時間 {{ latest.duration_min ?? '未定' }}{{ latest.duration_min ? '分' : '' }}　
          通知 {{ latest.notice_time ?? 'なし' }}　
          期限 {{ latest.deadline_at ? japanDateTime(new Date(latest.deadline_at)).replace('T', ' ') : 'なし' }}</p>
        <button @click="$emit('rebase', latest)">最新の内容を確認し、入力を使う</button>
      </template>
      <p v-else-if="conflict">対象の予定が一覧にありません。削除または別の日に移動された可能性があります。</p>
    </div>
    <p v-else-if="busy" role="status">{{ saving ? '保存中です…' : '予定を取得しています…' }}</p>
    <div :inert="busy">
    <template v-if="confirmation">
      <h2 id="editor-heading">{{ confirmation === 'delete' ? 'この予定を削除しますか？' : '入力した内容を破棄しますか？' }}</h2>
      <p v-if="confirmation === 'delete' && task">{{ task.planned_on }}　{{ displayTime(task.start_time) }}<br>
        <strong>{{ task.title }}</strong>
      </p>
      <p v-else>保存していない変更は失われます。</p>
      <div class="dialog-actions">
        <button class="secondary" @click="confirmAction(null)">編集に戻る</button>
        <button v-if="confirmation === 'delete' && task" class="danger"
          :disabled="conflict || !!loadError" @click="$emit('commit', { action: 'delete', task_id: task.task_id })">削除する</button>
        <button v-else class="danger" @click="$emit('close')">破棄する</button>
      </div>
    </template>
    <form v-else @submit.prevent="save">
      <h2 id="editor-heading">{{ task ? '予定の詳細・編集' : '用事を追加' }}</h2>
      <label class="wide">件名
        <input autofocus required v-model="form.title" placeholder="例：食材の買い出し" :aria-invalid="invalidTitle" />
      </label>
      <span v-if="invalidTitle" class="wide error" role="alert">空白以外の文字を入力してください。</span>
      <label>日付<input v-model="form.date" required type="date" min="0001-01-01" max="9999-12-31" /></label>
      <label>開始時刻<input v-model="form.start" type="time" /></label>
      <label>所要時間（分）<input v-model="form.duration" type="number" min="1" step="1" placeholder="未定" /></label>
      <label>通知時刻<input v-model="form.notice" type="time" /></label>
      <label class="wide">期限<input v-model="form.deadline" type="datetime-local" min="0001-01-01T00:00" max="9999-12-31T23:59" /></label>
      <p class="wide hint">時刻は日本時間です。開始時刻が空欄の用事は「時刻未定」に表示します。通知は表示のみです。</p>
      <div class="wide dialog-actions">
        <button v-if="task" type="button" class="remove" @click="confirmAction('delete')">削除</button>
        <button type="button" class="secondary" @click="cancel">キャンセル</button>
        <button type="submit" :disabled="invalidTitle || conflict || !!loadError">保存</button>
      </div>
    </form>
    </div>
  </dialog>
</template>
