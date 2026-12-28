import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ref } from 'vue'
import { spokenText, useSpeech } from '../src/useSpeech.ts'
import { useTasks } from '../src/useWalk.ts'

function fixture(t, send, initial = { text: '待機中', question: false }) {
  const microphones = []
  const lines = []
  const sent = []
  const muted = ref(false)
  const input = ref('')
  let cancelled = 0
  class Recognition {
    start() {
      microphones.push(this)
      this.onstart()
    }
    abort() { this.aborted = true }
    hear(transcript, isFinal = true) {
      this.onresult({ results: [{ isFinal, 0: { transcript } }] })
    }
  }
  class Line {
    constructor(text) { this.text = text }
  }
  const browser = {
    webkitSpeechRecognition: Recognition, SpeechSynthesisUtterance: Line,
    speechSynthesis: { speak(line) { lines.push(line) }, cancel() { cancelled++ } }
  }
  let turn = initial
  const speech = useSpeech(input, muted, () => turn, async id => {
    sent.push([input.value, id])
    if (send) turn = await send(input.value, id)
    input.value = ''
  }, browser)
  t.after(() => speech.end())
  return { speech, input, muted, microphones, lines, sent, browser, cancellations: () => cancelled }
}

const prompt = { text: '2026-12-29 08:30 散歩。確定しますか？', question: true, draftId: 3 }

test('音声の確定結果だけ送信し、最新案を読み終えてから次の返答を聞く', async t => {
  const { speech, input, microphones, lines, sent } = fixture(t, (_, id) =>
    id ? { text: '保存しました。', question: false } : prompt)
  assert.equal(microphones.length, 0)
  speech.start()
  const first = microphones[0]
  assert.equal(first.lang, 'ja-JP')
  assert.ok(first.interimResults)
  first.hear('明日', false)
  assert.equal(input.value, '明日')
  first.hear('明日8時半に散歩')
  assert.deepEqual(sent, [])
  await first.onend()
  assert.equal(speech.mode.value, 'speaking')
  assert.equal(lines[0].lang, 'ja-JP')
  assert.equal(lines[0].text, '2026年12月29日 8時30分 散歩。確定しますか？')
  first.hear('はい')
  await first.onend()
  assert.equal(microphones.length, 1)
  lines[0].onend()
  microphones[1].hear('はい')
  await microphones[1].onend()
  lines[1].onend()
  assert.deepEqual(sent, [['明日8時半に散歩', undefined], ['はい', 3]])
  assert.equal(speech.mode.value, 'idle')
  assert.equal(microphones.length, 2)
})

test('文字編集・会話終了後の遅れた認識結果を無視する', async t => {
  const { speech, input, microphones, sent } = fixture(t)
  speech.start()
  const mic = microphones[0]
  mic.hear('はい', false)
  speech.end()
  input.value = 'でも、散歩は9時に'
  mic.hear('はい')
  await mic.onend()
  assert.equal(input.value, 'でも、散歩は9時に')
  assert.equal(mic.aborted, true)
  assert.deepEqual(sent, [])
})

test('権限拒否と途中終了は文字入力に戻し、途中の内容を送信しない', async t => {
  const { speech, microphones, input, sent } = fixture(t)
  speech.start()
  microphones[0].onerror({ error: 'not-allowed' })
  assert.match(speech.notice.value, /許可/)
  assert.equal(speech.active.value, false)
  speech.start()
  microphones[1].hear('はい', false)
  await microphones[1].onend()
  assert.equal(input.value, 'はい')
  assert.equal(speech.mode.value, 'idle')
  assert.deepEqual(sent, [])
})

test('再開時に案を復唱し、途中停止直後の相づちでは承認しない', async t => {
  const { speech, lines, microphones, cancellations, sent } = fixture(t, () => prompt, prompt)
  speech.start()
  assert.equal(microphones.length, 0)
  speech.stopReading()
  assert.equal(cancellations(), 1)
  lines[0].onend()
  assert.equal(microphones.length, 1)
  microphones[0].hear('はい')
  await microphones[0].onend()
  assert.deepEqual(sent, [['はい', undefined]])
  assert.equal(lines.length, 2)
  speech.end()
  lines[1].onend()
  assert.equal(microphones.length, 1)
})

test('単発の読み上げではマイクを開始せず、消音中は文字で会話を続ける', async t => {
  const { speech, lines, muted, microphones, sent } = fixture(t, () => prompt, prompt)
  speech.replay()
  lines[0].onend()
  assert.equal(microphones.length, 0)
  muted.value = true
  speech.start()
  microphones[0].hear('はい')
  await microphones[0].onend()
  assert.equal(lines.length, 1)
  assert.equal(microphones.length, 2)
  assert.deepEqual(sent, [['はい', undefined]])
})

test('処理中に会話を終了したら、応答が届いても音声を再開しない', async t => {
  const pending = Promise.withResolvers()
  const { speech, lines, microphones } = fixture(t, () => pending.promise)
  speech.start()
  microphones[0].hear('散歩')
  const result = microphones[0].onend()
  assert.equal(speech.mode.value, 'processing')
  speech.end()
  pending.resolve(prompt)
  await result
  assert.equal(lines.length, 0)
  assert.equal(microphones.length, 1)
})

test('無音で認識が一度終了しても20秒で予告し30秒でマイクを止める', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const { speech, microphones } = fixture(t)
  speech.start()
  t.mock.timers.tick(7000)
  microphones[0].onerror({ error: 'no-speech' })
  await microphones[0].onend()
  t.mock.timers.tick(13000)
  assert.equal(microphones.length, 2)
  assert.match(speech.notice.value, /あと10秒/)
  t.mock.timers.tick(10000)
  assert.equal(speech.mode.value, 'idle')
  assert.equal(microphones[1].aborted, true)
})

test('発話中は無音タイマーで切らない', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const { speech, microphones } = fixture(t)
  speech.start()
  t.mock.timers.tick(22000)
  microphones[0].onspeechstart()
  t.mock.timers.tick(10000)
  assert.equal(speech.notice.value, '')
  assert.equal(speech.mode.value, 'listening')
})

test('未対応ブラウザと読み上げ失敗でも入力を維持する', t => {
  const unsupported = useSpeech(ref(''), ref(false), () => prompt, async () => {}, {})
  unsupported.start()
  assert.equal(unsupported.canListen, false)
  assert.equal(unsupported.canSpeak, false)
  assert.match(unsupported.notice.value, /文字/)
  const { speech, lines, microphones } = fixture(t, null, prompt)
  speech.start()
  lines[0].onerror()
  assert.equal(speech.active.value, false)
  assert.equal(microphones.length, 0)
  assert.match(speech.notice.value, /読み上げ/)
  assert.equal(spokenText('13:00 → 14:15'), '13時 から、 14時15分')
})

test('マイク開始から提案、訂正、同意まで、最新の案だけを一度保存する', async t => {
  const writes = []
  const tasks = useTasks([], {
    async proposeText(text) {
      const start_time = text.includes('半') ? '08:30' : '08:00'
      return { kind: 'proposal', message: start_time, changes: [{ action: 'create',
        fields: { title: '散歩', planned_on: '2026-12-29', start_time } }] }
    },
    prepare: changes => async () => { writes.push(changes) }
  })
  const { browser, lines, microphones } = fixture(t)
  const decide = async (id, yes) => yes ? await tasks.accept(id) : tasks.reject(id)
  const speech = useSpeech(tasks.input, ref(false), () => ({
    text: tasks.draft.value?.message ?? tasks.reply.value, question: !!tasks.draft.value,
    draftId: tasks.draft.value?.id
  }), id => tasks.respond('2026-12-28', id, decide), browser)
  t.after(() => speech.end())
  speech.start()
  for (const [i, text] of ['明日8時に散歩', 'うん、でも8時半に', 'はい'].entries()) {
    assert.equal(writes.length, 0)
    microphones[i].hear(text)
    await microphones[i].onend()
    lines[i].onend()
  }
  await microphones[2].onend()
  assert.equal(writes.length, 1)
  assert.equal(writes[0][0].fields.start_time, '08:30')
  assert.equal(tasks.draft.value, null)
})

test('句点のない認識結果でも通知と次の用事を区切り、発話による会話終了は送信しない', async t => {
  const { speech, lines, microphones, sent } = fixture(t, () => prompt)
  speech.start()
  microphones[0].hear('明日13 時から面接 15 分前に教えて 朝8 時に犬の散歩もお願い')
  await microphones[0].onend()
  assert.equal(sent[0][0], '明日13時から面接 15分前に教えて。朝8時に犬の散歩もお願い')
  lines[0].onend()
  microphones[1].hear('会話を終了。')
  await microphones[1].onend()
  assert.equal(speech.mode.value, 'idle')
  assert.equal(sent.length, 1)
})

test('時刻が競合する候補・低い信頼度・同意と訂正の混同では入力を残す', async t => {
  for (const [top, score, alternative, second] of [
    ['明日８ 時に散歩', 0.85, '明日9時に散歩', 0.8],
    ['はい', 0.95, 'はい、でも9時に変更', 0.5],
    ['はい', 0.92, 'いいえ', 0.82],
    ['散歩', 0.4],
  ]) {
    const { speech, microphones, input, sent, lines } = fixture(t, null, prompt)
    speech.start()
    lines[0].onend()
    const mic = microphones[0]
    assert.equal(mic.maxAlternatives, 3)
    const options = [{ transcript: top, confidence: score }]
    if (alternative) options.push({ transcript: alternative, confidence: second })
    mic.onresult({ results: [Object.assign(options, { isFinal: true })] })
    await mic.onend()
    assert.deepEqual(sent, [])
    assert.match(speech.notice.value, /確認/)
    assert.equal(input.value, top.replace('８ 時', '8時'))
    assert.equal(speech.active.value, false)
  }
})

test('分割された最終結果をつなぎ、表記だけ異なる候補や途中の低信頼度で止めない', async t => {
  const { speech, microphones, sent } = fixture(t)
  speech.start()
  const mic = microphones[0]
  mic.onresult({ results: [Object.assign([{ transcript: '明日', confidence: 0.2 }], { isFinal: false })] })
  const final = (...words) => Object.assign(words.map(transcript => ({ transcript })), { isFinal: true })
  mic.onresult({ results: [final('明日午後 ３ 時', '明日午後3時'), final(' １５ 分に面接')] })
  await mic.onend()
  assert.deepEqual(sent, [['明日午後3時15分に面接', undefined]])
})

test('画面に出ている案は音声で確定でき、保存結果が返るまで再び聞き取らない', async t => {
  for (const mode of ['復唱後', '消音中', '復唱を中断']) {
    const writes = []
    const tasks = useTasks([], {
      async list() { return [] },
      prepare: changes => async () => { writes.push(changes) },
    })
    const change = { action: 'create', fields: { title: '読書', planned_on: '2026-12-29', start_time: '09:00' } }
    tasks.propose([change], '明日9時に読書。確定しますか？')
    const { browser, lines, microphones } = fixture(t)
    const speech = useSpeech(tasks.input, ref(mode === '消音中'), () => ({
      text: tasks.draft.value?.message ?? tasks.reply.value,
      question: !!tasks.draft.value, draftId: tasks.draft.value?.id,
    }), id => tasks.respond('2026-12-28', id, async (target, yes) => {
      assert.equal(yes, true)
      await tasks.accept(target)
    }), browser)
    t.after(() => speech.end())
    speech.start()
    if (mode === '復唱後') lines[0].onend()
    if (mode === '復唱を中断') speech.stopReading()
    const mic = microphones[0]
    mic.hear('確定して', false)
    assert.equal(writes.length, 0)
    const candidates = ['確定して。', 'かくていして'].map(transcript => ({ transcript, confidence: 0.9 }))
    mic.onresult({ results: [Object.assign(candidates, { isFinal: true })] })
    await mic.onend()
    await mic.onend()
    assert.deepEqual(writes, [[change]], mode)
    assert.equal(tasks.draft.value, null)
    assert.match(tasks.reply.value, /保存しました/)
    assert.equal(microphones.length, 1)
    if (mode !== '消音中') {
      assert.match(lines.at(-1).text, /保存しました/)
      lines.at(-1).onend()
    }
    assert.equal(speech.mode.value, 'idle')
  }
})

test('消音での再開直後、確定と相づちが混在する認識候補は送信しない', async t => {
  const { speech, input, microphones, sent, muted } = fixture(t, null, prompt)
  muted.value = true
  speech.start()
  const candidates = ['確定して', 'はい'].map(transcript => ({ transcript, confidence: 0.9 }))
  microphones[0].onresult({ results: [Object.assign(candidates, { isFinal: true })] })
  await microphones[0].onend()
  assert.deepEqual(sent, [])
  assert.equal(input.value, '確定して')
  assert.match(speech.notice.value, /確認/)
})
