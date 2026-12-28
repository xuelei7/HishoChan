function normalize(input: string) {
  return input.replace(/[、,，\s]/g, '').replace(/[。！!]+$/, '').replace(/^ハイ/, 'はい')
}

// 復唱を中断したときも、明示的に「確定」と言った場合は画面の案を承認できる。
export function isExplicitConfirmation(input: string) {
  const text = normalize(input).replace(/^(?:はい|うん)[。！!]*/, '')
  return /^(?:(?:これ|それ|この案|この内容|このまま)で)?(?:確定|かくてい)(?:して(?:ください|下さい)?|します|でお願いします)?$/.test(text)
}

// 聞き取り候補の比較と、実際に案を確定する処理で同じ判定を使う。
export function classifyReply(input: string) {
  const text = normalize(input)
  if (isExplicitConfirmation(text) || /^(?:はい|うん)(?:お願いします)?$/.test(text)
    || /^(?:はい|うん)?(?:これ|それ|この案|この内容)でお願い(?:します)?$/.test(text)) return 'accept'
  if (/^(いいえ|やめて|却下|取り消し|キャンセル)$/.test(text)) return 'reject'
  if (/^(もう一度|たぶん|もう一回|(?:はい|うん|確定|確定して)[?？]+)$/.test(text)) return 'repeat'
  return 'request'
}
