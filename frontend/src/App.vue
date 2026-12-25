<script setup>
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store, startFeed, stopFeed, othersActive } from './store'
import { showTime } from './time'
import mark from './assets/mark-dark.svg'

const route = useRoute()
const router = useRouter()
const danger = computed(othersActive)

watch(
  () => store.user?.id,
  (id) => {
    if (id) return startFeed()
    stopFeed()
    if (store.checked && !route.meta.open) {
      router.push({ path: '/login', query: { next: route.fullPath } })
    }
  },
  { immediate: true }
)

watch(danger, (list) => {
  document.title = list.length ? `(${list.length}) ${list[0].sender_name} needs help` : 'PanicLink'
})
</script>

<template>
  <header v-if="store.user" class="top">
    <div class="top-in">
      <RouterLink to="/" class="brand">
        <img :src="mark" alt="" width="44" height="44" />
        <span>Panic<b>Link</b></span>
      </RouterLink>
      <nav>
        <RouterLink to="/">SOS</RouterLink>
        <RouterLink to="/alerts">Alerts</RouterLink>
        <RouterLink to="/groups">Groups</RouterLink>
        <RouterLink to="/account">Account</RouterLink>
      </nav>
    </div>
  </header>

  <p v-if="store.user && store.offline" class="offline" role="status">
    Can't reach the server. New alerts won't show until the connection is back.
  </p>

  <div v-if="store.user" aria-live="assertive">
    <RouterLink v-for="alert in danger" :key="alert.id" to="/alerts" class="danger">
      <strong>{{ alert.sender_name }} needs help</strong>
      <span>{{ alert.group_name }}, {{ showTime(alert.created_at) }}</span>
      <em>See alert</em>
    </RouterLink>
  </div>

  <main>
    <RouterView :key="route.path" />
  </main>
</template>
