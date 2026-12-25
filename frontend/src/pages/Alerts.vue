<script setup>
import { computed } from 'vue'
import { store } from '../store'
import AlertCard from '../components/AlertCard.vue'

const active = computed(() => store.alerts.filter((alert) => alert.status === 'active'))
const past = computed(() => store.alerts.filter((alert) => alert.status !== 'active'))
</script>

<template>
  <h1>Alerts</h1>
  <p v-if="!store.alerts.length" class="info">
    No alerts in your groups yet. When someone presses SOS, it shows here at once.
  </p>
  <template v-if="active.length">
    <h2>Active now</h2>
    <AlertCard v-for="alert in active" :key="alert.id" :alert="alert" />
  </template>
  <template v-if="past.length">
    <h2>Past alerts</h2>
    <AlertCard v-for="alert in past" :key="alert.id" :alert="alert" />
  </template>
</template>
