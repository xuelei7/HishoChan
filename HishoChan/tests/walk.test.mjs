import { test } from 'node:test'
import assert from 'node:assert/strict'
import { useTasks } from '../src/useWalk.ts'
import { demoTasks, laundry, morningId } from '../src/demoTasks.ts'
import { displayTime, taskRows, timeLabels, filterRows, shiftDate, japanDateTime } from '../src/taskRows.ts'

const day = '2026-12-28'
const tomorrow = '2026-12-29'
const initial = demoTasks(day)
const moveWalk = start_time => ({ action: 'update', task_id: morningId, fields: { start_time } })
const addLaundry = () => ({ action: 'create', fields: laundry(day) })
const schedule = (tasks, date = day) => taskRows(tasks.confirmed.value, tasks.draft.value, date)

test('提案だけでは予定も件数も変えず、却下したら案だけを消す', () => {
  const tasks = useTasks(initial)
  const id = tasks.propose([moveWalk('08:30'), addLaundry()])
  const { rows, count } = schedule(tasks)
  assert.equal(count, 4)
  assert.equal(rows.length, 5)
  assert.equal(rows[0].task.start_time, '08:00')
  assert.equal(rows[0].proposed.start_time, '08:30')
  assert.equal(rows[1].pending, 'create')
  assert.equal(rows[1].task.title, '洗濯')
  assert.deepEqual(tasks.confirmed.value, initial)
  assert.equal(tasks.reject(id), true)
  assert.equal(tasks.draft.value, null)
  assert.deepEqual(tasks.confirmed.value, initial)
  assert.equal(tasks.accept(id), false)
  assert.equal(schedule(tasks).rows.length, 4)
})

test('却下後に再提案し、同名の朝の散歩だけを確定する', () => {
  const tasks = useTasks(initial)
  tasks.reject(tasks.propose([moveWalk('08:30')]))
  const id = tasks.propose([moveWalk('08:30')])
  assert.equal(tasks.accept(id), true)
  assert.equal(tasks.accept(id), false)
  const walks = tasks.confirmed.value.filter(task => task.title === 'きなこちゃんの散歩')
  assert.deepEqual(walks.map(task => [task.task_id, task.start_time]), [[101, '08:30'], [103, '17:00']])
  assert.equal(schedule(tasks).rows[2].task.notice_time, '12:45')
})

test('複数件を訂正すると古い返答を受け付けず、最新案だけを一度反映する', () => {
  const tasks = useTasks(initial)
  const old = tasks.propose([moveWalk('08:30'), addLaundry()])
  const latest = tasks.propose([moveWalk('08:45'), addLaundry()])
  assert.equal(tasks.accept(old), false)
  assert.equal(tasks.reject(old), false)
  assert.equal(tasks.draft.value.id, latest)
  assert.deepEqual(tasks.confirmed.value, initial)
  assert.equal(tasks.accept(latest), true)
  assert.equal(tasks.accept(latest), false)
  assert.equal(tasks.draft.value, null)
  const { rows, count } = schedule(tasks)
  assert.equal(count, 5)
  assert.equal(new Set(rows.map(row => row.task.task_id)).size, 5)
  assert.deepEqual(rows.map(row => row.task.start_time), ['08:45', '09:30', '10:00', '13:00', '17:00'])
  assert.ok(rows.every(row => !row.pending))
})

test('2件の変更のうち片方だけを訂正し、時刻、所要時間、期限、件名を反映する', () => {
  const tasks = useTasks(initial)
  const fields = { title: '夕方の散歩', duration_min: 20, deadline_at: '2026-12-28T09:00:00Z' }
  const evening = { action: 'update', task_id: 103, fields }
  tasks.propose([moveWalk('08:30'), evening])
  const latest = tasks.propose([moveWalk('09:00'), evening])
  fields.duration_min = 99
  tasks.accept(latest)
  const { rows } = schedule(tasks)
  assert.equal(rows[0].task.start_time, '09:00')
  assert.equal(rows[3].task.title, '夕方の散歩')
  assert.equal(rows[3].task.duration_min, 20)
  assert.equal(rows[3].task.deadline_at, '2026-12-28T09:00:00Z')
  assert.equal(rows[3].task.start_time, '17:00')
})

test('完了・削除は承認時だけ対象IDに反映し、リセットで初期状態に戻せる', () => {
  const tasks = useTasks(initial)
  const id = tasks.propose([{ action: 'complete', task_id: 101 }, { action: 'delete', task_id: 102 }])
  assert.equal(schedule(tasks).count, 4)
  assert.deepEqual(tasks.confirmed.value, initial)
  tasks.accept(id)
  const { rows, count } = schedule(tasks)
  assert.equal(count, 3)
  assert.deepEqual(rows.map(row => [row.task.task_id, row.task.status]), [[101, 'done'], [104, 'open'], [103, 'open']])
  const pending = tasks.propose([addLaundry()])
  tasks.reset()
  assert.equal(tasks.draft.value, null)
  assert.deepEqual(tasks.confirmed.value, initial)
  tasks.propose([moveWalk('08:30')])
  assert.equal(tasks.accept(pending), false)
})

test('日付で絞り、同時刻はID順、時刻未定は最後に表示する。入力順は変えない', () => {
  const input = [
    { ...initial[0], task_id: 20, start_time: null },
    { ...initial[0], task_id: 10 },
    { ...initial[0], task_id: 2 },
    { ...initial[0], task_id: 30, planned_on: tomorrow }
  ]
  const tasks = useTasks(input)
  const id = tasks.propose([
    { action: 'update', task_id: 10, fields: { planned_on: tomorrow } },
    { action: 'create', fields: laundry(tomorrow) }
  ])
  assert.deepEqual(schedule(tasks).rows.map(row => row.task.task_id), [2, 10, 20])
  assert.equal(schedule(tasks).rows[1].proposed.planned_on, tomorrow)
  assert.deepEqual(tasks.confirmed.value, input)
  assert.equal(schedule(tasks, tomorrow).count, 1)
  tasks.accept(id)
  assert.equal(schedule(tasks).count, 2)
  assert.equal(schedule(tasks, tomorrow).count, 3)
  assert.equal(displayTime(null), '時刻未定')
  assert.equal(displayTime('00:00'), '0:00')
})

test('同名・同時刻の追加案も別々に表示し、承認後は固有のIDで操作できる', () => {
  const tasks = useTasks([])
  const id = tasks.propose([addLaundry(), addLaundry()])
  const { rows, count } = schedule(tasks)
  assert.equal(count, 0)
  assert.notEqual(rows[0].key, rows[1].key)
  tasks.accept(id)
  const [first, second] = tasks.confirmed.value
  assert.notEqual(first.task_id, second.task_id)
  tasks.accept(tasks.propose([{ action: 'complete', task_id: second.task_id }]))
  assert.deepEqual(tasks.confirmed.value.map(task => task.status), ['open', 'done'])
})

test('不正なIDや重複対象があれば全件を取り込まず、直前の案を維持する', () => {
  assert.throws(() => useTasks([{ ...initial[0], task_id: 0 }]), /正の整数/)
  assert.throws(() => useTasks([initial[0], initial[0]]), /重複/)
  const tasks = useTasks(initial)
  const id = tasks.propose([moveWalk('08:30')])
  assert.throws(() => tasks.propose([]), /変更がありません/)
  assert.throws(() => tasks.propose([addLaundry(), { action: 'delete', task_id: 999 }]), /対象/)
  assert.throws(() => tasks.propose([moveWalk('09:00'), moveWalk('09:30')]), /同じ予定/)
  assert.equal(tasks.draft.value.id, id)
  assert.deepEqual(tasks.confirmed.value, initial)
})

test('手動の追加・編集・完了・未完了への復帰・削除をIDで扱う', () => {
  const tasks = useTasks(initial)
  tasks.save({ action: 'create', fields: { ...laundry(day), start_time: null } })
  const added = schedule(tasks).rows.at(-1).task
  assert.equal(added.start_time, null)
  const task_id = added.task_id
  tasks.save({ action: 'update', task_id, fields: { start_time: '09:00' } })
  assert.equal(schedule(tasks).rows[1].key, task_id)
  assert.equal(schedule(tasks).count, 5)
  tasks.save({ action: 'complete', task_id })
  assert.equal(filterRows(schedule(tasks).rows, 'done')[0].key, task_id)
  assert.equal(filterRows(schedule(tasks).rows, 'open').length, 4)
  tasks.save({ action: 'reopen', task_id })
  assert.equal(filterRows(schedule(tasks).rows, 'open').length, 5)
  tasks.save({ action: 'update', task_id, fields: { planned_on: tomorrow } })
  assert.equal(schedule(tasks).count, 4)
  assert.equal(schedule(tasks, tomorrow).rows[0].key, task_id)
  tasks.save({ action: 'delete', task_id })
  assert.equal(tasks.save({ action: 'delete', task_id }), false)
  assert.deepEqual(tasks.confirmed.value, initial)
})

test('手動保存は会話の変更案から独立し、確認中の対象との競合を防ぐ', () => {
  const tasks = useTasks(initial)
  const id = tasks.propose([moveWalk('08:30'), addLaundry()])
  assert.equal(tasks.save({ action: 'delete', task_id: morningId }), false)
  assert.equal(tasks.save(moveWalk('10:15')), false)
  assert.equal(tasks.save({ action: 'complete', task_id: 103 }), true)
  assert.equal(tasks.draft.value.id, id)
  assert.equal(schedule(tasks).count, 4)
  assert.equal(schedule(tasks).rows[0].task.start_time, '08:00')
  tasks.accept(id)
  assert.equal(schedule(tasks).rows[0].task.start_time, '08:30')
  assert.equal(schedule(tasks).rows.at(-1).task.status, 'done')
  assert.equal(schedule(tasks).count, 5)
})

test('いま・次は確定時刻で算出し、所要時間不明・完了・未確定の追加を除外する', () => {
  const tasks = useTasks(initial)
  tasks.propose([moveWalk('08:30'), addLaundry()])
  const labels = time => [...timeLabels(schedule(tasks).rows, time)]
  assert.deepEqual(labels('08:00'), [[101, 'いま'], [102, '次']])
  assert.deepEqual(labels('08:30'), [[102, '次']])
  tasks.save({ action: 'update', task_id: 102, fields: { start_time: '08:10' } })
  assert.deepEqual(labels('08:15'), [[101, 'いま'], [102, 'いま'], [104, '次']])
  tasks.save({ action: 'update', task_id: 102, fields: { duration_min: null } })
  tasks.save({ action: 'complete', task_id: 104 })
  assert.deepEqual(labels('08:15'), [[101, 'いま'], [103, '次']])
  assert.deepEqual(labels('17:30'), [])
})

test('日付は日本時間で切り替え、月末・年始をまたいで前後に移動できる', () => {
  assert.equal(japanDateTime(new Date('2026-12-31T15:00:00Z')), '2027-01-01T00:00')
  assert.equal(shiftDate('2027-01-01', -1), '2026-12-31')
  assert.equal(shiftDate('2028-02-28', 1), '2028-02-29')
})

const stored = { ...initial[0], version: 1, revision: null }
const updated = { ...stored, version: 2, start_time: '08:30' }

test('APIへの送信は承認時だけ。送信中と確定後の二重操作でも予定を維持する', async () => {
  const pending = Promise.withResolvers()
  const requests = []
  const tasks = useTasks([stored], {
    list: async () => requests.length ? [updated] : [stored],
    prepare(changes) {
      requests.push(changes)
      return () => pending.promise
    }
  })
  await tasks.load([day])
  tasks.reject(tasks.propose([moveWalk('08:45')]))
  assert.equal(requests.length, 0)
  const id = tasks.propose([moveWalk('08:30')])
  const saving = tasks.accept(id)
  assert.equal(await tasks.accept(id), false)
  assert.equal(tasks.reject(id), false)
  assert.equal(tasks.draft.value.id, id)
  assert.deepEqual(tasks.confirmed.value, [stored])
  pending.resolve()
  assert.equal(await saving, true)
  assert.equal(await tasks.accept(id), false)
  assert.equal(tasks.draft.value, null)
  assert.deepEqual(tasks.confirmed.value, [updated])
  assert.deepEqual(requests, [[moveWalk('08:30')]])
})

test('日付の重複を除き、遅れて届いた古い一覧を適用しない', async () => {
  const pending = Promise.withResolvers()
  const dates = []
  const tasks = useTasks([], {
    list(date) {
      dates.push(date)
      return dates.length === 1 ? pending.promise : date === day ? [updated] : []
    }
  })
  const previous = tasks.load([day, day])
  await tasks.load([day, tomorrow])
  pending.resolve([stored])
  assert.equal(await previous, false)
  assert.deepEqual(dates, [day, day, tomorrow])
  assert.deepEqual(tasks.confirmed.value, [updated])
})

test('競合時に最新一覧を読み直しても提案元の版と未保存の案を保持する', async () => {
  const versions = []
  const tasks = useTasks([stored], {
    list: async () => [updated],
    prepare(_, base) {
      versions.push(base[0].version)
      return async () => { throw Object.assign(new Error('競合'), { status: 409 }) }
    },
    pendingId: () => null
  })
  const id = tasks.propose([moveWalk('08:45')])
  await tasks.load([day])
  assert.equal(await tasks.accept(id), false)
  assert.deepEqual(versions, [1])
  assert.equal(tasks.conflict.value, true)
  assert.equal(tasks.draft.value.id, id)
  tasks.reject(id)
  assert.deepEqual(tasks.confirmed.value, [updated])
})

test('通信断の間は新しい操作を止め、同じ要求で再試行する', async () => {
  let attempts = 0
  let prepared = 0
  const tasks = useTasks([], {
    list: async () => attempts > 1 ? [updated] : [stored],
    prepare() {
      prepared++
      return async () => { if (++attempts === 1) throw new Error() }
    },
    pendingId: () => 'pending'
  })
  await tasks.load([day])
  const id = tasks.propose([moveWalk('08:30')])
  assert.equal(await tasks.accept(id), false)
  assert.equal(tasks.uncertain.value, true)
  assert.equal(await tasks.save(addLaundry()), false)
  assert.equal(tasks.reject(id), false)
  assert.equal(await tasks.retry(), true)
  assert.equal(prepared, 1)
  assert.equal(tasks.uncertain.value, false)
  assert.equal(tasks.draft.value, null)
  assert.deepEqual(tasks.confirmed.value, [updated])
})

test('保存成功後に一覧取得だけ失敗したら、変更を再送せず一覧だけ再取得する', async () => {
  let reads = 0
  let writes = 0
  const tasks = useTasks([], {
    list: async () => {
      if (++reads === 2) throw new Error()
      return writes ? [updated] : [stored]
    },
    prepare: () => async () => { writes++ }
  })
  await tasks.load([day])
  assert.equal(await tasks.accept(tasks.propose([moveWalk('08:30')])), true)
  assert.match(tasks.loadError.value, /保存済み/)
  assert.equal(tasks.draft.value, null)
  assert.equal(await tasks.retry(), false)
  await tasks.load()
  assert.equal(writes, 1)
  assert.deepEqual(tasks.confirmed.value, [updated])
})

test('会話の訂正は全件を再提示し、承認したときだけ保存する', async () => {
  const writes = []
  const tasks = useTasks([stored], {
    proposeText: async (text, _, draft) => ({
      kind: 'proposal', message: text, changes: draft ? [moveWalk('08:45'), draft[1]] : [moveWalk('08:30'), addLaundry()]
    }),
    prepare: changes => async () => { writes.push(changes) }
  })
  tasks.input.value = '散歩を8時半に変更。洗濯も追加'
  await tasks.ask(day)
  const id = tasks.draft.value.id
  tasks.input.value = 'はい、でも散歩を8時45分に変更'
  assert.equal(await tasks.accept(id), false)
  await tasks.ask(day)
  assert.equal(await tasks.accept(id), false)
  assert.deepEqual(writes, [])
  assert.equal(await tasks.accept(tasks.draft.value.id), true)
  assert.deepEqual(writes, [[moveWalk('08:45'), addLaundry()]])
  assert.equal(tasks.draft.value, null)
})

test('聞き返しの文脈を次の入力にだけ渡し、却下後は残さない', async () => {
  const history = []
  const tasks = useTasks([], {
    proposeText: async (text, context) => {
      history.push(context)
      return context ? { kind: 'proposal', message: '翌日10時', changes: [addLaundry()] }
        : { kind: 'question', message: '何時にお知らせしますか？' }
    }
  })
  tasks.input.value = '明日洗濯を通知して'
  await tasks.ask(day)
  assert.equal(tasks.draft.value, null)
  tasks.input.value = '10時'
  await tasks.ask(day)
  assert.equal(JSON.parse(history[1]).text, '明日洗濯を通知して')
  tasks.reject(tasks.draft.value.id)
  tasks.input.value = '別の相談'
  await tasks.ask(day)
  assert.equal(history[2], undefined)
  assert.deepEqual(tasks.confirmed.value, [])
})

test('AI停止時は入力と元の案を残し、訂正中の古い案は確定できない', async () => {
  const tasks = useTasks([stored], { proposeText: async () => { throw new Error() } })
  const id = tasks.propose([moveWalk('08:30')])
  tasks.input.value = '散歩は8時45分に'
  await tasks.ask(day)
  assert.equal(tasks.input.value, '散歩は8時45分に')
  assert.equal(tasks.failed.value, true)
  tasks.input.value = ''
  assert.equal(await tasks.accept(id), false)
  assert.equal(tasks.draft.value.id, id)
  assert.equal(tasks.reject(id), true)
  assert.deepEqual(tasks.confirmed.value, [stored])
})

test('中止した解析の応答が遅れても、新しい案を上書きしない', async () => {
  const pending = Promise.withResolvers()
  const tasks = useTasks([], {
    proposeText: async text => text === '古い入力' ? pending.promise
      : { kind: 'proposal', message: '最新案', changes: [addLaundry()] }
  })
  tasks.input.value = '古い入力'
  const first = tasks.ask(day)
  tasks.cancelRequest()
  tasks.input.value = '新しい入力'
  await tasks.ask(day)
  pending.resolve({ kind: 'answer', message: '古い答え' })
  await first
  assert.equal(tasks.draft.value.message, '最新案')
  assert.equal(tasks.reply.value, '')
  assert.equal(tasks.thinking.value, false)
})

test('開始15分前の通知案は変更後の時刻に追従し、確定済みの通知は変更しない', () => {
  const tasks = useTasks([{ ...stored, notice_time: '07:45', reminderRule: { mode: 'before', lead_min: 15 } }])
  const add = { ...addLaundry(), reminder: { mode: 'absolute', notify_at: '2026-12-28T00:10:00Z' } }
  tasks.propose([moveWalk('08:30'), add])
  const { rows } = schedule(tasks)
  assert.equal(rows[0].task.notice_time, '07:45')
  assert.equal(rows[0].proposed.notice_time, '08:15')
  assert.equal(rows[1].task.notice_time, '09:10')
  assert.deepEqual(tasks.draft.value.changes[1], add)
})

test('音声で確認した案の番号が違う場合や不明な場合に確定しない', async () => {
  const tasks = useTasks(initial)
  const first = tasks.propose([moveWalk('08:30')])
  const current = tasks.propose([moveWalk('08:45')])
  const decide = async (id, approved) => approved ? tasks.accept(id) : tasks.reject(id)
  for (const id of [first, undefined]) {
    tasks.input.value = 'はい'
    await tasks.respond(day, id, decide)
    assert.equal(tasks.draft.value.id, current)
  }
  tasks.input.value = 'たぶん'
  await tasks.respond(day, current, decide)
  assert.deepEqual(tasks.confirmed.value, initial)
  tasks.input.value = 'うん、それでお願い。'
  await tasks.respond(day, current, decide)
  assert.equal(tasks.draft.value, null)
  assert.equal(schedule(tasks).rows[0].task.start_time, '08:45')
})

test('音声で案を却下したら変更前の予定を保つ', async () => {
  const tasks = useTasks(initial)
  const id = tasks.propose([moveWalk('08:30'), addLaundry()])
  tasks.input.value = 'やめて'
  await tasks.respond(day, id, async (target, yes) => {
    assert.equal(yes, false)
    tasks.reject(target)
  })
  assert.equal(tasks.draft.value, null)
  assert.deepEqual(tasks.confirmed.value, initial)
})

test('聞き返しや、肯定に続く訂正は確定と区別する', async () => {
  const tasks = useTasks(initial)
  const id = tasks.propose([moveWalk('08:30')])
  for (const text of ['はい？', 'はい、でも9時に変更', 'はい、やめて']) {
    tasks.input.value = text
    await tasks.respond(day, id, async () => assert.fail('案を確定・却下してはいけない'))
    assert.equal(tasks.draft.value.id, id)
    assert.deepEqual(tasks.confirmed.value, initial)
  }
})

test('確定を依頼する自然な言い方を最新の案への承認として扱う', async () => {
  for (const phrase of ['確定して', '確定してください。', 'これで確定', 'はい、それで確定して下さい',
    'この内容で確定します', '確定でお願いします', 'はい、お願いします', 'この案でお願いします']) {
    const tasks = useTasks(initial)
    const id = tasks.propose([moveWalk('08:30')])
    tasks.input.value = phrase
    await tasks.respond(day, id, async (target, approved) => {
      assert.equal(approved, true)
      tasks.accept(target)
    })
    assert.equal(tasks.draft.value, null, phrase)
    assert.equal(schedule(tasks).rows[0].task.start_time, '08:30')
  }
})

test('確定を含む否定や訂正、質問、古い案の確定指示では保存しない', async () => {
  const tasks = useTasks(initial)
  const old = tasks.propose([moveWalk('08:30')])
  const id = tasks.propose([moveWalk('08:45')])
  const unexpected = async () => assert.fail('保存や却下を行ってはいけない')
  for (const phrase of ['確定しないで', '確定して、でも9時に変更', '確定して？', 'はい、でも10時にして']) {
    tasks.input.value = phrase
    await tasks.respond(day, id, unexpected)
  }
  tasks.input.value = '確定してください'
  await tasks.respond(day, old, unexpected)
  tasks.needsReply.value = true
  await tasks.respond(day, id, unexpected)
  assert.equal(tasks.draft.value.id, id)
  assert.deepEqual(tasks.confirmed.value, initial)
})
