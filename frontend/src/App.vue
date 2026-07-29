<script setup>
import { ref, onMounted } from 'vue'
import api from './api.js'

// Import des composants
import LoginView from './components/LoginView.vue'
import DashboardView from './components/DashboardView.vue'

const isAuthenticated = ref(false)
const user = ref(null)
const loading = ref(true)

// 🔒 Fonction pour vérifier si le token JWT est expiré
function isTokenExpired(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1]))
    const expirationTime = payload.exp * 1000 // exp est en secondes, convertir en ms
    const now = Date.now()
    const margin = 5 * 60 * 1000 // Marge de 5 minutes

    return now >= (expirationTime - margin)
  } catch (e) {
    return false
  }
}

// Vérifier l'authentification au chargement
onMounted(async () => {
  const urlParams = new URLSearchParams(window.location.search)

  // 🔑 ÉTAPE 1 : Magic Link SSO depuis l'extension
  const magicToken = urlParams.get('magic_token')
  const magicFp = urlParams.get('magic_fp')

  if (magicToken && magicFp) {
    try {
      // Vérifier que le token n'est pas expiré
      if (isTokenExpired(magicToken)) {
        localStorage.removeItem('poker_ghost_token')
        localStorage.removeItem('poker_ghost_user')
        localStorage.removeItem('poker_ghost_fingerprint')
        window.history.replaceState({}, document.title, window.location.pathname)
        loading.value = false
        return
      }

      localStorage.setItem('poker_ghost_token', magicToken)
      localStorage.setItem('poker_ghost_fingerprint', magicFp)

      const response = await api.get('/api/v1/auth/status')

      if (response.data.status === 'ACTIVE') {
        // 🔥 FIX : /auth/status renvoie un objet PLAT, pas {user: {...}}
        // On stocke response.data directement (contient email, is_admin, etc.)
        localStorage.setItem('poker_ghost_user', JSON.stringify(response.data))

        // Authentifier l'utilisateur et rediriger vers /dashboard
        user.value = response.data
        isAuthenticated.value = true
        window.history.replaceState({}, document.title, '/dashboard')
        loading.value = false
        return
      }
    } catch (e) {
      localStorage.removeItem('poker_ghost_token')
      localStorage.removeItem('poker_ghost_user')
      localStorage.removeItem('poker_ghost_fingerprint')
      window.history.replaceState({}, document.title, window.location.pathname)
    }
  }

  const token = localStorage.getItem('poker_ghost_token')
  const storedUser = localStorage.getItem('poker_ghost_user')

  if (token && storedUser && storedUser !== 'undefined' && storedUser !== 'null') {
    // Vérifier que le token n'est pas expiré (check local)
    if (isTokenExpired(token)) {
      localStorage.removeItem('poker_ghost_token')
      localStorage.removeItem('poker_ghost_user')
      localStorage.removeItem('poker_ghost_fingerprint')
      loading.value = false
      return
    }

    try {
      const response = await api.get('/api/v1/auth/status')
      if (response.data.status === 'ACTIVE') {
        // 🔥 FIX : Mettre à jour le localStorage avec les données fraîches (is_admin peut avoir changé)
        localStorage.setItem('poker_ghost_user', JSON.stringify(response.data))

        try {
          const parsedUser = JSON.parse(storedUser)
          // ✅ Vérifier que le parsing a donné un objet valide
          if (parsedUser && typeof parsedUser === 'object') {
            user.value = response.data // Utiliser les données fraîches de l'API
          } else {
            throw new Error('Invalid user data after parsing')
          }
        } catch (parseError) {
          console.error("Erreur parsing user:", parseError)
          localStorage.removeItem('poker_ghost_user')
          throw parseError
        }
        isAuthenticated.value = true
        window.history.replaceState({}, document.title, '/dashboard')
      }
    } catch (error) {
      localStorage.removeItem('poker_ghost_token')
      localStorage.removeItem('poker_ghost_user')
      localStorage.removeItem('poker_ghost_fingerprint')
    }
  }

  loading.value = false
})

function handleAuthenticated(data) {
  user.value = data.user
  isAuthenticated.value = true
  window.history.replaceState({}, document.title, '/dashboard')
}

function logout() {
  localStorage.removeItem('poker_ghost_token')
  localStorage.removeItem('poker_ghost_user')
  localStorage.removeItem('poker_ghost_fingerprint')
  isAuthenticated.value = false
  user.value = null
}
</script>

<template>
  <!-- ÉCRAN DE CHARGEMENT -->
  <div v-if="loading" class="min-h-screen bg-slate-900 flex items-center justify-center">
    <div class="text-center">
      <div class="text-7xl mb-4 animate-pulse filter drop-shadow-[0_0_25px_rgba(16,185,129,0.6)]">👻</div>
      <p class="text-slate-400 text-sm font-mono">Vérification de votre licence...</p>
    </div>
  </div>

  <!-- PAGE DE LOGIN -->
  <LoginView v-else-if="!isAuthenticated" @authenticated="handleAuthenticated" />

  <!-- DASHBOARD (SI AUTHENTIFIÉ) -->
  <DashboardView v-else :user="user" @logout="logout" />
</template>