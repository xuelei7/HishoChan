import type { Change, Draft, Task, TaskFields } from './useWalk'

export interface TaskRow {
  key: number | string
  task: Task | TaskFields
  pending?: Change['action']
  proposed?: TaskFields
}

// 通知条件は送信用の案に残し、予定バー用のコピーだけに表示時刻を付ける。
function previewFields(fields: TaskFields, rule: Task['reminderRule']) {
  if (rule?.mode === 'absolute') fields.notice_time = japanDateTime(new Date(rule.notify_at)).slice(11)
  else if (rule && fields.start_time) {
    const start = Date.parse(fields.planned_on + 'T' + fields.start_time + '+09:00')
    const minutes = rule.mode === 'before' ? rule.lead_min : 0
    fields.notice_time = japanDateTime(new Date(start - minutes * 60000)).slice(11)
  }
  return fields
}

// 変更案は元の時刻の位置に重ね、追加案だけを新しい行にする。
export function taskRows(confirmed: readonly Task[], draft: Draft | null, day: string) {
  const rows: TaskRow[] = confirmed
    .filter(task => task.planned_on === day)
    .map(task => ({ key: task.task_id, task }))
  const count = rows.length

  if (draft) {
    draft.changes.forEach((change, index) => {
      if (change.action === 'create') {
        if (change.fields.planned_on === day) {
          rows.push({
            key: `draft-${draft.id}-${index}`, task: previewFields({ ...change.fields }, change.reminder), pending: 'create'
          })
        }
        return
      }
      const row = rows.find(row => row.key === change.task_id)
      if (!row) return
      row.pending = change.action
      if (change.action === 'update') {
        const rule = change.reminder ?? ('reminderRule' in row.task ? row.task.reminderRule : undefined)
        row.proposed = previewFields({ ...row.task, ...change.fields }, rule)
      }
    })
  }

  rows.sort((a, b) => {
    const byTime = (a.task.start_time ?? '24:00').localeCompare(b.task.start_time ?? '24:00')
    if (byTime) return byTime
    if (typeof a.key === 'string') return typeof b.key === 'string' ? 0 : 1
    return typeof b.key === 'string' ? -1 : a.key - b.key
  })
  return { rows, count }
}

export function displayTime(time: string | null) {
  return time === null ? '時刻未定' : time.replace(/^0/, '')
}

// 入力欄と予定表は日本時間、期限の保存値は UTC。
export function japanDateTime(date: Date) {
  return new Date(date.getTime() + 9 * 60 * 60 * 1000).toISOString().slice(0, 16)
}

export function shiftDate(day: string, offset: number) {
  const date = new Date(day + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + offset)
  return date.toISOString().slice(0, 10)
}

export type Filter = 'all' | 'open' | 'done'

export function filterRows(rows: TaskRow[], filter: Filter) {
  return rows.filter(({ task }) => filter === 'all' || ('status' in task && task.status === filter))
}

// 同時刻の予定や重なっている予定はすべて表示する。提案中は確定時刻を使う。
export function timeLabels(rows: TaskRow[], time: string) {
  const labels = new Map<number, 'いま' | '次'>()
  const minutes = (value: string) => Number(value.slice(0, 2)) * 60 + Number(value.slice(3))
  let next: string | null = null
  for (const { task } of rows) {
    if (!('task_id' in task) || task.status !== 'open' || !task.start_time) continue
    if (task.start_time > time) {
      next ??= task.start_time
      if (task.start_time === next) labels.set(task.task_id, '次')
    } else if (task.duration_min && minutes(time) < minutes(task.start_time) + task.duration_min) {
      labels.set(task.task_id, 'いま')
    }
  }
  return labels
}
