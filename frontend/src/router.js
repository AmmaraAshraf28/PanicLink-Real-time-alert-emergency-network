import { createRouter, createWebHistory } from 'vue-router'
import { store, loadUser } from './store'
import Login from './pages/Login.vue'
import Register from './pages/Register.vue'
import Home from './pages/Home.vue'
import Alerts from './pages/Alerts.vue'
import Groups from './pages/Groups.vue'
import Group from './pages/Group.vue'
import Person from './pages/Person.vue'
import Account from './pages/Account.vue'
import Missing from './pages/Missing.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: Login, meta: { open: true } },
    { path: '/register', component: Register, meta: { open: true } },
    { path: '/', component: Home },
    { path: '/alerts', component: Alerts },
    { path: '/groups', component: Groups },
    { path: '/groups/:id', component: Group },
    { path: '/people/:id', component: Person },
    { path: '/account', component: Account },
    { path: '/:all(.*)*', component: Missing, meta: { open: true } }
  ]
})

router.beforeEach(async (to) => {
  if (!store.checked || store.offline) {
    try {
      await loadUser()
    } catch {
      if (!store.user) return to.meta.open ? true : { path: '/login', query: { next: to.fullPath } }
    }
  }
  if (!store.user && !to.meta.open) return { path: '/login', query: { next: to.fullPath } }
  if (store.user && (to.path === '/login' || to.path === '/register')) return '/'
})

export default router
