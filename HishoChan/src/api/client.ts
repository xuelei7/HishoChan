import type { Task, Change, Proposal } from '../useWalk'
import { noticeTime, type Rule } from '../scheduleTime.ts'

interface ApiTask {
  task_id: number
  version: number
  status: Task['status']
  fields: Pick<Task, 'title' | 'planned_on' | 'start_time' | 'duration_min' | 'deadline_at'>
  reminder: null | {
    revision: number
    state: 'off' | 'ready' | 'pending' | 'error'
    resume_on_reopen: boolean
    rule: Rule
  }
}

const icons: Record<string, Task['icon']> = {
  'きなこちゃんの散歩': 'paw', 'アプリ開発': 'code', 'オンライン面接': 'video', '洗濯': 'laundry'
}
const pendingKey = 'hishochan.pending'
const utc = (value: string) => new Date(value).toISOString().replace(/\.000Z$/, 'Z')

export function decodeTask(item: ApiTask): Task {
  const { task_id, version, status, fields, reminder } = item
  if (!Number.isSafeInteger(task_id) || task_id < 1 || !Number.isInteger(version) || version < 1 ||
      !['open', 'done'].includes(status) || typeof fields.title !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}$/.test(fields.planned_on) ||
      (fields.start_time !== null && !/^\d\d:\d\d$/.test(fields.start_time)) ||
      (reminder !== null && !Number.isInteger(reminder.revision))) {
    throw new Error('予定データを確認できません。')
  }
  return {
    ...fields, task_id, version, status, revision: reminder?.revision ?? null,
    reminderRule: reminder && reminder.state !== 'off' ? reminder.rule : undefined,
    notice_time: reminder && (reminder.state !== 'off' || reminder.resume_on_reopen)
      ? noticeTime(fields, reminder.rule) : null,
    icon: Object.hasOwn(icons, fields.title) ? icons[fields.title] : undefined,
  }
}

export function encodeChange(change: Change, tasks: readonly Task[]) {
  const task = change.action === 'create' ? undefined : tasks.find(t => t.task_id === change.task_id)
  // 別の日の提案にもAPIが照合した版を使い、表示中の予定で上書きしない。
  const source = 'version' in change ? change : task
  if (change.action !== 'create' && !source?.version) throw new Error('最新の予定を取得してください。')
  const target = source ? { task_id: source.task_id, version: source.version, revision: source.revision } : {}
  const entry = { action: change.action, ...target }
  if (!('fields' in change)) return entry
  const { icon, notice_time, ...fields } = change.fields
  if (fields.deadline_at) fields.deadline_at = utc(fields.deadline_at)
  const day = fields.planned_on ?? task?.planned_on
  const changed = notice_time !== undefined &&
    (notice_time !== (task?.notice_time ?? null) || (notice_time && task?.planned_on !== day))
  const reminder = change.reminder ?? (!changed ? undefined : notice_time
    ? { mode: 'absolute', notify_at: utc(day + 'T' + notice_time + '+09:00') } : null)
  if (!Object.keys(fields).length) return { ...entry, reminder }
  return { ...entry, fields, reminder }
}

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT'
  body?: string
  signal?: AbortSignal
}

async function request(path: string, options: RequestOptions = {}) {
  const { method = 'GET', body, signal } = options
  const token = document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.slice('csrftoken='.length)
  const response = await fetch('/api/v1/' + path, {
    method, body, cache: 'no-store',
    headers: body ? { 'Content-Type': 'application/json', 'X-CSRFToken': token ?? '' } : {},
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(60000)]) : AbortSignal.timeout(10000),
  })
  if (response.status === 204) return
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(data?.message || '通信に失敗しました。', response.status)
  }
  return data
}

export async function getSettings(): Promise<{ muted: boolean; focus_mode: boolean }> {
  const data = await request('settings/')
  if (typeof data?.muted !== 'boolean' || typeof data.focus_mode !== 'boolean') throw new Error()
  return data
}

export async function saveMuted(muted: boolean) {
  const { focus_mode } = await getSettings()
  await request('settings/', { method: 'PUT', body: JSON.stringify({ muted, focus_mode }) })
}

export async function proposeText(text: string, context: string | undefined, draft: readonly Change[] | undefined,
  base: readonly Task[], signal: AbortSignal): Promise<Proposal> {
  const body = JSON.stringify({ text, context, draft: draft?.map(change => encodeChange(change, base)) })
  const data = await request('proposals/', { method: 'POST', body, signal })
  if (typeof data?.message !== 'string' || !data.message.trim()) throw new Error()
  if (data.kind === 'question' || data.kind === 'answer') return { kind: data.kind, message: data.message }
  if (data.kind !== 'proposal' || !Array.isArray(data.changes) || !data.changes.length) throw new Error()
  const changes = data.changes.map((change: Change) => {
    if (!['create', 'update', 'complete', 'delete'].includes(change.action)) throw new Error()
    if (change.action !== 'create' && (!('version' in change) || !Number.isSafeInteger(change.version)
      || !Number.isSafeInteger(change.task_id))) throw new Error()
    if (change.action === 'create' && (!change.fields?.title || !change.fields.planned_on)) throw new Error()
    if (change.action === 'update' && !change.fields) return { ...change, fields: {} }
    return change
  })
  return { kind: 'proposal', changes, message: data.message }
}

export async function list(day: string): Promise<Task[]> {
  const data = await request('tasks/?date=' + encodeURIComponent(day))
  if (!Array.isArray(data)) throw new Error('一覧を取得できません。')
  return data.map(decodeTask)
}

export function pendingId() {
  return sessionStorage.getItem(pendingKey)
}

function verifyReceipt(id: string, data: { operation_id: string; results: unknown[] }, count?: number) {
  if (data?.operation_id !== id || !Array.isArray(data.results) || !data.results.length ||
    (count !== undefined && data.results.length !== count) ||
    !data.results.every(item => item && typeof item === 'object' && 'task_id' in item &&
      Number.isSafeInteger(item.task_id) && 'version' in item && Number.isInteger(item.version))) {
    throw new Error('保存結果を確認できません。')
  }
  if (pendingId() === id) sessionStorage.removeItem(pendingKey)
}

// 再読み込み後は操作IDだけが残る。変更内容を復元・再送しない。
export async function recover() {
  const id = pendingId()
  if (id) verifyReceipt(id, await request('operations/' + encodeURIComponent(id) + '/'))
}

export function prepare(changes: readonly Change[], tasks: readonly Task[]) {
  const operation_id = crypto.randomUUID()
  const body = JSON.stringify({ operation_id, confirmed: true, changes: changes.map(c => encodeChange(c, tasks)) })
  async function send() {
    try {
      verifyReceipt(operation_id, await request('task-changes/', { method: 'POST', body }), changes.length)
    } catch (error) {
      if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
        sessionStorage.removeItem(pendingKey)
      }
      throw error
    }
  }
  return async () => {
    sessionStorage.setItem(pendingKey, operation_id)
    try {
      await send()
    } catch (error) {
      if (pendingId() !== operation_id) throw error
      try {
        await recover()
      } catch (lookupError) {
        if (!(lookupError instanceof ApiError) || lookupError.status !== 404) throw lookupError
        await send()
      }
    }
  }
}
