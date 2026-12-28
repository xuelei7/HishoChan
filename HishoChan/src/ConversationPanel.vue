<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSpeech } from './useSpeech'
import { getSettings, saveMuted } from './api/client'
import bird from './bird.png'
import { displayTime } from './taskRows'
import type { useTasks } from './useWalk'

const props = defineProps<{
  tasks: ReturnType<typeof useTasks>
  active: boolean
  submit: (presentedId?: number) => Promise<void>
  confirmed: string
  draftId?: number
  proposed?: string | null
  result: 'accepted' | 'rejected' | null
  withLaundry: boolean
  laundryTime: string
  canPropose: boolean
  summary: string
  offline: boolean
  empty: boolean
}>()
defineEmits<{
  propose: [time: string, includeLaundry: boolean]
  decide: [id: number, approved: boolean]
  reset: []
  add: []
  examples: []
}>()

const nextTime = '08:30'
const { draft, input, reply, thinking, needsReply, failed, clearConversation, cancelRequest } = props.tasks
const reviewing = computed(() => !!draft.value?.message)
const blocked = computed(() => needsReply.value || !!input.value.trim())
const correction = computed(() => props.proposed === nextTime ? '08:45' : nextTime)
const awaitingConfirmation = computed(() => !!draft.value && !needsReply.value && !reply.value
  && !failed.value && !props.tasks.error.value && !props.tasks.loadError.value)

// 会話欄と読み上げは同じ返答を使う。
const bubble = computed(() => {
  if (thinking.value) return { title: '予定を読み取っています…' }
  if (reply.value || reviewing.value) return {
    title: reply.value ? '' : draft.value?.changes.length + '件の案です。確定しますか？',
    detail: reply.value, plan: draft.value?.message,
  }
  if (props.proposed) return {
    title: '朝の散歩を' + displayTime(props.proposed) + 'に変更しますか？',
    detail: props.withLaundry ? props.laundryTime + 'の洗濯も一緒に追加します。' : 'ほかの予定はそのままです。',
  }
  if (props.result === 'accepted') return {
    title: '朝の散歩を' + props.confirmed + 'に変更しました。',
    detail: props.withLaundry ? props.laundryTime + 'に洗濯を追加しました。' : 'きなこちゃんと、いってらっしゃい！',
  }
  if (props.result === 'rejected') return {
    title: '朝の散歩は' + props.confirmed + 'のままにしました。', detail: 'ほかの予定もそのままです。',
  }
  return { title: '今日の予定を確認しましょう。', detail: props.summary }
})

const muted = ref(true)
const syncing = ref(true)
const syncError = ref<'load' | 'save' | null>(null)
const speech = useSpeech(input, muted, () => {
  const { plan, title, detail } = bubble.value
  const error = props.tasks.loadError.value || props.tasks.error.value
  const question = !error && !failed.value && (needsReply.value || awaitingConfirmation.value)
  return {
    text: error || [plan, title, detail].filter(Boolean).join(' '),
    question, draftId: awaitingConfirmation.value ? props.draftId : undefined,
  }
}, async id => {
  await props.submit(id)
  await nextTick()
})
const { mode, notice, active: inConversation, canListen, canSpeak } = speech
const status = computed(() => {
  if (thinking.value || mode.value === 'processing') return '処理中'
  if (mode.value === 'listening') return '聞き取り中'
  if (mode.value === 'speaking') return '読み上げ中'
  return '待機中'
})

async function syncMuted(load: boolean) {
  syncing.value = true
  syncError.value = null
  try {
    if (load) muted.value = (await getSettings()).muted
    else await saveMuted(muted.value)
  } catch {
    syncError.value = load ? 'load' : 'save'
  } finally {
    syncing.value = false
  }
}

function toggleMuted() {
  muted.value = !muted.value
  if (muted.value) speech.stopReading()
  syncMuted(false)
}

function editText() {
  speech.end()
  cancelRequest()
}

function hide() {
  if (document.hidden) speech.end()
}
const finish = () => speech.end()

onMounted(() => {
  if (props.offline) return
  syncMuted(true)
  document.addEventListener('visibilitychange', hide)
  window.addEventListener('pagehide', finish)
})
onBeforeUnmount(() => {
  speech.end()
  document.removeEventListener('visibilitychange', hide)
  window.removeEventListener('pagehide', finish)
})
watch(() => props.active, value => { if (!value) speech.end() })
watch([() => props.draftId, reply, props.tasks.saving, props.tasks.loading], () => {
  if (mode.value !== 'processing') speech.end()
})
</script>

<template>
  <section class="talk" aria-label="秘書ちゃんとの会話">
    <div class="bubble" aria-live="polite" aria-atomic="true">
      <strong v-if="bubble.title">{{ bubble.title }}</strong>
      <span v-if="bubble.detail" class="response">{{ bubble.detail }}</span>
      <span v-if="bubble.plan" class="response plan">{{ bubble.plan }}</span>
    </div>
    <div class="portrait"><img :src="bird" alt="眼鏡をかけ、手帳を持った秘書鳥" /></div>
    <div v-if="!offline" class="voice">
      <div class="voice-controls" role="group" aria-label="音声操作">
        <button v-if="inConversation" class="end-voice" @click="speech.end()">会話を終了</button>
        <button v-else class="mic" :disabled="!canListen || thinking || syncing || !!input.trim() || mode !== 'idle'"
          aria-describedby="mic-help" @click="speech.start">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3"/>
          </svg>マイク開始
        </button>
        <button v-if="mode === 'speaking'" class="secondary" @click="speech.stopReading">読み上げ停止</button>
        <button v-else class="secondary" :disabled="!canSpeak || muted || thinking || mode !== 'idle'"
          @click="speech.replay">読み上げ</button>
        <button class="secondary" :disabled="syncing || !canSpeak" :aria-pressed="muted"
          @click="toggleMuted">{{ muted ? '消音解除' : '消音' }}</button>
      </div>
      <div role="status" class="voice-status" :class="{ listening: mode === 'listening' }">
        {{ status }}{{ muted && !syncing ? '・消音中' : '' }}<span v-if="notice">　{{ notice }}</span>
        <span v-else-if="canListen && awaitingConfirmation && !syncing && !input.trim()">
          <template v-if="mode === 'listening'">　「確定して」で保存できます。</template>
          <template v-else-if="mode === 'idle'">　マイク開始後に「確定して」と話せます。</template>
        </span>
      </div>
      <div class="voice-help" id="mic-help">
        <template v-if="!canListen">このブラウザでは音声入力を使えません。文字で入力できます。</template>
        <template v-else-if="!inConversation && input.trim()">マイクを使うには入力内容を送信するか、消してください。</template>
        <template v-else>音声認識のため、ブラウザが音声を外部に送信する場合があります。</template>
        <span v-if="!canSpeak">読み上げは利用できません。</span>
      </div>
      <div v-if="syncError" class="voice-help" role="alert">
        {{ syncError === 'load' ? '消音設定を取得できないため消音中です。' : '消音設定を保存できません。' }}
        <button class="secondary" @click="syncMuted(syncError === 'load')">再試行</button>
      </div>
    </div>
    <form v-if="!offline" class="ask" @submit.prevent="speech.end(); submit(draftId)">
      <input v-model="input" maxlength="500" aria-label="秘書ちゃんに相談" autocomplete="off"
        :placeholder="needsReply ? '補足や修正を入力' : draft ? '例：散歩は8時半に変更' : '例：明日10時に買い物を追加'"
        @beforeinput="editText" @input="editText" @compositionstart="editText" />
      <button v-if="thinking" type="button" class="secondary" @click="editText">中止</button>
      <button v-else type="submit" :disabled="!input.trim() || mode === 'listening'">{{ failed ? '再試行' : '送信' }}</button>
    </form>
    <div v-if="needsReply && !thinking" class="actions revisions">
      <button @click="clearConversation">{{ draft ? '元の案に戻る' : '質問を終える' }}</button>
      <button v-if="failed" @click="$emit('add')">手動で追加</button>
    </div>
    <div v-if="draftId !== undefined && reviewing" class="actions">
      <button class="secondary" @click="$emit('decide', draftId, false)">案を取り消す</button>
      <button :disabled="blocked" @click="$emit('decide', draftId, true)">{{ draft?.changes.length }}件を確定</button>
    </div>
    <template v-else-if="draftId !== undefined && proposed">
      <div class="actions">
        <button class="secondary" @click="$emit('decide', draftId, false)">
          {{ withLaundry ? '両方やめる' : confirmed + 'のまま' }}
        </button>
        <button :disabled="blocked" @click="$emit('decide', draftId, true)">
          {{ withLaundry ? '2件を確定' : displayTime(proposed) + 'で確定' }}
        </button>
      </div>
      <div v-if="!blocked" class="actions revisions">
        <button @click="$emit('propose', correction, withLaundry)">散歩を{{ displayTime(correction) }}に修正</button>
        <button @click="$emit('propose', proposed, !withLaundry)">
          {{ withLaundry ? '洗濯を案から外す' : laundryTime + 'に洗濯も追加' }}
        </button>
      </div>
    </template>
    <div v-else-if="!needsReply && !thinking" class="actions">
      <button v-if="offline && result === 'accepted'" @click="$emit('reset')">もう一度試す</button>
      <button v-else-if="canPropose" @click="$emit('propose', nextTime, false)">散歩を{{ displayTime(nextTime) }}にして <span aria-hidden="true">→</span></button>
      <button v-else-if="draftId !== undefined" @click="$emit('decide', draftId, false)">案を取り消す</button>
      <button v-else @click="$emit('add')">用事を追加</button>
      <button v-if="empty && !offline && !draftId" class="secondary" @click="$emit('examples')">練習用の4件を追加</button>
    </div>
  </section>
</template>
