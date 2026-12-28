<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useTasks, type Change, type Task } from './useWalk'
import { demoTasks } from './demoTasks'
import { japanDateTime } from './taskRows'
import HomeView from './HomeView.vue'
import ScheduleView from './ScheduleView.vue'
import TaskEditor from './TaskEditor.vue'

const now = ref(japanDateTime(new Date()))
const today = computed(() => now.value.slice(0, 10))
const tasks = useTasks(demoTasks(today.value))
const { confirmed, draft } = tasks
const editor = ref<{ day: string; task?: Task } | null>(null)
const message = ref('')
const manualEdits = ref(false)
const resetKey = ref(0)
const offline = location.protocol === 'file:'
const isSchedule = () => offline ? location.hash === '#schedule' : location.pathname === '/schedule'
const scheduleOpen = ref(isSchedule())
const pages = [
  { name: 'ホーム', url: offline ? '#home' : '/', schedule: false },
  { name: '予定', url: offline ? '#schedule' : '/schedule', schedule: true }
]

function syncPage() {
  scheduleOpen.value = isSchedule()
  message.value = ''
  document.title = scheduleOpen.value ? '秘書ちゃん｜予定' : '秘書ちゃん｜ホーム'
}

function navigate(schedule: boolean) {
  if (scheduleOpen.value === schedule) return
  history.pushState(null, '', pages[schedule ? 1 : 0].url)
  syncPage()
  window.scrollTo(0, 0)
}

function refreshTime() {
  now.value = japanDateTime(new Date())
}
let timer: number
onMounted(() => {
  syncPage()
  timer = window.setInterval(refreshTime, 10000)
  window.addEventListener('popstate', syncPage)
  document.addEventListener('visibilitychange', refreshTime)
})
onUnmounted(() => {
  window.clearInterval(timer)
  window.clearTimeout(clearMessage)
  window.removeEventListener('popstate', syncPage)
  document.removeEventListener('visibilitychange', refreshTime)
})

function edit(day: string, task?: Task) {
  message.value = ''
  editor.value = { day, task }
}

let clearMessage: number
function report(text: string) {
  message.value = text
  window.clearTimeout(clearMessage)
  clearMessage = window.setTimeout(() => { message.value = '' }, 4000)
}

async function commit(change: Change) {
  const task = change.action === 'create' ? change.fields :
    confirmed.value.find(item => item.task_id === change.task_id)
  if (!task || !tasks.save(change)) return
  manualEdits.value = true
  const title = change.action === 'update' ? change.fields.title ?? task.title : task.title
  const actions = { create: '追加しました', update: '更新しました', delete: '削除しました',
    complete: '完了にしました', reopen: '未完了に戻しました' }
  const destination = 'fields' in change && change.fields.planned_on !== editor.value?.day
    ? change.fields.planned_on : null
  const action = destination && change.action === 'update' ? '移動しました' : actions[change.action]
  report(`「${title}」を${destination ? destination + 'に' : ''}${action}`)
  editor.value = null
  await nextTick()
  if (document.activeElement === document.body) {
    const page = scheduleOpen.value ? '.planner' : '.home'
    document.querySelector<HTMLElement>(page + ' .list-heading')?.focus({ preventScroll: true })
  }
}

function toggle(task: Task) {
  commit({ action: task.status === 'done' ? 'reopen' : 'complete', task_id: task.task_id })
}

function restart() {
  if (manualEdits.value && !window.confirm('手動で変更した予定もすべて破棄し、練習用の予定に戻しますか？')) return
  tasks.reset()
  manualEdits.value = false
  message.value = ''
  resetKey.value++
}
</script>

<template>
  <header>
    <h1><svg viewBox="0 0 40 40" aria-hidden="true">
      <path fill="#188574" d="M19 30C8 31 3 24 3 13c12 0 18 6 16 17M20 23C18 10 25 5 37 5c0 12-5 18-17 18"/>
      <path d="M20 36Q17 22 29 14" stroke="#188574" stroke-width="3" fill="none"/>
    </svg>秘書ちゃん</h1>
    <nav aria-label="メインメニュー">
      <a v-for="page in pages" :key="page.name" :href="page.url"
        :aria-current="page.schedule === scheduleOpen ? 'page' : undefined"
        @click.prevent="navigate(page.schedule)">{{ page.name }}</a>
    </nav>
    <button class="reset" @click="restart">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v6h6M4 11a8 8 0 1 1 1 6"/></svg>
      最初に戻す
    </button>
  </header>
  <HomeView v-show="!scheduleOpen" :key="resetKey" :tasks :today :time="now.slice(11)"
    @edit="edit" @toggle="toggle" @reset="restart" />
  <ScheduleView v-show="scheduleOpen" :key="'schedule-' + resetKey" :confirmed :draft :today
    :time="now.slice(11)" @edit="edit" @toggle="toggle" @home="navigate(false)" />
  <TaskEditor v-if="editor" v-bind="editor" @commit="commit" @close="editor = null" />
  <div role="status" class="toast" v-show="message">{{ message }}</div>
  <footer>練習用の予定です。ページを再読み込みすると元に戻ります。</footer>
</template>
