<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Draft, Task } from './useWalk'
import { filterRows, shiftDate, taskRows, timeLabels, type Filter } from './taskRows'
import TaskList from './TaskList.vue'

const props = defineProps<{
  confirmed: readonly Task[]
  draft: Draft | null
  loading: boolean
  today: string
  time: string
}>()
defineEmits<{ edit: [day: string, task?: Task]; toggle: [task: Task]; home: [] }>()
const day = defineModel<string>('day', { required: true })
const filter = ref<Filter>('all')
const filters = { all: '全件', open: '未完了', done: '完了' }
const list = ref<HTMLElement>()
const agenda = computed(() => taskRows(props.confirmed, null, day.value))
const labels = computed(() => day.value === props.today
  ? timeLabels(agenda.value.rows, props.time) : new Map<number, 'いま' | '次'>())
const visible = computed(() => filterRows(agenda.value.rows, filter.value))
const timed = computed(() => visible.value.filter(row => row.task.start_time))
const untimed = computed(() => visible.value.filter(row => !row.task.start_time))
const locked = computed(() => props.draft?.changes.flatMap(change =>
  'task_id' in change ? [change.task_id] : []) ?? [])
const dayLabel = computed(() => new Intl.DateTimeFormat('ja-JP', {
  month: 'long', day: 'numeric', weekday: 'short', timeZone: 'Asia/Tokyo'
}).format(new Date(day.value + 'T00:00:00Z')))

function selectDay(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.value && input.validity.valid) day.value = input.value
  else input.value = day.value
}

watch([day, filter], () => { if (list.value) list.value.scrollTop = 0 })
</script>

<template>
  <main class="planner">
    <div class="planner-head">
      <h2 class="list-heading" tabindex="-1">{{ dayLabel }}の予定</h2>
      <button class="add" :disabled="loading" @click="$emit('edit', day)">＋ 用事を追加</button>
    </div>
    <div class="toolbar">
      <div class="dates">
        <button aria-label="前日" :disabled="day === '0001-01-01'" @click="day = shiftDate(day, -1)">‹</button>
        <input type="date" aria-label="表示する日付" :value="day" min="0001-01-01" max="9999-12-31" @change="selectDay" />
        <button aria-label="翌日" :disabled="day === '9999-12-31'" @click="day = shiftDate(day, 1)">›</button>
        <button class="today" @click="day = today">今日</button>
      </div>
      <div class="filters" role="group" aria-label="予定の絞り込み">
        <button v-for="(name, key) in filters" :key="key" :aria-pressed="filter === key"
          @click="filter = key">{{ name }} {{ filterRows(agenda.rows, key).length }}</button>
      </div>
    </div>
    <div v-if="draft" class="draft-info">
      ホームに未確定の案があります。ここには確定済みの予定を表示しています。
      <button @click="$emit('home')">案を確認</button>
    </div>
    <section :inert="loading" ref="list" class="day-list" aria-label="選択日の予定">
      <TaskList v-if="timed.length" :rows="timed" :labels :locked detailed
        @edit="$emit('edit', day, $event)" @toggle="$emit('toggle', $event)" />
      <template v-if="untimed.length">
        <h3 class="untimed">時刻未定</h3>
        <TaskList :rows="untimed" :labels :locked detailed
          @edit="$emit('edit', day, $event)" @toggle="$emit('toggle', $event)" />
      </template>
      <p class="empty" v-if="!loading && !visible.length">
        {{ agenda.count ? 'この条件に合う予定はありません。' : 'この日の予定はまだありません。' }}
      </p>
    </section>
  </main>
</template>
