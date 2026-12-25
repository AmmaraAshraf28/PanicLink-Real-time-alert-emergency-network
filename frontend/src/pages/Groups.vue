<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { store, loadGroups } from '../store'

const router = useRouter()
const name = ref('')
const error = ref('')

async function create() {
  error.value = ''
  try {
    const group = await api('POST', '/groups', { name: name.value })
    await loadGroups()
    router.push(`/groups/${group.id}`)
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <h1>Groups</h1>
  <ul v-if="store.groups.length" class="list">
    <li v-for="group in store.groups" :key="group.id">
      <RouterLink :to="`/groups/${group.id}`" class="row">
        <strong>{{ group.name }}</strong>
        <span class="tag">{{ group.role }}</span>
      </RouterLink>
    </li>
  </ul>
  <p v-else-if="store.groupsReady" class="info">You are not in a group yet. Make one below, or ask someone to add your email.</p>

  <h2>Make a group</h2>
  <form class="inline" @submit.prevent="create">
    <label>Group name <input v-model.trim="name" maxlength="100" placeholder="Family" required /></label>
    <button>Make group</button>
  </form>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
</template>
