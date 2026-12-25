let audio = null

export function playAlarm() {
  try {
    audio = audio || new AudioContext()
    audio.resume()
    const start = audio.currentTime
    for (let i = 0; i < 6; i++) beep(start + i * 0.35, i % 2 ? 660 : 880)
  } catch {
    audio = null
  }
}

function beep(time, pitch) {
  const tone = audio.createOscillator()
  const volume = audio.createGain()
  tone.frequency.value = pitch
  volume.gain.setValueAtTime(0.25, time)
  volume.gain.exponentialRampToValueAtTime(0.001, time + 0.3)
  tone.connect(volume).connect(audio.destination)
  tone.start(time)
  tone.stop(time + 0.3)
}
