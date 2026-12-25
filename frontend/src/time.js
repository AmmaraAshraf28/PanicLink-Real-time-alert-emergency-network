export function showTime(text) {
  const date = new Date(text)
  const time = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (date.toDateString() === new Date().toDateString()) return time
  return date.toLocaleDateString([], { day: 'numeric', month: 'short' }) + ', ' + time
}
