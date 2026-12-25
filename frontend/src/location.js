import { reactive } from 'vue'
import { api } from './api'

export const place = reactive({ now: null, problem: '' })

let watchId = null

function save(position) {
  place.now = {
    latitude: position.coords.latitude,
    longitude: position.coords.longitude
  }
  place.problem = ''
}

function fail(error) {
  place.problem = error?.code === 1 ? 'blocked' : 'missing'
}

export function findPlace() {
  return new Promise((done) => {
    if (!navigator.geolocation || !window.isSecureContext) {
      place.problem = 'blocked'
      return done(null)
    }
    const limit = setTimeout(() => done(null), 4000)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        clearTimeout(limit)
        save(position)
        done(place.now)
      },
      (error) => {
        clearTimeout(limit)
        fail(error)
        done(null)
      },
      { enableHighAccuracy: true, timeout: 4000, maximumAge: 15000 }
    )
  })
}

export function startTracking() {
  if (watchId !== null || !navigator.geolocation || !window.isSecureContext) return
  watchId = navigator.geolocation.watchPosition(save, fail, { enableHighAccuracy: true })
}

export async function sendPlace(alertIds) {
  if (!place.now) return
  for (const id of alertIds) {
    try {
      await api('PUT', `/alerts/${id}/location`, place.now)
    } catch {
      continue
    }
  }
}

export function stopTracking() {
  if (watchId === null) return
  navigator.geolocation.clearWatch(watchId)
  watchId = null
  place.now = null
}
