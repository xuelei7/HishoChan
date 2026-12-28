<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { useTasks, Change, Task } from './useWalk'
import { laundry, morningId } from './demoTasks'
import { displayTime, taskRows, timeLabels } from './taskRows'
import ConversationPanel from './ConversationPanel.vue'
import ScheduleBar from './ScheduleBar.vue'

const props = defineProps<{ tasks: ReturnType<typeof useTasks>; today: string; time: string }>()
defineEmits<{ edit: [day: string, task?: Task]; toggle: [task: Task]; reset: [] }>()
const { confirmed, draft, propose, accept, reject } = props.tasks
const schedule = computed(() => taskRows(confirmed.value, draft.value, props.today))
const labels = computed(() => timeLabels(schedule.value.rows, props.time))
const morning = computed(() => schedule.value.rows.find(row => row.key === morningId))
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
const result = ref<{ status: 'accepted' | 'rejected'; withLaundry: boolean } | null>(null)
watch([confirmed, () => props.today], () => { result.value = null }, { flush: 'sync' })
const wash = computed(() => laundry(props.today))
const withLaundry = computed(() => draft.value?.changes.some(change => change.action === 'create')
  ?? result.value?.withLaundry ?? false)

function proposeWalk(time: string, includeLaundry: boolean) {
  if (!canPropose.value) return
  const changes: Change[] = [
    { action: 'update', task_id: morningId, fields: { start_time: time } }
  ]
  if (includeLaundry) changes.push({ action: 'create', fields: wash.value })
  propose(changes)
}

function decide(id: number, approved: boolean) {
  if (!morning.value) {
    reject(id)
    return
  }
  const addedLaundry = approved && withLaundry.value
  if (approved ? accept(id) : reject(id)) {
    result.value = { status: approved ? 'accepted' : 'rejected', withLaundry: addedLaundry }
  }
}
</script>

<template>
  <main class="home">
    <ConversationPanel :confirmed="displayTime(morning?.task.start_time ?? null)"
      :draft-id="draft?.id" :proposed="morning?.proposed?.start_time"
      :with-laundry :laundry-time="displayTime(wash.start_time)" :result="result?.status ?? null"
      :can-propose="!!canPropose" :summary
      @propose="proposeWalk" @decide="decide" @reset="$emit('reset')" @add="$emit('edit', today)" />
    <ScheduleBar v-bind="schedule" :labels @edit="$emit('edit', today, $event)"
      @toggle="$emit('toggle', $event)" />
  </main>
</template>
