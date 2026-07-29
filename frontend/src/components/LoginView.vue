<script setup>
import { ref } from 'vue'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const email = ref('')
const licenseKey = ref('')
const error = ref('')
const loading = ref(false)
const showLicenseKey = ref(false)

const emit = defineEmits(['authenticated'])

// Génère ou récupère un fingerprint unique persistant pour cet appareil
function getFingerprint() {
  let fp = localStorage.getItem('poker_ghost_fingerprint')
  if (!fp) {
    // Générer un fingerprint unique basé sur des caractéristiques du navigateur
    const userAgent = navigator.userAgent
    const screenRes = `${screen.width}x${screen.height}`
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
    const uuid = crypto.randomUUID()
    fp = `web_${btoa(userAgent + screenRes + timezone).substring(0, 30)}_${uuid}`
    localStorage.setItem('poker_ghost_fingerprint', fp)
  }
  return fp
}


async function activate() {
  error.value = ''
  loading.value = true

  // Validation stricte de l'email
  const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/
  if (!emailRegex.test(email.value.trim())) {
    error.value = 'Veuillez entrer une adresse email valide (ex: utilisateur@domaine.com)'
    loading.value = false
    return
  }

  try {
    // Récupérer le fingerprint persistant de cet appareil
    const fingerprint = getFingerprint()

    // ✅ Utiliser /auth/login au lieu de /auth/activate pour avoir un token de 24h
    const response = await axios.post(`${API_URL}/api/v1/auth/login`, {
      email: email.value.trim(),
      license_key: licenseKey.value.trim(),
      fingerprint: fingerprint
    }, {
      headers: {
        'X-Fingerprint': fingerprint
      }
    })

    // Sauvegarder le token (valide 24h) et le fingerprint dans localStorage
    // 🔥 FIX : Le backend renvoie 'token', pas 'access_token'
    localStorage.setItem('poker_ghost_token', response.data.token)
    // ✅ Sécurisation : Ne stocker que si user est un objet valide
    if (response.data.user && typeof response.data.user === 'object') {
      localStorage.setItem('poker_ghost_user', JSON.stringify(response.data.user))
    }
    localStorage.setItem('poker_ghost_fingerprint', fingerprint)

    // Émettre l'événement pour afficher le dashboard
    emit('authenticated', response.data)

  } catch (err) {
    if (err.response?.data?.detail) {
      error.value = err.response.data.detail
    } else {
      error.value = 'Erreur de connexion. Vérifiez votre connexion internet.'
    }
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen bg-slate-900 flex items-center justify-center p-6">
    <div class="max-w-md w-full">

      <!-- LOGO & TITRE -->
      <div class="text-center mb-10">
        <div class="text-7xl mb-4 filter drop-shadow-[0_0_25px_rgba(16,185,129,0.6)]">👻</div>
        <h1 class="text-4xl font-black text-white tracking-tighter mb-2">
          POKER GHOST
        </h1>
        <p class="text-slate-400 text-sm font-mono">
          Activez votre licence pour accéder au dashboard
        </p>
      </div>

      <!-- FORMULAIRE D'ACTIVATION -->
      <div class="bg-slate-800 rounded-2xl border border-slate-700 p-8 shadow-2xl">

        <!-- ERREUR -->
        <div v-if="error" class="bg-red-900/50 border border-red-500 text-red-200 px-4 py-3 rounded-lg mb-6 text-sm">
          {{ error }}
        </div>

        <!-- EMAIL -->
        <div class="mb-5">
          <label class="block text-slate-300 text-xs font-bold mb-2 uppercase tracking-wide">
            Email
          </label>
          <input
            v-model="email"
            type="email"
            placeholder="votre@email.com"
            class="w-full px-4 py-3 bg-slate-900 border border-slate-700 rounded-lg text-white placeholder-slate-500 focus:outline-none focus:border-green-500 transition"
            @keyup.enter="activate"
          />
        </div>

        <!-- CLÉ DE LICENCE -->
        <div class="mb-6">
          <label class="block text-slate-300 text-xs font-bold mb-2 uppercase tracking-wide">
            Clé de licence
          </label>
          <div class="relative">
            <input
              v-model="licenseKey"
              :type="showLicenseKey ? 'text' : 'password'"
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              class="w-full px-4 py-3 pr-12 bg-slate-900 border border-slate-700 rounded-lg text-white placeholder-slate-500 focus:outline-none focus:border-green-500 transition font-mono text-sm"
              @keyup.enter="activate"
            />
            <button
              @click="showLicenseKey = !showLicenseKey"
              type="button"
              class="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-green-500 transition"
            >
              <svg v-if="!showLicenseKey" xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
              </svg>
              <svg v-else xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21" />
              </svg>
            </button>
          </div>
        </div>

        <!-- BOUTON ACTIVATION -->
        <button
          @click="activate"
          :disabled="loading || !email || !licenseKey"
          class="w-full bg-gradient-to-r from-green-500 to-emerald-600 hover:from-green-600 hover:to-emerald-700 disabled:from-slate-700 disabled:to-slate-700 disabled:cursor-not-allowed text-white font-bold py-3 px-6 rounded-lg transition duration-200 shadow-lg"
        >
          {{ loading ? 'Activation en cours...' : 'Activer ma licence' }}
        </button>

        <!-- FOOTER -->
        <div class="mt-6 text-center">
          <p class="text-slate-500 text-xs">
            Pas encore de licence ? Contactez-nous
          </p>
        </div>

      </div>

      <!-- VERSION -->
      <div class="text-center mt-8 text-slate-600 text-xs font-mono">
        Poker Ghost v2.20 - SaaS Edition
      </div>

    </div>
  </div>
</template>
