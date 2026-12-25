<script setup>
import { computed, ref } from 'vue'
import { api } from '../api'
import { store, refresh } from '../store'
import { showTime } from '../time'
import mark from '../assets/mark.svg'
import markResolved from '../assets/mark-resolved.svg'

const props = defineProps({ alert: Object })
const busy = ref(false)
const error = ref('')

const mine = computed(() => props.alert.sender_id === store.user?.id)
const missed = computed(() => store.missed.includes(props.alert.id))
const active = computed(() => props.alert.status === 'active')

const spot = computed(() => {
  const { latitude, longitude, location_updated_at: updated } = props.alert
  const text = `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`
  return updated ? `${text}, updated ${showTime(updated)}` : text
})

const details = computed(() => {
  const list = [props.alert.group_name, showTime(props.alert.created_at)]
  if (mine.value) list.push(`delivered to ${props.alert.delivered} of ${props.alert.total}`)
  if (props.alert.resolved_by_name) list.push(`resolved by ${props.alert.resolved_by_name}`)
  return list.join(', ')
})

async function resolve() {
  busy.value = true
  error.value = ''
  try {
    await api('PATCH', `/alerts/${props.alert.id}/resolve`)
  } catch (e) {
    error.value = e.message
  }
  await refresh()
  busy.value = false
}
</script>

<template>
  <article class="alert" :class="alert.status">
    <img :src="alert.status === 'resolved' ? markResolved : mark" alt="" width="56" height="56" />
    <div class="alert-body">
      <h3>
        {{ mine ? 'You' : alert.sender_name }}
        <span class="tag" :class="alert.status">{{ alert.status }}</span>
        <span v-if="missed && !mine" class="tag">missed while away</span>
      </h3>
      <p class="alert-text">{{ alert.message }}</p>
      <p v-if="alert.note">{{ alert.note }}</p>
      <p v-if="alert.map_link" class="spot">
        <a :href="alert.map_link" target="_blank" rel="noopener">Open on map</a>
        <span class="soft">{{ spot }}</span>
      </p>
      <p v-else-if="!alert.note" class="soft">No location shared</p>
      <p class="soft">{{ details }}</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </div>
    <button v-if="active" class="good" :disabled="busy" @click="resolve">
      {{ mine ? "I'm safe" : 'Resolve' }}
    </button>
  </article>
</template>
