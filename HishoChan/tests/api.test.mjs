import { test } from 'node:test'
import assert from 'node:assert/strict'
import { decodeTask, encodeChange, pendingId, prepare, recover, saveMuted } from '../src/api/client.ts'

const fields = { title: '朝食', planned_on: '2026-12-28', start_time: null, duration_min: 20, deadline_at: null }
const create = { action: 'create', fields }
const receipt = operation_id => Response.json({ operation_id, results: [{ task_id: 1, version: 1 }] })
const storage = new Map()
globalThis.document = { cookie: 'csrftoken=test' }
Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
  setItem: (key, value) => storage.set(key, value),
  getItem: key => storage.get(key) ?? null,
  removeItem: key => storage.delete(key)
} })

test('消音設定は最新の集中モードを維持し、本文のない204応答を受け取る', async t => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push([url, init])
    if (init.method === 'GET') return Response.json({ focus_mode: true, muted: false, subscribed: false })
    return new Response(null, { status: 204 })
  })
  await saveMuted(true)
  assert.deepEqual(calls.map(([url, init]) => [url, init.method]),
    [['/api/v1/settings/', 'GET'], ['/api/v1/settings/', 'PUT']])
  assert.deepEqual(JSON.parse(calls[1][1].body), { muted: true, focus_mode: true })
  assert.equal(calls[1][1].headers['X-CSRFToken'], 'test')
})

test('通知と期限を日本時間からUTCへ変換し、日付移動と通知解除を区別する', () => {
  const reminder = { revision: 3, state: 'off', resume_on_reopen: true,
    rule: { mode: 'absolute', notify_at: '2026-12-27T22:30:00Z' } }
  const task = decodeTask({ task_id: 1, version: 4, status: 'done', fields, reminder })
  assert.equal(task.notice_time, '07:30')
  const update = values => encodeChange({ action: 'update', task_id: 1, fields: values }, [task])
  assert.equal(update({ notice_time: '07:30', title: '食事' }).reminder, undefined)
  assert.equal(update({ notice_time: null }).reminder, null)
  const moved = update({ planned_on: '2026-12-29', notice_time: '07:30', deadline_at: '2026-12-29T08:10:00+09:00' })
  assert.equal(moved.revision, 3)
  assert.equal(moved.version, 4)
  assert.equal(moved.fields.deadline_at, '2026-12-28T23:10:00Z')
  assert.deepEqual(moved.reminder, { mode: 'absolute', notify_at: '2026-12-28T22:30:00Z' })
})

test('保存応答が失われた場合、操作IDだけを保持して結果を照会する', async t => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push([url, init])
    if (init.method === 'POST') throw new Error()
    return receipt(pendingId())
  })
  await prepare([create], [])()
  const { operation_id, confirmed, changes } = JSON.parse(calls[0][1].body)
  assert.equal(confirmed, true)
  assert.deepEqual(changes, [create])
  assert.equal(calls[0][1].headers['X-CSRFToken'], 'test')
  assert.deepEqual(calls.map(([url]) => url), ['/api/v1/task-changes/', '/api/v1/operations/' + operation_id + '/'])
  assert.equal(storage.size, 0)
})

test('照会が404の場合も操作IDと本文を変えずに再送する', async t => {
  const bodies = []
  t.mock.method(globalThis, 'fetch', async (_, init) => {
    if (init.method === 'GET') return Response.json({}, { status: 404 })
    bodies.push(init.body)
    if (bodies.length === 1) throw new Error()
    return receipt(pendingId())
  })
  await prepare([create], [])()
  assert.equal(bodies.length, 2)
  assert.equal(bodies[0], bodies[1])
  assert.equal(pendingId(), null)
})

test('競合時は自動で再送しない', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({ message: '競合' }, { status: 409 }))
  await assert.rejects(prepare([create], [])(), { status: 409 })
  assert.equal(fetch.mock.callCount(), 1)
  assert.equal(pendingId(), null)
})

test('再読み込み後は操作IDから照会だけ行い、異なる結果なら未確認のままにする', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw new Error() })
  await assert.rejects(prepare([create], [])())
  const id = pendingId()
  assert.match(id, /^[a-f0-9-]{36}$/)
  assert.deepEqual([...storage.values()], [id])
  fetch.mock.mockImplementation(async () => receipt('other'))
  await assert.rejects(recover(), /保存結果/)
  assert.equal(pendingId(), id)
  fetch.mock.mockImplementation(async () => receipt(id))
  await recover()
  assert.equal(pendingId(), null)
  assert.deepEqual(fetch.mock.calls.map(c => c.arguments[1].method), ['POST', 'GET', 'GET', 'GET'])
})

test('AI案が別の日を対象にしても、提案時の版と開始基準の通知を保存する', () => {
  const change = { action: 'update', task_id: 24, version: 2, revision: 1,
    fields: { start_time: '14:00' }, reminder: { mode: 'before', lead_min: 15 } }
  assert.deepEqual(encodeChange(change, []), change)
  assert.deepEqual(encodeChange(change, [{ task_id: 24, version: 3, revision: 2 }]), change)
})
