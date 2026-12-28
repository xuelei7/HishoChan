<script setup lang="ts">
import type { Task } from './useWalk'
import { displayTime, type TaskRow } from './taskRows'

defineProps<{
  rows: TaskRow[]
  labels: Map<number, 'いま' | '次'>
  locked?: number[]
  detailed?: boolean
}>()
defineEmits<{ edit: [task: Task]; toggle: [task: Task] }>()
const pendingLabels = {
  create: '追加・未確定', update: '未確定', complete: '完了予定・未確定', delete: '削除予定・未確定', reopen: '未完了に変更予定'
}
</script>

<template>
  <ol class="tasks">
    <li v-for="{ key, task, proposed, pending } in rows" :key="key"
      :class="{ pending, done: 'status' in task && task.status === 'done' }">
      <div class="icon" :class="task.icon ?? 'code'" aria-hidden="true">
        <svg v-if="task.icon === 'paw'" viewBox="0 0 24 24" fill="currentColor" stroke="none">
          <ellipse cx="4" cy="10" rx="2.1" ry="3" transform="rotate(-25 4 10)"/>
          <ellipse cx="9" cy="6" rx="2.1" ry="3"/>
          <ellipse cx="15" cy="6" rx="2.1" ry="3"/>
          <ellipse cx="20" cy="10" rx="2.1" ry="3" transform="rotate(25 20 10)"/>
          <path d="M5 18c0-2 4-8 7-8s7 6 7 8-2 4-5 3q-2-1-4 0c-3 1-5-1-5-3"/>
        </svg>
        <svg v-else-if="task.icon === 'code'" viewBox="0 0 24 24"><path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/></svg>
        <svg v-else-if="task.icon === 'video'" viewBox="0 0 24 24"><rect x="2" y="6" width="13" height="12" rx="3"/><path d="m15 10 7-4v12l-7-4"/></svg>
        <svg v-else-if="task.icon === 'laundry'" viewBox="0 0 24 24">
          <rect x="4" y="2" width="16" height="20" rx="3"/><circle cx="12" cy="13.5" r="5"/>
          <path d="M7 5h2m7 0h1M7 14q2-2 5 0t5 0"/>
        </svg>
        <svg v-else viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/></svg>
      </div>
      <div class="task-body">
        <div class="time">
          <template v-if="proposed && proposed.planned_on !== task.planned_on">{{ task.planned_on }} </template>
          {{ displayTime(task.start_time) }}
          <template v-if="proposed && proposed.planned_on !== task.planned_on"> → {{ proposed.planned_on }} {{ displayTime(proposed.start_time) }}</template>
          <template v-else-if="proposed && proposed.start_time !== task.start_time"> → {{ displayTime(proposed.start_time) }}</template>
          <small v-if="typeof key === 'number' && labels.has(key)" class="when">{{ labels.get(key) }}</small>
          <small v-if="pending">{{ pendingLabels[pending] }}</small>
          <small v-if="typeof key === 'number' && locked?.includes(key)">ホームで確認中</small>
          <small v-if="'status' in task && task.status === 'done'" class="finished">完了</small>
        </div>
        <h3>
          <button v-if="'task_id' in task && !pending && !locked?.includes(task.task_id)"
            class="edit-task" :aria-label="displayTime(task.start_time) + ' ' + task.title + ' を編集'"
            @click="$emit('edit', task)">{{ task.title }}
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m4 16 12-12a3 3 0 0 1 4 4L8 20l-5 1zM14 6l4 4"/></svg>
          </button>
          <template v-else>{{ task.title }}</template><template v-if="proposed && proposed.title !== task.title"> → {{ proposed.title }}</template>
        </h3>
        <div v-if="detailed && task.duration_min" class="duration">{{ task.duration_min }}分</div>
        <div v-if="(task.notice_time || proposed?.notice_time) && !('status' in task && task.status === 'done')" class="notice">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 10a7 7 0 0 1 14 0v4l2 3H3l2-3zM10 21h4"/></svg>
          <template v-if="task.notice_time && proposed?.notice_time && task.notice_time !== proposed.notice_time">
            {{ displayTime(task.notice_time) }} →
          </template>
          {{ displayTime(proposed?.notice_time ?? task.notice_time ?? null) }} にお知らせ
        </div>
      </div>
      <button v-if="'task_id' in task && !pending && !locked?.includes(task.task_id)"
        class="check-task" :aria-label="displayTime(task.start_time) + ' ' + task.title + (task.status === 'done' ? ' を未完了に戻す' : ' を完了にする')"
        :title="task.status === 'done' ? '未完了に戻す' : '完了にする'" @click="$emit('toggle', task)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 5 5L20 6"/></svg>
        <template v-if="detailed">{{ task.status === 'done' ? '未完了に戻す' : '完了にする' }}</template>
      </button>
    </li>
  </ol>
</template>
