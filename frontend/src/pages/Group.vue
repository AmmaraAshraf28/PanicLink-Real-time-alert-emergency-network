<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import { store, loadGroups } from '../store'
import SureButton from '../components/SureButton.vue'

const route = useRoute()
const router = useRouter()
const id = route.params.id
const group = computed(() => store.groups.find((g) => g.id === Number(id)))
const members = ref([])
const email = ref('')
const name = ref('')
const error = ref('')
const done = ref('')
let timer = null

const isAdmin = computed(() => group.value?.role === 'admin')
const admins = computed(() => members.value.filter((m) => m.role === 'admin').length)

async function load() {
  members.value = await api('GET', `/groups/${id}/members`)
  await loadGroups()
}

async function update() {
  try {
    await load()
  } catch (e) {
    if (e.status !== 403) return
    error.value = 'You are no longer in this group.'
    members.value = []
    loadGroups().catch(() => {})
    clearInterval(timer)
  }
}

onMounted(async () => {
  try {
    await load()
    name.value = group.value.name
  } catch (e) {
    error.value = e.message
    return
  }
  timer = setInterval(update, 5000)
})

onUnmounted(() => clearInterval(timer))

async function run(method, path, body, message) {
  error.value = ''
  done.value = ''
  try {
    await api(method, `/groups/${id}${path}`, body)
    await load()
    done.value = message
    return true
  } catch (e) {
    error.value = e.message
    return false
  }
}

async function add() {
  if (await run('POST', '/members', { email: email.value }, `${email.value} was added.`)) email.value = ''
}

function rename() {
  run('PATCH', '', { name: name.value }, 'The group was renamed.')
}

function setRole(member, role) {
  const message = role === 'admin' ? `${member.name} is now an admin.` : `${member.name} is no longer an admin.`
  run('PATCH', `/members/${member.user_id}/role`, { role }, message)
}

function remove(member) {
  run('DELETE', `/members/${member.user_id}`, null, `${member.name} was removed.`)
}

async function leave() {
  error.value = ''
  try {
    await api('DELETE', `/groups/${id}/members/${store.user.id}`)
    await loadGroups()
    router.push('/groups')
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <p><RouterLink to="/groups">All groups</RouterLink></p>
  <h1 v-if="group">{{ group.name }}</h1>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="done" class="ok" role="status">{{ done }}</p>

  <template v-if="group">
    <h2>Members</h2>
    <ul class="list">
      <li v-for="member in members" :key="member.user_id" class="row">
        <span class="dot" :class="{ on: member.online }" aria-hidden="true"></span>
        <span class="member">
          <strong v-if="member.user_id === store.user?.id">{{ member.name }} (you)</strong>
          <RouterLink v-else :to="`/people/${member.user_id}`"><strong>{{ member.name }}</strong></RouterLink>
          <small>{{ member.email }}, {{ member.online ? 'online' : 'offline' }}</small>
        </span>
        <span class="tag">{{ member.role }}</span>
        <span v-if="isAdmin" class="tools">
          <button v-if="member.role === 'member'" type="button" class="plain" @click="setRole(member, 'admin')">
            Make admin
          </button>
          <button v-else-if="admins > 1" type="button" class="plain" @click="setRole(member, 'member')">
            Remove as admin
          </button>
          <SureButton
            v-if="member.user_id !== store.user?.id"
            text="Remove"
            :sure="`Remove ${member.name}`"
            @yes="remove(member)"
          />
        </span>
      </li>
    </ul>

    <template v-if="isAdmin">
      <h2>Add someone</h2>
      <form class="inline" @submit.prevent="add">
        <label>Their account email <input v-model.trim="email" type="email" required /></label>
        <button>Add to group</button>
      </form>

      <h2>Rename group</h2>
      <form class="inline" @submit.prevent="rename">
        <label>Group name <input v-model.trim="name" maxlength="100" required /></label>
        <button>Save name</button>
      </form>
    </template>

    <h2>Leave group</h2>
    <p v-if="members.length === 1" class="soft">You are the only member, so you can't leave this group.</p>
    <template v-else>
      <p class="soft">You will stop getting alerts from {{ group.name }}.</p>
      <SureButton text="Leave group" :sure="`Leave ${group.name}`" @yes="leave" />
    </template>
  </template>
</template>
