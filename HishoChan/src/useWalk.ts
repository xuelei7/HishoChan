import { ref } from 'vue'

export function useWalk() {
  // 予定表の時刻と、返事を待っている案を別々に持つ。
  const confirmed = ref('8:00')
  const draft = ref<string | null>(null)

  function propose(time: string) {
    draft.value = time
  }

  function accept() {
    if (draft.value === null) return
    confirmed.value = draft.value
    draft.value = null
  }

  function reject() {
    draft.value = null
  }

  return { confirmed, draft, propose, accept, reject }
}
