export type Rule =
  | { mode: 'absolute'; notify_at: string }
  | { mode: 'start' }
  | { mode: 'before'; lead_min: number }

// 入力欄と予定表は日本時間、APIで受け渡す絶対日時はUTC。
export function japanDateTime(date: Date) {
  return new Date(date.getTime() + 9 * 60 * 60 * 1000).toISOString().slice(0, 16)
}

// 確定済みの予定と提案中のプレビューで同じ計算を使う。
export function noticeTime(fields: { planned_on: string; start_time: string | null }, rule: Rule) {
  if (rule.mode === 'absolute') return japanDateTime(new Date(rule.notify_at)).slice(11)
  if (rule.mode === 'start' || !fields.start_time) return fields.start_time
  const start = Date.parse(fields.planned_on + 'T' + fields.start_time + '+09:00')
  return japanDateTime(new Date(start - rule.lead_min * 60000)).slice(11)
}
