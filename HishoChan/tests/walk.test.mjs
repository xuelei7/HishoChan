import { test } from 'node:test'
import assert from 'node:assert/strict'
import { useWalk } from '../src/useWalk.ts'

test('提案だけでは予定を変えず、却下したら案だけを消す', () => {
  const walk = useWalk()
  walk.propose('8:30')
  assert.equal(walk.confirmed.value, '8:00')
  assert.equal(walk.draft.value, '8:30')
  walk.reject()
  assert.equal(walk.draft.value, null)
  assert.equal(walk.confirmed.value, '8:00')
})

test('確定すると最新の案だけが反映され、二重操作で時刻が消えない', () => {
  const walk = useWalk()
  walk.propose('8:30')
  walk.propose('9:00')
  walk.accept()
  walk.accept()
  assert.equal(walk.confirmed.value, '9:00')
  assert.equal(walk.draft.value, null)
})
