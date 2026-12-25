import { reactive } from 'vue'
import { api } from './api'
import { sendPlace, startTracking, stopTracking } from './location'
import { playAlarm } from './sound'

export const store = reactive({
  user: null,
  checked: false,
  groups: [],
  groupsReady: false,
  alerts: [],
  missed: [],
  offline: false,
  ended: false
})

let clock = null
let ticks = 0
let busy = false
let firstLoad = true
let heard = new Set()

export async function loadUser() {
  try {
    store.user = await api('GET', '/auth/me')
    store.offline = false
  } catch (error) {
    if (error.status !== 401) {
      store.offline = true
      throw error
    }
    store.user = null
  } finally {
    store.checked = true
  }
  return store.user
}

export async function loadGroups() {
  const id = store.user?.id
  const groups = await api('GET', '/groups')
  if (store.user?.id !== id) return
  store.groups = groups
  store.groupsReady = true
}

export async function refresh() {
  const id = store.user?.id
  try {
    const pending = await api('GET', '/alerts/pending')
    const alerts = await api('GET', '/alerts')
    if (!id || store.user?.id !== id) return
    if (firstLoad) store.missed = pending.map((alert) => alert.id)
    firstLoad = false
    store.alerts = alerts
    store.offline = false
    ringForNew()
    trackMine()
  } catch (error) {
    if (!id || store.user?.id !== id) return
    if (error.status === 401) endSession()
    else store.offline = true
  }
}

function ringForNew() {
  const fresh = othersActive().filter((alert) => !heard.has(alert.id))
  if (fresh.length) playAlarm()
  fresh.forEach((alert) => heard.add(alert.id))
}

function trackMine() {
  if (myActive().length) startTracking()
  else stopTracking()
}

export function myActive() {
  return store.alerts.filter((a) => a.status === 'active' && a.sender_id === store.user?.id)
}

export function othersActive() {
  return store.alerts.filter((a) => a.status === 'active' && a.sender_id !== store.user?.id)
}

export function startFeed() {
  if (clock) return
  ticks = 0
  clock = new Worker(new URL('./clock.js', import.meta.url), { type: 'module' })
  clock.onmessage = tick
  tick()
}

async function tick() {
  if (busy) return
  busy = true
  if (ticks % 5 === 0) {
    loadGroups().catch(() => {})
    sendPlace(myActive().map((alert) => alert.id))
  }
  ticks++
  await refresh()
  busy = false
}

export function stopFeed() {
  clock?.terminate()
  clock = null
  stopTracking()
}

function clear() {
  stopFeed()
  firstLoad = true
  heard = new Set()
  store.user = null
  store.groups = []
  store.groupsReady = false
  store.alerts = []
  store.missed = []
}

function endSession() {
  clear()
  store.ended = true
}

export async function login(email, password) {
  await api('POST', '/auth/login', { email, password })
  store.ended = false
  await loadUser()
}

export async function logout() {
  try {
    await api('POST', '/auth/logout')
  } catch (error) {
    if (error.status !== 401) throw error
  }
  clear()
}
