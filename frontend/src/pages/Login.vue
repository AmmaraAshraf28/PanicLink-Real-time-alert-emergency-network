<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store, login } from '../store'
import logo from '../assets/logo.svg'

const route = useRoute()
const router = useRouter()
const email = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function send() {
  busy.value = true
  error.value = ''
  try {
    await login(email.value, password.value)
    const next = String(route.query.next || '/')
    router.push(next.startsWith('/') && !next.startsWith('//') ? next : '/')
  } catch (e) {
    error.value = e.message
  }
  busy.value = false
}
</script>

<template>
  <section class="gate">
    <img :src="logo" alt="PanicLink" class="logo" />
    <h1>Log in</h1>
    <p v-if="store.ended" class="info">Your session ended. Log in again to keep getting alerts.</p>
    <form @submit.prevent="send">
      <label>Email <input v-model="email" type="email" autocomplete="email" required /></label>
      <label>
        Password
        <input v-model="password" type="password" autocomplete="current-password" maxlength="72" required />
      </label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button :disabled="busy">Log in</button>
    </form>
    <p>New here? <RouterLink to="/register">Create an account</RouterLink></p>
  </section>
</template>
