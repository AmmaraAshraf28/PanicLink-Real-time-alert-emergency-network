<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { login } from '../store'
import logo from '../assets/logo.svg'

const router = useRouter()
const form = reactive({ name: '', email: '', phone: '', password: '' })
const error = ref('')
const busy = ref(false)

async function send() {
  busy.value = true
  error.value = ''
  try {
    await api('POST', '/auth/register', form)
    await login(form.email, form.password)
    router.push('/')
  } catch (e) {
    error.value = e.message
  }
  busy.value = false
}
</script>

<template>
  <section class="gate">
    <img :src="logo" alt="PanicLink" class="logo" />
    <h1>Create an account</h1>
    <form @submit.prevent="send">
      <label>Name <input v-model.trim="form.name" autocomplete="name" maxlength="100" required /></label>
      <label>Email <input v-model="form.email" type="email" autocomplete="email" required /></label>
      <label>
        Emergency phone
        <input
          v-model.trim="form.phone"
          type="tel"
          autocomplete="tel"
          minlength="7"
          maxlength="20"
          pattern="\+?[0-9 \-]+"
          title="Use digits, spaces or dashes, for example 0300 1234567"
          required
        />
      </label>
      <label>
        Password
        <input
          v-model="form.password"
          type="password"
          autocomplete="new-password"
          minlength="8"
          maxlength="72"
          required
        />
        <small>At least 8 characters</small>
      </label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button :disabled="busy">Create account</button>
    </form>
    <p>Already have one? <RouterLink to="/login">Log in</RouterLink></p>
  </section>
</template>
