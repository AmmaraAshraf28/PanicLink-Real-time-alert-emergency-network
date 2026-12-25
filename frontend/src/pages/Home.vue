<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../api'
import { store, refresh, myActive } from '../store'
import { findPlace, place } from '../location'
import AlertCard from '../components/AlertCard.vue'

const form = reactive({ group: null, message: 'I need help', note: '' })
const sending = ref(false)
const error = ref('')

const sent = computed(() => myActive().find((alert) => alert.group_id === form.group))

watch(
  () => store.groups,
  (groups) => {
    if (groups.some((group) => group.id === form.group)) return
    form.group = myActive()[0]?.group_id ?? groups[0]?.id ?? null
  },
  { immediate: true }
)

async function sendSos() {
  if (sending.value) return
  sending.value = true
  error.value = ''
  const spot = await findPlace()
  try {
    await api('POST', '/sos', {
      group_id: form.group,
      message: form.message.trim() || 'I need help',
      note: form.note.trim() || null,
      ...spot
    })
    form.note = ''
    await refresh()
  } catch (e) {
    error.value = 'Your alert was not sent. ' + e.message
  }
  sending.value = false
}
</script>

<template>
  <section v-if="store.groupsReady && !store.groups.length" class="empty">
    <h1>Add the people who should know</h1>
    <p>An SOS goes to everyone in one of your groups. Make a group first, then add family or friends by email.</p>
    <RouterLink to="/groups" class="button">Make a group</RouterLink>
  </section>

  <section v-else-if="store.groupsReady" class="sos-page">
    <label class="who">
      Alert this group
      <select v-model="form.group">
        <option v-for="group in store.groups" :key="group.id" :value="group.id">{{ group.name }}</option>
      </select>
    </label>

    <p v-if="error" class="error big" role="alert">{{ error }}</p>

    <div v-if="sent" class="sent" role="status">
      <h1>Alert sent</h1>
      <p v-if="!sent.total">Nobody else is in this group yet, so no one got this alert. Add people to the group.</p>
      <p v-else>Your alert reached {{ sent.delivered }} of {{ sent.total }} people so far.</p>
      <p v-if="place.now" class="soft">Your location is being shared until you press "I'm safe".</p>
      <AlertCard :alert="sent" />
    </div>

    <template v-else>
      <button class="sos" :class="{ sending }" :disabled="sending || !form.group" @click="sendSos">
        <span>{{ sending ? 'Sending' : 'SOS' }}</span>
      </button>
      <p class="soft center">One press alerts everyone in the group.</p>

      <form class="extra" @submit.prevent="sendSos">
        <label>Message <input v-model="form.message" maxlength="255" /></label>
        <label>
          Where are you?
          <input v-model="form.note" maxlength="255" placeholder="Gulberg, near the market" />
          <small v-if="place.problem === 'blocked'">
            This browser is not sharing your location, so type where you are.
          </small>
          <small v-else>Optional. Your GPS location is added when the browser allows it.</small>
        </label>
      </form>
    </template>
  </section>
</template>
