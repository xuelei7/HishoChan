<script setup lang="ts">
defineProps<{ confirmed: string; draft: string | null }>()
</script>

<template>
  <section class="schedule" aria-label="予定表">
    <div class="heading">
      <h2>今日の予定</h2><span>3件</span>
    </div>
    <ol>
      <li :class="{ pending: draft }">
        <div class="icon paw">
          <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor" stroke="none">
            <ellipse cx="4" cy="10" rx="2.1" ry="3" transform="rotate(-25 4 10)"/>
            <ellipse cx="9" cy="6" rx="2.1" ry="3"/>
            <ellipse cx="15" cy="6" rx="2.1" ry="3"/>
            <ellipse cx="20" cy="10" rx="2.1" ry="3" transform="rotate(25 20 10)"/>
            <path d="M5 18c0-2 4-8 7-8s7 6 7 8-2 4-5 3q-2-1-4 0c-3 1-5-1-5-3"/>
          </svg>
        </div>
        <div>
          <div class="time">{{ confirmed }}<template v-if="draft"> → {{ draft }} <small>未確定</small></template></div>
          <h3>きなこちゃんの散歩</h3>
        </div>
      </li>
      <li>
        <div class="icon code"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/></svg></div>
        <div><div class="time">10:00</div><h3>アプリ開発</h3></div>
      </li>
      <li>
        <div class="icon video"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="6" width="13" height="12" rx="3"/><path d="m15 10 7-4v12l-7-4"/></svg></div>
        <div><div class="time">13:00</div><h3>オンライン面接</h3>
          <div class="notice"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 10a7 7 0 0 1 14 0v4l2 3H3l2-3zM10 21h4"/></svg>12:45 にお知らせ</div>
        </div>
      </li>
    </ol>
  </section>
</template>
