<script setup lang="ts">
import bird from './bird.png'

defineProps<{
  confirmed: string
  draft: string | null
  result: 'accepted' | 'rejected' | null
  nextTime: string
}>()
defineEmits<{ propose: []; decide: [approved: boolean]; reset: [] }>()
</script>

<template>
  <section class="talk" aria-label="秘書ちゃんとの会話">
    <div class="bubble" aria-live="polite" aria-atomic="true">
      <template v-if="draft">
        <strong>お散歩を{{ draft }}に変更しますか？</strong>
        <span>10時からの開発には間に合いますよ。</span>
      </template>
      <template v-else-if="result === 'accepted'">
        <strong>{{ confirmed }}に変更しました。</strong>
        <span>きなこちゃんと、いってらっしゃい！</span>
      </template>
      <template v-else-if="result === 'rejected'">
        <strong>{{ confirmed }}のままにしました。</strong>
        <span>ほかの予定もそのままです。</span>
      </template>
      <template v-else>
        <strong>おはようございます！</strong>
        <span>今日は{{ confirmed }}からきなこちゃんとお散歩です。</span>
      </template>
    </div>
    <div class="portrait"><img :src="bird" alt="眼鏡をかけ、手帳を持った秘書鳥" /></div>
    <div class="actions">
      <template v-if="draft">
        <button class="secondary" @click="$emit('decide', false)">{{ confirmed }}のまま</button>
        <button @click="$emit('decide', true)">{{ draft }}で確定</button>
      </template>
      <button v-else-if="result === 'accepted'" @click="$emit('reset')">もう一度試す</button>
      <button v-else @click="$emit('propose')">散歩を{{ nextTime }}にして <span aria-hidden="true">→</span></button>
    </div>
  </section>
</template>
