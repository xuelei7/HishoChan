<script setup lang="ts">
import TaskList from './TaskList.vue'
import type { Task } from './useWalk'
import type { TaskRow } from './taskRows'

defineProps<{ rows: TaskRow[]; count: number; labels: Map<number, 'いま' | '次'> }>()
defineEmits<{ edit: [task?: Task]; toggle: [task: Task] }>()
</script>

<template>
  <section class="schedule" aria-label="予定表">
    <div class="heading">
      <h2 class="list-heading" tabindex="-1">今日の予定</h2>
      <span>確定 {{ count }}件</span>
      <button class="add" aria-label="今日の予定を追加" @click="$emit('edit')">＋ 追加</button>
    </div>
    <TaskList :rows="rows" :labels @edit="$emit('edit', $event)" @toggle="$emit('toggle', $event)" />
    <p v-if="!rows.length" class="empty">今日の予定はまだありません。</p>
  </section>
</template>
