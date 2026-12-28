import { ref, type Ref } from 'vue'

// Web Speech API の認識側にはブラウザごとに異なる接頭辞がある。
interface Recognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  start(): void
  abort(): void
  onstart: () => void
  onspeechstart: () => void
  onresult: (event: { results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void
  onerror: (event: { error: string }) => void
  onend: () => void
}
interface SpeechBrowser {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
  SpeechSynthesisUtterance?: typeof SpeechSynthesisUtterance
  speechSynthesis?: SpeechSynthesis
}

interface Turn {
  text: string
  question: boolean
  draftId?: number
}

export function spokenText(text: string) {
  return text.replace(/(\d{4})-(\d{2})-(\d{2})/g, (_, year, month, day) =>
    `${year}年${Number(month)}月${Number(day)}日`)
    .replace(/(\d{1,2}):(\d{2})/g, (_, hour, minute) =>
      Number(hour) + '時' + (Number(minute) ? Number(minute) + '分' : ''))
    .replaceAll('→', 'から、').replaceAll('\n', '。')
}

// 句点のない認識結果でも、通知の依頼が終わって次の用事が始まる箇所を区切る。
function transcript(text: string) {
  return text.trim()
    .replace(/(\d)\s+(?=時|分|月|日)/g, '$1')
    .replace(/(教えて|知らせて|通知して|お願い)\s*(?=今日|明日|朝|午前|午後|夕方|夜|\d+時)/g, '$1。')
}

const errors: Record<string, string> = {
  'not-allowed': 'マイクが許可されていません。文字で入力できます。',
  'service-not-allowed': '音声認識が許可されていません。文字で入力できます。',
  'audio-capture': 'マイクを使用できません。接続を確認するか、文字で入力してください。',
  network: '音声認識に接続できません。文字で入力できます。',
  'language-not-supported': '日本語の音声認識を利用できません。文字で入力できます。',
}

export function useSpeech(input: Ref<string>, muted: Ref<boolean>, current: () => Turn,
  submit: (draftId?: number) => Promise<void>, browser: SpeechBrowser = window) {
  const Recognizer = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  const Utterance = browser.SpeechSynthesisUtterance
  const speaker = browser.speechSynthesis
  const mode = ref<'idle' | 'listening' | 'processing' | 'speaking'>('idle')
  const notice = ref('')
  const active = ref(false)
  let mic: Recognition | undefined
  let utterance: SpeechSynthesisUtterance | undefined
  let generation = 0
  let warning: ReturnType<typeof setTimeout> | undefined
  let timeout: ReturnType<typeof setTimeout> | undefined
  let retry: ReturnType<typeof setTimeout> | undefined

  function clearTimers() {
    clearTimeout(warning)
    clearTimeout(timeout)
    clearTimeout(retry)
  }

  function end(message = '') {
    generation++
    clearTimers()
    active.value = false
    mode.value = 'idle'
    notice.value = message
    const previous = mic
    mic = undefined
    previous?.abort()
    if (utterance) {
      utterance = undefined
      speaker?.cancel()
    }
  }

  function listen(draftId?: number) {
    if (!Recognizer) return end('このブラウザでは音声入力を使えません。文字で入力できます。')
    mode.value = 'listening'
    notice.value = ''
    const session = generation
    let armed = false
    function arm() {
      if (armed) return
      armed = true
      warning = setTimeout(() => { notice.value = 'あと10秒でマイクをオフにします。' }, 20000)
      timeout = setTimeout(() => end('無音のためマイクをオフにしました。'), 30000)
    }

    // 無音で早めに終了するブラウザでも、同じ質問の待ち時間は延長しない。
    function startMic() {
      if (session !== generation || !Recognizer) return
      try {
        const recognizer = new Recognizer()
        mic = recognizer
        recognizer.lang = 'ja-JP'
        recognizer.continuous = false
        recognizer.interimResults = true
        let complete = false
        let heard = false
        recognizer.onstart = () => { if (mic === recognizer) arm() }
        recognizer.onspeechstart = () => {
          if (mic !== recognizer) return
          heard = true
          clearTimers()
          notice.value = ''
        }
        recognizer.onresult = event => {
          if (mic !== recognizer) return
          recognizer.onspeechstart()
          const results = Array.from(event.results)
          input.value = transcript(results.map(result => result[0].transcript).join(''))
          complete = results.length > 0 && results.every(result => result.isFinal)
        }
        recognizer.onerror = event => {
          if (mic !== recognizer || event.error === 'no-speech' && !heard) return
          end(errors[event.error] ?? '聞き取れませんでした。文字で直すか、もう一度お話しください。')
        }
        recognizer.onend = async () => {
          if (mic !== recognizer) return
          mic = undefined
          if (!heard) {
            arm()
            retry = setTimeout(startMic, 300)
            return
          }
          clearTimers()
          if (!complete || !input.value || input.value.length > 500)
            return end('聞き取った内容を確認し、文字で直して送信してください。')
          if (/^(会話を終了|マイクを止めて|読み上げをやめて)[。！!]*$/.test(input.value)) {
            input.value = ''
            return end()
          }
          mode.value = 'processing'
          try {
            await submit(draftId)
            if (session === generation) speak(current())
          } catch {
            if (session === generation) end('処理できませんでした。入力と予定を確認してください。')
          }
        }
        recognizer.start()
      } catch {
        end('マイクを開始できません。文字で入力できます。')
      }
    }
    startMic()
  }

  function speak(turn: Turn, resuming = false) {
    if (!speaker || !Utterance || muted.value) {
      if (active.value && turn.question) listen(resuming ? undefined : turn.draftId)
      else end()
      return
    }
    mode.value = 'speaking'
    try {
      const line = new Utterance(spokenText(turn.text))
      utterance = line
      line.lang = 'ja-JP'
      line.onend = () => {
        if (utterance !== line) return
        utterance = undefined
        if (active.value && turn.question) listen(turn.draftId)
        else end()
      }
      line.onerror = () => {
        if (utterance === line) end('読み上げができませんでした。画面で内容を確認してください。')
      }
      speaker.speak(line)
    } catch {
      end('読み上げを開始できません。画面で内容を確認してください。')
    }
  }

  function start() {
    if (input.value.trim() || mode.value !== 'idle') return
    end()
    active.value = true
    const turn = current()
    if (turn.question) speak(turn, true)
    else listen()
  }

  function replay() {
    end()
    speak(current())
  }

  function stopReading() {
    if (mode.value !== 'speaking') return
    const resume = active.value && current().question
    end()
    if (resume) {
      active.value = true
      // 復唱を中断した場合、直後の短い相づちでは未確認の案を承認しない。
      listen()
    }
  }

  return { mode, notice, active, start, replay, stopReading, end,
    canListen: !!Recognizer, canSpeak: !!(speaker && Utterance) }
}
