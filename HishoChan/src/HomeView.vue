<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { useTasks, Change, Task } from './useWalk'
import { laundry, morningId } from './demoTasks'
import { displayTime, taskRows, timeLabels } from './taskRows'
import ConversationPanel from './ConversationPanel.vue'
import ScheduleBar from './ScheduleBar.vue'

const props = defineProps<{ tasks: ReturnType<typeof useTasks>; today: string; time: string; offline: boolean }>()
defineEmits<{ edit: [day: string, task?: Task]; toggle: [task: Task]; reset: []; examples: [] }>()
const { confirmed, draft, propose, accept, reject } = props.tasks
const { input, reply, needsReply, clearConversation } = props.tasks
onBeforeUnmount(props.tasks.cancelRequest)
watch(() => props.today, clearConversation)
const schedule = computed(() => taskRows(confirmed.value, draft.value, props.today))
const labels = computed(() => timeLabels(schedule.value.rows, props.time))
const morning = computed(() => {
  const target = draft.value?.changes.find(change => change.action === 'update')
  const id = target?.task_id ?? (props.offline ? morningId : result.value?.target)
  if (id) return schedule.value.rows.find(row => row.key === id)
  const walks = schedule.value.rows.filter(({task}) => task.title === 'きなこちゃんの散歩'
    && task.start_time === '08:00' && 'status' in task && task.status === 'open')
  return walks.length === 1 ? walks[0] : undefined
})
const canPropose = computed(() => {
  const task = morning.value?.task
  return task && 'status' in task && task.status === 'open' &&
    task.title === 'きなこちゃんの散歩' && task.start_time === '08:00'
})
const summary = computed(() => {
  const rows = schedule.value.rows
  if (!rows.length) return '今日の予定はまだありません。'
  const next = rows.find(row => typeof row.key === 'number' && labels.value.get(row.key) === '次')
  if (next) return `次は${displayTime(next.task.start_time)}から「${next.task.title}」です。`
  const open = rows.filter(row => 'status' in row.task && row.task.status === 'open')
  return open.length ? `今日はあと${open.length}件の予定が残っています。` : '今日の予定はすべて完了しました！'
})
const result = ref<{ target: number; status: 'accepted' | 'rejected'; withLaundry: boolean } | null>(null)
watch([confirmed, () => props.today], () => { result.value = null }, { flush: 'sync' })
const wash = computed(() => laundry(props.today))
const withLaundry = computed(() => draft.value?.changes.some(change => change.action === 'create')
  ?? result.value?.withLaundry ?? false)

function proposeWalk(time: string, includeLaundry: boolean) {
  if (!canPropose.value || typeof morning.value?.key !== 'number') return
  clearConversation()
  const changes: Change[] = [
    { action: 'update', task_id: morning.value.key, fields: { start_time: time } }
  ]
  if (includeLaundry) changes.push({ action: 'create', fields: wash.value })
  propose(changes)
}

async function decide(id: number, approved: boolean) {
  if (draft.value?.message) {
    if (approved) await accept(id)
    else reject(id)
    return
  }
  const target = morning.value?.key
  if (typeof target !== 'number') {
    reject(id)
    return
  }
  const addedLaundry = approved && withLaundry.value
  if (approved ? await accept(id) : reject(id)) {
    result.value = { target, status: approved ? 'accepted' : 'rejected', withLaundry: addedLaundry }
  }
}

function submit() {
  const text = input.value.trim().replace(/[。！!]+$/, '')
  const id = draft.value?.id
  if (id && /^(いいえ|やめて|却下|取り消し|キャンセル)$/.test(text)) {
    decide(id, false)
  } else if (/^(はい|うん|確定|それでお願い|この案で確定)$/.test(text)) {
    input.value = ''
    if (id && !needsReply.value && !reply.value) decide(id, true)
    else reply.value = '確定する内容を確認して、確定ボタンを押してください。'
  } else if (/^(もう一度|たぶん)$/.test(text)) {
    input.value = ''
  } else {
    props.tasks.ask(props.today)
  }
}
</script>

<template>
  <main class="home">
    <ConversationPanel :tasks :confirmed="displayTime(morning?.task.start_time ?? null)"
      :draft-id="draft?.id" :proposed="morning?.proposed?.start_time"
      :with-laundry :laundry-time="displayTime(wash.start_time)" :result="result?.status ?? null"
      :can-propose="!!canPropose" :summary :offline :empty="!schedule.count && !tasks.loading.value"
      @examples="$emit('examples')"
      @submit="submit" @propose="proposeWalk" @decide="decide" @reset="$emit('reset')" @add="$emit('edit', today)" />
    <ScheduleBar v-bind="schedule" :labels @edit="$emit('edit', today, $event)"
      @toggle="$emit('toggle', $event)" />
  </main>
</template>
