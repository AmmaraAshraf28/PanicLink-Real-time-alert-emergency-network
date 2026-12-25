<script setup>
import { ref } from 'vue'

defineProps({ text: String, sure: String })
const emit = defineEmits(['yes'])
const asking = ref(false)

function confirm() {
  asking.value = false
  emit('yes')
}
</script>

<template>
  <button v-if="!asking" type="button" class="plain" @click="asking = true">{{ text }}</button>
  <span v-else class="sure">
    <button type="button" class="warn" @click="confirm">{{ sure }}</button>
    <button type="button" class="plain" @click="asking = false">Cancel</button>
  </span>
</template>
