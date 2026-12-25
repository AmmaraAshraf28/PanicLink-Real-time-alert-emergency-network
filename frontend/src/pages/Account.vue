<script setup>
import { ref } from 'vue'
import { api } from '../api'
import { store, logout } from '../store'

const oldPassword = ref('')
const newPassword = ref('')
const error = ref('')
const done = ref('')

async function change() {
  error.value = ''
  done.value = ''
  try {
    await api('PUT', '/auth/password', { old_password: oldPassword.value, new_password: newPassword.value })
    oldPassword.value = ''
    newPassword.value = ''
    done.value = 'Your password was changed.'
  } catch (e) {
    error.value = e.message
  }
}

async function leave() {
  try {
    await logout()
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <template v-if="store.user">
    <h1>{{ store.user.name }}</h1>
    <dl class="facts">
      <dt>Email</dt>
      <dd>{{ store.user.email }}</dd>
      <dt>Emergency phone</dt>
      <dd>{{ store.user.phone }}</dd>
      <dt>Role</dt>
      <dd>{{ store.user.role }}</dd>
    </dl>

    <h2>Change password</h2>
    <form class="narrow" @submit.prevent="change">
      <label>
        Current password
        <input v-model="oldPassword" type="password" autocomplete="current-password" maxlength="72" required />
      </label>
      <label>
        New password
        <input
          v-model="newPassword"
          type="password"
          autocomplete="new-password"
          minlength="8"
          maxlength="72"
          required
        />
        <small>At least 8 characters</small>
      </label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="done" class="ok" role="status">{{ done }}</p>
      <button>Change password</button>
    </form>

    <h2>Log out</h2>
    <p class="soft">Alerts sent while you are logged out wait for you until the next login.</p>
    <button class="plain" @click="leave">Log out</button>
  </template>
</template>
