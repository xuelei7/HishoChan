<script setup lang="ts">
import { computed } from 'vue'
import bird from './bird.png'
import { displayTime } from './taskRows'

const props = defineProps<{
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
const correction = computed(() => props.proposed === nextTime ? '08:45' : nextTime)
</script>

<template>
  <section class="talk" aria-label="秘書ちゃんとの会話">
    <div class="bubble" aria-live="polite" aria-atomic="true">
      <template v-if="proposed">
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
    <template v-if="draftId !== undefined && proposed">
      <div class="actions">
        <button class="secondary" @click="$emit('decide', draftId, false)">
          {{ withLaundry ? '両方やめる' : confirmed + 'のまま' }}
        </button>
        <button @click="$emit('decide', draftId, true)">
          {{ withLaundry ? '2件を確定' : displayTime(proposed) + 'で確定' }}
        </button>
      </div>
      <div class="actions revisions">
        <button @click="$emit('propose', correction, withLaundry)">散歩を{{ displayTime(correction) }}に修正</button>
        <button @click="$emit('propose', proposed, !withLaundry)">
          {{ withLaundry ? '洗濯を案から外す' : laundryTime + 'に洗濯も追加' }}
        </button>
      </div>
    </template>
    <div v-else class="actions">
      <button v-if="offline && result === 'accepted'" @click="$emit('reset')">もう一度試す</button>
      <button v-else-if="canPropose" @click="$emit('propose', nextTime, false)">散歩を{{ displayTime(nextTime) }}にして <span aria-hidden="true">→</span></button>
      <button v-else-if="draftId !== undefined" @click="$emit('decide', draftId, false)">案を取り消す</button>
      <button v-else @click="$emit('add')">用事を追加</button>
      <button v-if="empty && !offline && !draftId" class="secondary" @click="$emit('examples')">練習用の4件を追加</button>
    </div>
  </section>
</template>
