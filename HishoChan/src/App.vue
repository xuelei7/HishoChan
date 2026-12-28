<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useTasks, type Change, type Task } from './useWalk'
import * as api from './api/client'
import { demoTasks } from './demoTasks'
import { japanDateTime } from './taskRows'
import HomeView from './HomeView.vue'
import ScheduleView from './ScheduleView.vue'
import TaskEditor from './TaskEditor.vue'

const now = ref(japanDateTime(new Date()))
const today = computed(() => now.value.slice(0, 10))
const offline = location.protocol === 'file:'
const tasks = offline ? useTasks(demoTasks(today.value)) : useTasks([], api)
const { confirmed, draft, loading, saving, restoring, loadError, error, uncertain, conflict } = tasks
const selectedDay = ref(today.value)
const busy = computed(() => saving.value || loading.value || restoring.value || uncertain.value)
const emptyToday = computed(() => !confirmed.value.some(task => task.planned_on === today.value))
watch([today, selectedDay], () => tasks.load([today.value, selectedDay.value]), { immediate: true })
const editor = ref<{ day: string; task?: Task } | null>(null)
const message = ref('')
const manualEdits = ref(false)
const resetKey = ref(0)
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

function resume() {
  refreshTime()
  if (!document.hidden && !editor.value && !draft.value && !busy.value) tasks.load()
}

function refreshTime() {
  now.value = japanDateTime(new Date())
}
let timer: number
onMounted(() => {
  syncPage()
  tasks.restore()
  timer = window.setInterval(refreshTime, 10000)
  window.addEventListener('popstate', syncPage)
  document.addEventListener('visibilitychange', resume)
})
onUnmounted(() => {
  window.clearInterval(timer)
  window.clearTimeout(clearMessage)
  window.removeEventListener('popstate', syncPage)
  document.removeEventListener('visibilitychange', resume)
})

function edit(day: string, task?: Task) {
  message.value = ''
  error.value = ''
  conflict.value = false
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
  if (!task || !await tasks.save(change, editor.value?.task)) return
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

async function retry() {
  if (await tasks.retry()) {
    editor.value = null
    report('保存しました。')
  }
}

function reloadList() {
  // 競合後に一覧の取得も失敗した場合、再取得後も最新内容の確認を促す。
  if (!uncertain.value && !(editor.value && conflict.value)) {
    error.value = ''
    tasks.restore()
  }
  tasks.load()
}

async function addExamples() {
  if (!emptyToday.value || !window.confirm('今日の予定に朝と夕方の散歩、アプリ開発、オンライン面接の4件を保存しますか？')) return
  const changes = demoTasks(today.value).map(({ task_id, status, ...fields }) => ({ action: 'create' as const, fields }))
  if (await tasks.persist(changes)) report('練習用の予定を4件追加しました。')
}

function restart() {
  if (!offline) {
    reloadList()
    return
  }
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
    <button class="reset" :disabled="busy" @click="restart">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v6h6M4 11a8 8 0 1 1 1 6"/></svg>
      {{ offline ? '最初に戻す' : '最新に更新' }}
    </button>
  </header>
  <div v-if="!editor && (error || loadError)" class="sync-error" role="alert">
    {{ loadError || error }}
    <button v-if="uncertain" :disabled="saving" @click="retry">同じ操作を再試行</button>
    <button v-else-if="draft && conflict" @click="tasks.reject(draft.id); error = ''">案を取り消す</button>
    <button v-else :disabled="loading" @click="reloadList">一覧を再取得</button>
  </div>
  <div v-if="!editor && (saving || loading || restoring)" class="toast" role="status">
    {{ restoring ? '保存結果を確認しています…' : saving ? '保存中です…' : '予定を取得しています…' }}
  </div>
  <HomeView v-show="!scheduleOpen && !loadError" :inert="busy" :offline :key="resetKey" :tasks :today :time="now.slice(11)"
    :active="!scheduleOpen && !editor && !loadError && !uncertain"
    @edit="edit" @toggle="toggle" @reset="restart" @examples="addExamples" />
  <ScheduleView v-show="scheduleOpen && !loadError" :inert="saving || uncertain || restoring" v-model:day="selectedDay" :loading :key="'schedule-' + resetKey" :confirmed :draft :today
    :time="now.slice(11)" @edit="edit" @toggle="toggle" @home="navigate(false)" />
  <TaskEditor v-if="editor" v-bind="editor" :busy :uncertain :saving :load-error :error :conflict
    :latest="confirmed.find(task => task.task_id === editor?.task?.task_id)"
    @commit="commit" @close="editor = null; error = ''; conflict = false" @retry="retry" @refresh="reloadList"
    @rebase="editor.task = $event; conflict = false; error = ''" />
  <div role="status" class="toast" v-show="message && !busy">{{ message }}</div>
  <footer v-if="offline">練習用の予定です。ページを再読み込みすると元に戻ります。</footer>
  <footer v-else>ローカル版 · 確定した予定をこのPCに保存します。通知は表示のみです。</footer>
</template>
