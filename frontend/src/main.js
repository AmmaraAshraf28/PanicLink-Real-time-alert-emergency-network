import { createApp } from 'vue'
import '@fontsource-variable/plus-jakarta-sans/wght.css'
import './colors.css'
import './style.css'
import App from './App.vue'
import router from './router'

createApp(App).use(router).mount('#app')
