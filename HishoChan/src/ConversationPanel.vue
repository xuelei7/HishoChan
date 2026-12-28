<script setup lang="ts">
import { computed } from 'vue'
import bird from './bird.png'
import { displayTime } from './taskRows'
import type { useTasks } from './useWalk'

const props = defineProps<{
  tasks: ReturnType<typeof useTasks>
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
  submit: []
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
</script>

<template>
  <section class="talk" aria-label="秘書ちゃんとの会話">
    <div class="bubble" aria-live="polite" aria-atomic="true">
      <template v-if="thinking || reply || reviewing">
        <strong v-if="thinking">予定を読み取っています…</strong>
        <strong v-else-if="reviewing && !reply">{{ draft?.changes.length }}件の案です。確定しますか？</strong>
        <span v-else class="response">{{ reply }}</span>
        <span v-if="reviewing" class="response plan">{{ draft?.message }}</span>
      </template>
      <template v-else-if="proposed">
        <strong>朝の散歩を{{ displayTime(proposed) }}に変更しますか？</strong>
        <span v-if="withLaundry">{{ laundryTime }}の洗濯も一緒に追加します。</span>
        <span v-else>ほかの予定はそのままです。</span>
      </template>
      <template v-else-if="result === 'accepted'">
        <strong>朝の散歩を{{ confirmed }}に変更しました。</strong>
        <span v-if="withLaundry">{{ laundryTime }}に洗濯を追加しました。</span>
        <span v-else>きなこちゃんと、いってらっしゃい！</span>
      </template>
      <template v-else-if="result === 'rejected'">
        <strong>朝の散歩は{{ confirmed }}のままにしました。</strong>
        <span>ほかの予定もそのままです。</span>
      </template>
      <template v-else>
        <strong>今日の予定を確認しましょう。</strong>
        <span>{{ summary }}</span>
      </template>
    </div>
    <div class="portrait"><img :src="bird" alt="眼鏡をかけ、手帳を持った秘書鳥" /></div>
    <form v-if="!offline" class="ask" @submit.prevent="$emit('submit')">
      <input v-model="input" maxlength="500" aria-label="秘書ちゃんに相談" autocomplete="off"
        :placeholder="needsReply ? '補足や修正を入力' : draft ? '例：散歩は8時半に変更' : '例：明日10時に買い物を追加'"
        @input="cancelRequest" />
      <button v-if="thinking" type="button" class="secondary" @click="cancelRequest">中止</button>
      <button v-else type="submit" :disabled="!input.trim()">{{ failed ? '再試行' : '送信' }}</button>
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
