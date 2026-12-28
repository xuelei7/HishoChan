import { readonly, ref } from 'vue'

export interface TaskFields {
  title: string
  planned_on: string // 日本時間の YYYY-MM-DD
  start_time: string | null // HH:mm
  duration_min: number | null
  deadline_at: string | null
  icon?: 'paw' | 'code' | 'video' | 'laundry'
  notice_time?: string | null // 試作画面の表示用
}

export interface Task extends TaskFields {
  task_id: number
  status: 'open' | 'done'
}

export type Change =
  | { action: 'create'; fields: TaskFields }
  | { action: 'update'; task_id: number; fields: Partial<TaskFields> }
  | { action: 'complete'; task_id: number }
  | { action: 'reopen'; task_id: number }
  | { action: 'delete'; task_id: number }

export interface Draft {
  id: number
  changes: readonly Change[]
}

export function useTasks(initial: readonly Task[]) {
  if (initial.some(task => !Number.isSafeInteger(task.task_id) || task.task_id < 1)) {
    throw new Error('タスクIDには正の整数が必要です')
  }
  const ids = new Set(initial.map(task => task.task_id))
  if (ids.size !== initial.length) throw new Error('タスクIDが重複しています')

  const seed = initial.map(task => ({ ...task }))
  const confirmed = ref<Task[]>(seed)
  const draft = ref<Draft | null>(null)
  let lastTaskId = Math.max(0, ...ids)
  let lastDraftId = 0

  // 訂正時も、確認対象の全件を新しい案として提示する。
  function propose(changes: readonly Change[]) {
    if (!changes.length) throw new Error('変更がありません')
    const targets = new Set<number>()
    for (const change of changes) {
      if (change.action === 'create') continue
      const id = change.task_id
      if (!confirmed.value.some(task => task.task_id === id)) throw new Error('対象の予定がありません')
      if (targets.has(id)) throw new Error('同じ予定に複数の変更があります')
      targets.add(id)
    }

    const snapshot = changes.map(change => {
      const copy = { ...change }
      if ('fields' in copy) copy.fields = { ...copy.fields }
      return copy
    })
    draft.value = { id: ++lastDraftId, changes: snapshot }
    return lastDraftId
  }

  function applyChanges(changes: readonly Change[]) {
    const tasks = new Map(confirmed.value.map(task => [task.task_id, task]))
    for (const change of changes) {
      if (change.action === 'create') {
        const task_id = ++lastTaskId
        tasks.set(task_id, { ...change.fields, task_id, status: 'open' })
        continue
      }

      const task = tasks.get(change.task_id)!
      if (change.action === 'delete') {
        tasks.delete(task.task_id)
      } else if (change.action === 'complete' || change.action === 'reopen') {
        tasks.set(task.task_id, { ...task, status: change.action === 'complete' ? 'done' : 'open' })
      } else {
        const { task_id, status } = task
        tasks.set(task_id, { ...task, ...change.fields, task_id, status })
      }
    }
    confirmed.value = [...tasks.values()]
  }

  // 手動操作は明示された1件だけを反映し、会話で確認中の案を保つ。
  function save(change: Change) {
    if (change.action !== 'create') {
      if (!confirmed.value.some(task => task.task_id === change.task_id)) return false
      if (draft.value?.changes.some(item => 'task_id' in item && item.task_id === change.task_id)) return false
    }
    applyChanges([change])
    return true
  }

  function accept(id: number) {
    if (!draft.value || draft.value.id !== id) return false
    applyChanges(draft.value.changes)
    draft.value = null
    return true
  }

  function reject(id: number) {
    if (!draft.value || draft.value.id !== id) return false
    draft.value = null
    return true
  }

  function reset() {
    confirmed.value = seed
    draft.value = null
  }

  return { confirmed: readonly(confirmed), draft: readonly(draft), propose, accept, reject, save, reset }
}
