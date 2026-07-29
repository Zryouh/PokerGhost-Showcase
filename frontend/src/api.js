/**
 * Configuration API centralisée pour Poker Ghost Frontend
 * Gère l'authentification et les requêtes vers le backend
 */
import axios from 'axios'

// Configuration de base
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
const API_KEY = import.meta.env.VITE_GHOST_API_KEY || ''

// Instance Axios configurée
const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
    'X-Ghost-Key': API_KEY
  }
})

// Intercepteur pour ajouter le JWT token et le fingerprint si présents
api.interceptors.request.use(
  (config) => {
    // console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`)

    // Ajouter le JWT token si disponible
    const token = localStorage.getItem('poker_ghost_token')
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`
      // Supprimer X-Ghost-Key si JWT présent (priorité au JWT)
      delete config.headers['X-Ghost-Key']
    }

    // ✅ Ajouter le fingerprint pour la sécurité anti-partage
    const fingerprint = localStorage.getItem('poker_ghost_fingerprint')
    if (fingerprint) {
      config.headers['X-Fingerprint'] = fingerprint
    }

    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// Intercepteur pour gestion des erreurs
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      console.error('[API] Non autorisé - Token invalide ou expiré')
      // Supprimer le token et rediriger vers login
      localStorage.removeItem('poker_ghost_token')
      localStorage.removeItem('poker_ghost_user')
      // Recharger la page pour afficher le LoginView
      window.location.reload()
    } else if (error.response?.status === 403) {
      console.error('[API] Accès interdit')
    }
    return Promise.reject(error)
  }
)

export default api
