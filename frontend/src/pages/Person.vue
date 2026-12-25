<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'

const id = useRoute().params.id
const groups = ref([])
const person = ref(null)
const error = ref('')

onMounted(async () => {
  try {
    groups.value = await api('GET', `/users/${id}/groups`)
    const members = await api('GET', `/groups/${groups.value[0].id}/members`)
    person.value = members.find((member) => member.user_id === Number(id))
  } catch (e) {
    error.value = e.message
  }
})
</script>

<template>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <template v-if="person">
    <h1>{{ person.name }}</h1>
    <p><span class="dot" :class="{ on: person.online }"></span> {{ person.online ? 'Online' : 'Offline' }}, {{ person.email }}</p>
    <h2>Groups you share</h2>
    <ul class="list">
      <li v-for="group in groups" :key="group.id">
        <RouterLink :to="`/groups/${group.id}`" class="row"><strong>{{ group.name }}</strong></RouterLink>
      </li>
    </ul>
  </template>
</template>
