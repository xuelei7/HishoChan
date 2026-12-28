import { readonly, ref } from 'vue'
import type { Rule } from './scheduleTime'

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
  reminderRule?: Rule
  version?: number
  revision?: number | null
  task_id: number
  status: 'open' | 'done'
}

type Target = { task_id: number; version?: number; revision?: number | null }
export type Change =
  | { action: 'create'; fields: TaskFields; reminder?: Rule }
  | (Target & { action: 'update'; fields: Partial<TaskFields>; reminder?: Rule })
  | (Target & { action: 'complete' })
  | (Target & { action: 'reopen' })
  | (Target & { action: 'delete' })

export type Proposal =
  | { kind: 'proposal'; message: string; changes: Change[] }
  | { kind: 'question' | 'answer'; message: string }

export interface Draft {
  id: number
  changes: readonly Change[]
  message?: string
}

type Remote = Pick<typeof import('./api/client'), 'list' | 'prepare' | 'pendingId' | 'recover' | 'proposeText'>

export function useTasks(initial: readonly Task[], remote?: Remote) {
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

  const loading = ref(false)
  const saving = ref(false)
  const error = ref('')
  const loadError = ref('')
  const uncertain = ref(false)
  const conflict = ref(false)
  const restoring = ref(false)
  let readNumber = 0
  let days: string[] = []
  let retryWrite: (() => Promise<boolean>) | undefined
  let proposalBase: readonly Task[] = []
  const input = ref('')
  const reply = ref('')
  const thinking = ref(false)
  const needsReply = ref(false)
  const failed = ref(false)
  let request: AbortController | undefined
  let context: string | undefined

  function cancelRequest() {
    request?.abort()
    request = undefined
    thinking.value = false
  }

  function clearConversation() {
    cancelRequest()
    context = undefined
    input.value = reply.value = ''
    failed.value = needsReply.value = false
  }

  // 音声と文字で共通の返答処理。相づちに訂正が続く場合は全文を解析する。
  async function respond(today: string, presentedId: number | undefined,
    decide: (id: number, approved: boolean) => Promise<void>) {
    if (thinking.value || saving.value || uncertain.value) return
    const text = input.value.trim().replace(/[。！!]+$/, '').replace(/[、,\s]/g, '')
    const id = draft.value?.id
    if (presentedId !== undefined && presentedId !== id) return
    if (/^(はい|うん|確定|それでお願い(?:します)?|うんそれでお願い|この案で確定)$/.test(text)) {
      input.value = ''
      if (id && presentedId === id && !needsReply.value && !reply.value && !error.value)
        await decide(id, true)
      else if (!id && !needsReply.value) reply.value = '予定の内容を教えてください。'
    } else if (/^(いいえ|やめて|却下|取り消し|キャンセル)$/.test(text)) {
      input.value = ''
      if (id && presentedId === id) await decide(id, false)
      else if (!id) clearConversation()
    } else if (/^(もう一度|たぶん|もう一回)$/.test(text)) {
      input.value = ''
    } else {
      await ask(today)
    }
  }

  async function ask(today: string) {
    const text = input.value.trim()
    if (!remote || !text || thinking.value || saving.value || uncertain.value) return
    const id = draft.value?.id
    const controller = new AbortController()
    request = controller
    thinking.value = needsReply.value = true
    failed.value = false
    reply.value = ''
    try {
      const result = await remote.proposeText(text, context, draft.value?.changes, proposalBase, controller.signal)
      if (controller.signal.aborted || input.value.trim() !== text || id !== draft.value?.id) return
      if (result.kind === 'proposal') {
        if (!propose(result.changes, result.message)) return
        clearConversation()
      } else {
        reply.value = result.message
        input.value = ''
        needsReply.value = result.kind === 'question'
        context = needsReply.value ? JSON.stringify({ day: today, text, question: result.message }) : undefined
      }
    } catch (failure) {
      if (controller.signal.aborted) return
      failed.value = true
      reply.value = failure instanceof Error && 'status' in failure ? failure.message :
        'AIに接続できません。接続を確認してもう一度お試しください。'
    } finally {
      if (request === controller) cancelRequest()
    }
  }

  // 今日と選択日をまとめて置き換え、古い応答で保存後の一覧を巻き戻さない。
  async function load(dates = days) {
    if (!remote) return true
    days = [...new Set(dates)]
    const number = ++readNumber
    loading.value = true
    try {
      const lists = await Promise.all(days.map(remote.list))
      if (number !== readNumber) return false
      confirmed.value = lists.flat()
      loadError.value = ''
      return true
    } catch {
      if (number === readNumber) loadError.value = '予定を取得できません。接続を確認してください。'
      return false
    } finally {
      if (number === readNumber) loading.value = false
    }
  }

  async function restore() {
    if (!remote || restoring.value || saving.value || uncertain.value) return
    try {
      if (!remote.pendingId()) return
      restoring.value = true
      await remote.recover()
      error.value = ''
      await load()
    } catch {
      error.value = '前回の保存結果が不明です。最新の予定を確認してください。'
    } finally {
      restoring.value = false
    }
  }

  async function persist(changes: readonly Change[], draftId?: number, original?: Task) {
    if (!remote || restoring.value || saving.value || uncertain.value || loading.value || loadError.value) return false
    const base = draftId ? proposalBase : original ? [original] : confirmed.value
    let send: () => Promise<void>
    try {
      send = remote.prepare(changes, base)
    } catch {
      error.value = '未保存です。日付や時刻、対象の予定を確認してください。'
      return false
    }
    async function write(): Promise<boolean> {
      saving.value = true
      error.value = ''
      conflict.value = false
      try {
        await send()
        uncertain.value = false
        retryWrite = undefined
        if (draftId && draft.value?.id === draftId) {
          const fromText = !!draft.value.message
          draft.value = null
          clearConversation()
          if (fromText) reply.value = '確認した内容を保存しました。'
        }
        if (!await load()) loadError.value = '保存済みです。最新の予定を取得できません。'
        return true
      } catch (failure) {
        try {
          uncertain.value = !!remote?.pendingId()
        } catch {
          error.value = 'ブラウザのセッション領域が使えないため、保存を確認できません。'
          return false
        }
        if (uncertain.value) {
          retryWrite = write
          error.value = '保存結果を確認できません。同じ操作を再試行してください。'
        } else {
          retryWrite = undefined
          const status = (failure as { status?: number }).status
          conflict.value = status === 409 || status === 404
          error.value = '未保存です。' + (failure instanceof Error ? failure.message : '入力を確認してください。')
          if (conflict.value) await load()
        }
        return false
      } finally {
        saving.value = false
      }
    }
    return write()
  }

  async function retry() {
    if (!retryWrite || saving.value) return false
    return retryWrite()
  }

  // 訂正時も、確認対象の全件を新しい案として提示する。
  function propose(changes: readonly Change[], message?: string) {
    if (saving.value || uncertain.value) return
    if (!changes.length) throw new Error('変更がありません')
    const targets = new Set<number>()
    for (const change of changes) {
      if (change.action === 'create') continue
      const id = change.task_id
      if (!(remote && message && change.version) && !confirmed.value.some(task => task.task_id === id))
        throw new Error('対象の予定がありません')
      if (targets.has(id)) throw new Error('同じ予定に複数の変更があります')
      targets.add(id)
    }

    const snapshot = changes.map(change => {
      const copy = { ...change }
      if ('fields' in copy) copy.fields = { ...copy.fields }
      return copy
    })
    if (!draft.value) proposalBase = confirmed.value
    draft.value = { id: ++lastDraftId, changes: snapshot, message }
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
  function save(change: Change, original?: Task) {
    if (change.action !== 'create') {
      if (!confirmed.value.some(task => task.task_id === change.task_id)) return false
      if (draft.value?.changes.some(item => 'task_id' in item && item.task_id === change.task_id)) return false
    }
    if (remote) return persist([change], undefined, original)
    applyChanges([change])
    return true
  }

  function accept(id: number) {
    if (needsReply.value || input.value.trim()) return false
    if (!draft.value || draft.value.id !== id) return false
    if (remote) return persist(draft.value.changes, id)
    applyChanges(draft.value.changes)
    draft.value = null
    return true
  }

  function reject(id: number) {
    if (saving.value || uncertain.value) return false
    if (!draft.value || draft.value.id !== id) return false
    const fromText = !!draft.value.message
    draft.value = null
    clearConversation()
    if (fromText) reply.value = '案を取り消しました。予定は変更していません。'
    error.value = ''
    conflict.value = false
    return true
  }

  function reset() {
    confirmed.value = seed
    draft.value = null
  }

  return {
    confirmed: readonly(confirmed), draft: readonly(draft), propose, accept, reject, save, reset,
    load, persist, loading, saving, restoring, error, loadError, uncertain, conflict, retry, restore,
    input, reply, thinking, needsReply, failed, ask, respond, clearConversation, cancelRequest,
  }
}
