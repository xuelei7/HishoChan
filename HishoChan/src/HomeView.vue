<script setup lang="ts">
import { ref } from 'vue'
import { useWalk } from './useWalk'
import ConversationPanel from './ConversationPanel.vue'
import ScheduleBar from './ScheduleBar.vue'

// 親が一度だけ呼び出し、会話と予定表に同じ時刻を渡す。
const { confirmed, draft, propose, accept, reject } = useWalk()
const result = ref<'accepted' | 'rejected' | null>(null)
const nextTime = '8:30'

function decide(approved: boolean) {
  if (draft.value === null) return
  if (approved) accept()
  else reject()
  result.value = approved ? 'accepted' : 'rejected'
}

function reset() {
  confirmed.value = '8:00'
  draft.value = null
  result.value = null
}
</script>

<template>
  <header>
    <h1><svg viewBox="0 0 40 40" aria-hidden="true">
      <path fill="#188574" d="M19 30C8 31 3 24 3 13c12 0 18 6 16 17M20 23C18 10 25 5 37 5c0 12-5 18-17 18"/>
      <path d="M20 36Q17 22 29 14" stroke="#188574" stroke-width="3" fill="none"/>
    </svg>秘書ちゃん</h1>
    <button class="reset" @click="reset">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v6h6M4 11a8 8 0 1 1 1 6"/></svg>
      最初に戻す
    </button>
  </header>
  <main>
    <ConversationPanel :confirmed :draft :result :next-time
      @propose="propose(nextTime)" @decide="decide" @reset="reset" />
    <ScheduleBar :confirmed :draft />
  </main>
  <footer>練習用の予定です。ページを再読み込みすると元に戻ります。</footer>
</template>
