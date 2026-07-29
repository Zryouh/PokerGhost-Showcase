<script setup>
import { ref, watch, onMounted, onUnmounted, inject } from 'vue'
import api from '../api'
import { Search, User, X, Target, Lock } from 'lucide-vue-next'
import StackBucketSelector from './StackBucketSelector.vue'
import ReportsTable from './ReportsTable.vue'

// --- INJECT FROM DASHBOARD ---
const selectedVillain = inject('selectedVillain')
const selectedBucket = inject('selectedBucket')
const selectVillain = inject('selectVillain')
const clearVillain = inject('clearVillain')
const isVillainLoading = inject('isVillainLoading')

// --- LOCAL STATE ---
const query = ref("")
const suggestions = ref([])
const showSuggestions = ref(false)
const loading = ref(false) // local loading for search button UI
const searchingAutocomplete = ref(false)

// Infinite scroll
const currentSkip = ref(0)
const totalResults = ref(0)
const hasMore = ref(false)
const loadingMore = ref(false)

// Context filter
const contextFilter = ref("all")
const currentStats = ref({
  hands: 0, vpip: 0, pfr: 0, three_bet: 0, af: 0, cbet: 0, fold_to_cbet: 0
})

// Volume filter
const volumeFilter = ref(50)


// Selection flag
const isSelecting = ref(false)
const searchContainer = ref(null)

// Give-to-Get lock
const isLocked = ref(true)
const totalHands = ref(0)
const checkingAccess = ref(true)

// 🔥 HELPER : Détection Admin Ultra-Robuste
const checkAdmin = (userData) => {
  if (!userData) return false
  return userData.is_admin === true ||
         userData.is_admin === 'true' ||
         userData.is_admin === 1 ||
         userData.email === 'admin@pokerghost.com' // Bypass de secours par email
}

// 🔥 HELPER : Récupérer l'utilisateur de manière sécurisée
const getUserSafely = () => {
  try {
    const stored = localStorage.getItem('poker_ghost_user')
    if (!stored || stored === 'undefined' || stored === 'null') return null
    return JSON.parse(stored)
  } catch (e) {
    return null
  }
}

// 🔥 WATCH : Réactivité sur le localStorage (détecte les changements d'auth)
const userStorageKey = ref(0)
watch(userStorageKey, async () => {
  const user = getUserSafely()
  if (checkAdmin(user)) {
    isLocked.value = false
  }
})

// Forcer le re-check toutes les 500ms pendant les 5 premières secondes (SSO delay)
let watchTimer = null
onMounted(() => {
  let iterations = 0
  watchTimer = setInterval(() => {
    const user = getUserSafely()
    if (checkAdmin(user)) {
      isLocked.value = false
      checkingAccess.value = false
      clearInterval(watchTimer)
    }
    iterations++
    if (iterations >= 10) clearInterval(watchTimer) // Stop après 5 secondes
  }, 500)
})

// --- GESTION CLIC EXTÉRIEUR ---
const handleClickOutside = (event) => {
  if (searchContainer.value && !searchContainer.value.contains(event.target)) {
    showSuggestions.value = false
  }
}

onMounted(() => {
  window.addEventListener('click', handleClickOutside)
})

onUnmounted(() => {
  window.removeEventListener('click', handleClickOutside)
  if (watchTimer) clearInterval(watchTimer)
})

// --- VÉRIFICATION ACCÈS AU CHARGEMENT ---
onMounted(async () => {
  try {
    const user = getUserSafely()

    // 🔥 GOD MODE : Les admins ont toujours accès (check ultra-robuste)
    if (checkAdmin(user)) {
      isLocked.value = false
      checkingAccess.value = false
      return
    }

    // Vérifier le nombre de mains de l'utilisateur
    const res = await api.get('/api/v1/history/hands?limit=1')
    totalHands.value = res.data.total || 0

    // Déverrouiller si au moins 1 main synchronisée
    if (totalHands.value > 0) {
      isLocked.value = false
    }
  } catch (e) {
    // En cas d'erreur, on garde le verrou par sécurité
  } finally {
    checkingAccess.value = false
  }
})

// --- 1. AUTOCOMPLÉTION AVEC INFINITE SCROLL ---
watch(query, async (newVal) => {
  // Early returns (pas de recherche à faire)
  if (isSelecting.value) {
      isSelecting.value = false
      return
  }

  if (selectedVillain.value && newVal === selectedVillain.value.name) return

  // 🔥 RESET PAGINATION quand la query change
  currentSkip.value = 0
  suggestions.value = []
  totalResults.value = 0
  hasMore.value = false

  // Si query vide ET pas de filtre de volume, ne rien afficher
  if (newVal.length < 1 && volumeFilter.value === 0) {
    showSuggestions.value = false
    return
  }

  // 🔥 Début de la recherche
  searchingAutocomplete.value = true

  try {
    const res = await api.get(`/api/v1/villains/search?q=${newVal}&min_hands=${volumeFilter.value}&skip=${currentSkip.value}&limit=50`)

    // Vérifier la nouvelle structure de réponse
    if (!res.data.results || !Array.isArray(res.data.results)) {
      suggestions.value = []
      showSuggestions.value = false
      return
    }

    suggestions.value = res.data.results.map(v => v.name)
    totalResults.value = res.data.total
    hasMore.value = res.data.has_more
    showSuggestions.value = true // 🔥 Toujours montrer la dropdown (même si vide pour afficher "Aucun résultat")
  } catch (e) {
    suggestions.value = []
    showSuggestions.value = false
  } finally {
    // 🔥 CRITIQUE : Toujours remettre à false, même si return dans le try
    searchingAutocomplete.value = false
  }
})

// 🚀 INFINITE SCROLL : Charger plus de résultats
const loadMore = async () => {
  if (!hasMore.value || loadingMore.value) return

  loadingMore.value = true
  currentSkip.value += 50

  try {
    const res = await api.get(`/api/v1/villains/search?q=${query.value}&min_hands=${volumeFilter.value}&skip=${currentSkip.value}&limit=50`)

    if (res.data.results && Array.isArray(res.data.results)) {
      // ⚡ AJOUTER les nouveaux résultats à la liste existante
      const newNames = res.data.results.map(v => v.name)
      suggestions.value = [...suggestions.value, ...newNames]
      totalResults.value = res.data.total
      hasMore.value = res.data.has_more
    }
  } catch (e) {
    // Erreur silencieuse
  } finally {
    loadingMore.value = false
  }
}

// 🚀 DÉTECTION DU SCROLL : Déclencher loadMore() quand on arrive en bas
const onSuggestionsScroll = (event) => {
  const container = event.target
  const bottom = container.scrollHeight - container.scrollTop <= container.clientHeight + 50 // 50px de marge

  if (bottom && hasMore.value && !loadingMore.value) {
    loadMore()
  }
}

// 🚀 FOCUS : Ouvrir la dropdown si un filtre est actif et query vide
const onInputFocus = async () => {
  // Si query vide, filtre actif, et aucune suggestion chargée → déclencher la recherche
  if (query.value.length === 0 && volumeFilter.value > 0 && suggestions.value.length === 0) {
    searchingAutocomplete.value = true
    currentSkip.value = 0

    try {
      const res = await api.get(`/api/v1/villains/search?q=&min_hands=${volumeFilter.value}&skip=0&limit=50`)

      if (res.data.results && Array.isArray(res.data.results)) {
        suggestions.value = res.data.results.map(v => v.name)
        totalResults.value = res.data.total
        hasMore.value = res.data.has_more
        showSuggestions.value = true
      }
    } catch (e) {
      // Erreur silencieuse
    } finally {
      searchingAutocomplete.value = false
    }
  } else if (suggestions.value.length > 0) {
    // Si des suggestions existent déjà, juste rouvrir la dropdown
    showSuggestions.value = true
  }
}

// --- 2. SÉLECTION ---
const selectSuggestion = (name) => {
  isSelecting.value = true
  query.value = name
  showSuggestions.value = false
  performSearch()
}

// V18: Mettre à jour les stats affichées selon le filtre (avec objets enrichis {pct, raw})
const updateDisplayedStats = () => {
  if (!selectedVillain.value) return

  const v = selectedVillain.value

  // 🔥 Helper : Normaliser les stats (accepte objet {pct, raw} ou nombre simple)
  const normalize = (stat) => {
    if (typeof stat === 'object' && stat !== null && 'pct' in stat) {
      return stat // Déjà au bon format
    }
    // Fallback pour compatibilité : si c'est un nombre simple, le convertir
    return { pct: stat || 0, raw: '-' }
  }

  if (contextFilter.value === "hu" && v.stats_hu) {
    // HEADS-UP : En mode bucket, stats plates (pas de BTN/BB) ; sinon split BTN/BB
    const isBucketMode = selectedBucket.value !== null
    currentStats.value = {
      hands: v.stats_hu.hands || 0,
      vpip: normalize(v.stats_hu.vpip),
      pfr: normalize(v.stats_hu.pfr),
      three_bet: normalize(v.stats_hu.three_bet),
      af: normalize(v.stats_hu.af),
      cbet: normalize(v.stats_hu.cbet),
      fold_to_cbet: normalize(v.stats_hu.fold_to_cbet),
      // BTN/BB seulement hors mode bucket (sous-objets inexistants en bucket)
      btn: isBucketMode ? null : {
        hands: v.stats_hu.btn?.hands || 0,
        vpip: normalize(v.stats_hu.btn?.vpip),
        pfr: normalize(v.stats_hu.btn?.pfr),
        limp: normalize(v.stats_hu.btn?.limp),
        af: normalize(v.stats_hu.btn?.af),
        cbet: normalize(v.stats_hu.btn?.cbet),
        fold_to_cbet: normalize(v.stats_hu.btn?.fold_to_cbet),
      },
      bb: isBucketMode ? null : {
        hands: v.stats_hu.bb?.hands || 0,
        vpip: normalize(v.stats_hu.bb?.vpip),
        pfr: normalize(v.stats_hu.bb?.pfr),
        three_bet: normalize(v.stats_hu.bb?.three_bet),
        fold_vs_steal: normalize(v.stats_hu.bb?.fold_vs_steal),
        af: normalize(v.stats_hu.bb?.af),
        cbet: normalize(v.stats_hu.bb?.cbet),
      }
    }
  } else if (contextFilter.value === "3m" && v.stats_3m) {
    currentStats.value = {
      hands: v.stats_3m.hands || 0,
      vpip: normalize(v.stats_3m.vpip),
      pfr: normalize(v.stats_3m.pfr),
      three_bet: normalize(v.stats_3m.three_bet),
      af: normalize(v.stats_3m.af),
      cbet: normalize(v.stats_3m.cbet),
      fold_to_cbet: normalize(v.stats_3m.fold_to_cbet),
    }
  } else {
    // "all" : stats globales
    currentStats.value = {
      hands: v.hands || 0,
      vpip: normalize(v.vpip),
      pfr: normalize(v.pfr),
      three_bet: normalize(v.three_bet),
      af: normalize(v.af),
      cbet: normalize(v.cbet),
      fold_to_cbet: normalize(v.fold_to_cbet),
    }
  }

  // Stats avancées — disponibles uniquement en mode bucket (stack depth)
  const advSrc = (contextFilter.value === 'hu' && v.stats_hu) ? v.stats_hu : v
  currentStats.value.open_shove      = selectedBucket.value ? normalize(advSrc.open_shove)      : null
  currentStats.value.iso_shove       = selectedBucket.value ? normalize(advSrc.iso_shove)       : null
  currentStats.value.xr_flop         = selectedBucket.value ? normalize(advSrc.xr_flop)         : null
  currentStats.value.fold_vs_xr_flop = selectedBucket.value ? normalize(advSrc.fold_vs_xr_flop) : null
}

// V12: Watch sur le filtre pour mettre à jour l'affichage
watch(contextFilter, updateDisplayedStats)

// V13: Watch sur le filtre de volume pour mettre à jour l'autocomplétion
watch(volumeFilter, () => {
  // 🔥 RESET PAGINATION lors du changement de filtre
  currentSkip.value = 0
  suggestions.value = []
  totalResults.value = 0
  hasMore.value = false

  // Déclencher une nouvelle recherche si l'utilisateur a déjà tapé quelque chose OU si mode exploration
  if (query.value.length >= 1 || volumeFilter.value > 0) {
    // Forcer le re-déclenchement du watch sur query
    const currentQuery = query.value
    query.value = ""
    setTimeout(() => { query.value = currentQuery }, 10)
  }
})


// --- 3. RECHERCHE COMPLÈTE ---
const performSearch = async () => {
  if (!query.value) return
  loading.value = true
  showSuggestions.value = false
  contextFilter.value = "all"

  await selectVillain(query.value, selectedBucket.value)

  if (selectedVillain.value) {
    updateDisplayedStats()
  }
  loading.value = false
}


const closeCard = () => {
  clearVillain()
  query.value = ""
}

// Normaliser une stat avancée ({pct, raw} ou nombre brut)
const norm = (stat) => {
  if (typeof stat === 'object' && stat !== null && 'pct' in stat) return stat
  return { pct: stat || 0, raw: '-' }
}

// Watch on selectedVillain to update stats when bucket changes
watch(selectedVillain, (newVal) => {
  if (newVal) updateDisplayedStats()
})
</script>

<template>
  <div class="p-3">

    <!-- ÉCRAN DE CHARGEMENT -->
    <div v-if="checkingAccess" class="text-center py-12">
      <div class="animate-spin text-4xl mb-4">⌛</div>
      <p class="text-slate-400 text-sm font-mono">Vérification de l'accès...</p>
    </div>

    <!-- 🔒 MESSAGE DE VERROUILLAGE (Give to Get) -->
    <div v-else-if="isLocked" class="text-center py-12">
      <div class="bg-gradient-to-br from-orange-500/20 to-red-500/20 border-2 border-orange-500/50 rounded-2xl p-8 max-w-2xl mx-auto">
        <div class="text-6xl mb-6 filter drop-shadow-[0_0_20px_rgba(249,115,22,0.5)]">
          <Lock :size="64" class="text-orange-400 mx-auto" />
        </div>
        <h2 class="text-3xl font-black text-white mb-4 tracking-tight">
          🔒 INITIALISATION REQUISE
        </h2>
        <p class="text-slate-300 text-base mb-6 leading-relaxed">
          Pour accéder à la base de données <span class="text-unibet-green font-bold">Poker Ghost</span>,
          vous devez d'abord synchroniser votre historique de mains.
        </p>
        <div class="bg-slate-900/70 border border-slate-600 rounded-xl p-6 text-left space-y-3">
          <div class="flex items-start gap-3">
            <span class="text-orange-400 font-black text-lg">1.</span>
            <p class="text-slate-200 text-sm">Ouvrez une table sur <span class="font-bold text-white">Unibet.fr</span></p>
          </div>
          <div class="flex items-start gap-3">
            <span class="text-orange-400 font-black text-lg">2.</span>
            <p class="text-slate-200 text-sm">Lancez l'extension <span class="font-bold text-white">Poker Ghost</span> dans Chrome</p>
          </div>
          <div class="flex items-start gap-3">
            <span class="text-orange-400 font-black text-lg">3.</span>
            <p class="text-slate-200 text-sm">Cliquez sur <span class="font-bold text-white">"Historique"</span> dans le logiciel Unibet</p>
          </div>
          <div class="flex items-start gap-3">
            <span class="text-orange-400 font-black text-lg">4.</span>
            <p class="text-slate-200 text-sm">Attendez la synchronisation puis <span class="font-bold text-white">rechargez cette page</span></p>
          </div>
        </div>
        <div class="mt-6 text-xs text-slate-500 font-mono">
          "Give to Get" - Contribuez pour accéder aux données partagées
        </div>
      </div>
    </div>

    <!-- RECHERCHE NORMALE (Déverrouillée) -->
    <div v-else>
      <!-- HEADER -->
      <div class="flex gap-2 relative mb-4">
      <div ref="searchContainer" class="relative flex-1">
        <input v-model="query" @keyup.enter="performSearch" @focus="onInputFocus" type="text" placeholder="Pseudo du joueur..."
          class="w-full bg-slate-900 border border-slate-600 text-white rounded-lg py-3 px-4 focus:outline-none focus:border-unibet-green transition-colors font-mono uppercase"
        />
        <div v-if="showSuggestions"
             @scroll="onSuggestionsScroll"
             class="absolute w-full bg-slate-800 border border-slate-600 rounded-b-lg mt-1 z-[100] max-h-60 overflow-y-auto shadow-2xl">
          <!-- INDICATEUR DE CHARGEMENT INITIAL -->
          <div v-if="searchingAutocomplete && suggestions.length === 0" class="px-4 py-3 text-center text-slate-400 text-sm flex items-center justify-center gap-2">
            <span class="animate-spin">⌛</span>
            <span>Recherche...</span>
          </div>
          <!-- RÉSULTATS -->
          <div v-else-if="suggestions.length > 0">
            <!-- EN-TÊTE AVEC TOTAL -->
            <div class="sticky top-0 bg-slate-900 border-b border-slate-600 px-4 py-2 text-xs text-slate-400 font-bold flex justify-between items-center z-10">
              <span>{{ totalResults }} joueur{{ totalResults > 1 ? 's' : '' }} trouvé{{ totalResults > 1 ? 's' : '' }}</span>
              <span v-if="volumeFilter > 0" class="text-unibet-green">{{ volumeFilter }}+ mains</span>
            </div>

            <!-- LISTE DES SUGGESTIONS -->
            <div v-for="name in suggestions" :key="name" @click="selectSuggestion(name)"
                 class="px-4 py-2 hover:bg-slate-700 cursor-pointer text-slate-200 border-b border-slate-700/50 flex gap-2 last:border-0 items-center">
              <User :size="14" class="text-slate-500"/> {{ name }}
            </div>

            <!-- INDICATEUR DE CHARGEMENT "LOAD MORE" -->
            <div v-if="loadingMore" class="px-4 py-3 text-center text-slate-400 text-xs flex items-center justify-center gap-2 border-t border-slate-700">
              <span class="animate-spin">⌛</span>
              <span>Chargement...</span>
            </div>

            <!-- FIN DE LA LISTE -->
            <div v-else-if="!hasMore" class="px-4 py-2 text-center text-slate-500 text-xs italic border-t border-slate-700">
              Fin de la liste
            </div>
          </div>
          <!-- AUCUN RÉSULTAT -->
          <div v-else class="px-4 py-3 text-center text-slate-500 text-sm italic">
            Aucun joueur trouvé avec {{ volumeFilter === 0 ? 'ce pseudo' : `${volumeFilter}+ mains` }}
          </div>
        </div>
      </div>
      <button @click="performSearch" :disabled="isVillainLoading" class="bg-unibet-green hover:bg-green-400 text-black font-bold py-2 px-3 rounded-lg transition-colors flex items-center gap-1 text-xs flex-shrink-0">
        <Search v-if="!isVillainLoading" :size="14" /><span v-else class="animate-spin text-xs">⌛</span>
        <span class="hidden sm:inline">GO</span>
      </button>
    </div>

    <!-- STACK DEPTH FILTER (only when villain selected) -->
    <div v-if="selectedVillain" class="mt-6 mb-4">
      <StackBucketSelector />
    </div>

    <!-- FILTRES DE VOLUME (CLEAN DATABASE) -->
    <div class="mt-3 pb-3 border-b border-slate-700">
      <div class="text-[10px] text-slate-500 font-bold uppercase tracking-wider mb-2">Volume minimum</div>
      <div class="grid grid-cols-4 gap-1">
        <button
          @click="volumeFilter = 0"
          :class="[
            'px-1 py-1.5 rounded text-[10px] font-bold transition-all duration-200 uppercase text-center',
            volumeFilter === 0
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">Tous</button>
        <button
          @click="volumeFilter = 50"
          :class="[
            'px-1 py-1.5 rounded text-[10px] font-bold transition-all duration-200 uppercase text-center',
            volumeFilter === 50
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">50+</button>
        <button
          @click="volumeFilter = 200"
          :class="[
            'px-1 py-1.5 rounded text-[10px] font-bold transition-all duration-200 uppercase text-center',
            volumeFilter === 200
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">200+</button>
        <button
          @click="volumeFilter = 500"
          :class="[
            'px-1 py-1.5 rounded text-[10px] font-bold transition-all duration-200 uppercase text-center',
            volumeFilter === 500
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">500+</button>
      </div>
    </div>

    <!-- FICHE JOUEUR -->
    <div v-if="selectedVillain" class="mt-4 animate-fade-in-up">
      <div class="relative bg-slate-900 border border-slate-600 rounded-xl p-3 shadow-2xl">
        <button @click="closeCard" class="absolute top-4 right-4 text-slate-500 hover:text-white"><X :size="20" /></button>

        <!-- ── Joueur identity header ── -->
        <div class="mb-4 pr-7">
          <!-- Ligne 1 : Tag + Nom (côte à côte) -->
          <div class="flex items-center gap-2 min-w-0">
            <span
              class="px-2.5 py-0.5 rounded text-[10px] font-black uppercase tracking-wide flex-shrink-0 border"
              :style="{
                backgroundColor: selectedVillain.color,
                borderColor: selectedVillain.color,
                color: ['#f59e0b', '#34d399', '#10b981'].includes(selectedVillain.color) ? '#000' : '#fff'
              }"
            >{{ selectedVillain.tag }}</span>
            <h3 class="text-xl font-black text-white tracking-tight truncate">{{ selectedVillain.name }}</h3>
          </div>
          <!-- Ligne 2 : séparateur + Mains count H2N style -->
          <div class="flex items-center gap-2 mt-2">
            <div class="h-px flex-1 bg-slate-700/50"></div>
            <span class="text-sm text-neon-cyan font-mono font-bold tracking-wider">
              {{ currentStats.hands.toLocaleString('fr-FR') }} MAINS
            </span>
            <div class="h-px flex-1 bg-slate-700/50"></div>
          </div>
        </div>

        <!-- ⚠️ AVERTISSEMENT SAMPLE SIZE -->
        <div v-if="currentStats && currentStats.hands > 0 && currentStats.hands < 20" class="mb-4 bg-orange-500/10 border border-orange-500/30 rounded-lg p-3 flex items-center gap-2">
          <span class="text-orange-400 text-xs font-bold">⚠️ ÉCHANTILLON FAIBLE</span>
          <span class="text-orange-300 text-xs">{{ currentStats.hands }} mains - Statistiques peu fiables</span>
        </div>

        <!-- 🎯 FILTRES DE CONTEXTE -->
        <div v-if="selectedVillain.stats_3m && selectedVillain.stats_hu" class="mb-4 grid grid-cols-3 gap-1.5 pb-4 border-b border-slate-700">
          <button
            @click="contextFilter = 'all'"
            :class="[
              'px-1 py-2 rounded-lg font-black transition-all duration-200 uppercase tracking-wide',
              contextFilter === 'all'
                ? 'bg-unibet-green text-black shadow-lg shadow-green-500/40'
                : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            ]">
            <div class="flex flex-col items-center gap-0.5">
              <span class="text-xs">📊 GLOBAL</span>
              <span class="font-mono text-[11px] text-white/70">{{ selectedVillain.hands || 0 }}</span>
            </div>
          </button>
          <button
            @click="contextFilter = '3m'"
            :disabled="!selectedVillain.stats_3m?.hands || selectedVillain.stats_3m.hands === 0"
            :class="[
              'px-1 py-2 rounded-lg font-black transition-all duration-200 uppercase tracking-wide',
              contextFilter === '3m'
                ? 'bg-blue-500 text-white shadow-lg shadow-blue-500/40'
                : selectedVillain.stats_3m?.hands === 0
                  ? 'bg-slate-800 text-slate-600 cursor-not-allowed opacity-40'
                  : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            ]">
            <div class="flex flex-col items-center gap-0.5">
              <span class="text-xs">🎯 3-MAX</span>
              <span class="font-mono text-[11px] text-white/70">{{ selectedVillain.stats_3m?.hands || 0 }}</span>
            </div>
          </button>
          <button
            @click="contextFilter = 'hu'"
            :disabled="!selectedVillain.stats_hu?.hands || selectedVillain.stats_hu.hands === 0"
            :class="[
              'px-1 py-2 rounded-lg font-black transition-all duration-200 uppercase tracking-wide',
              contextFilter === 'hu'
                ? 'bg-purple-500 text-white shadow-lg shadow-purple-500/40'
                : selectedVillain.stats_hu?.hands === 0
                  ? 'bg-slate-800 text-slate-600 cursor-not-allowed opacity-40'
                  : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            ]">
            <div class="flex flex-col items-center gap-0.5">
              <span class="text-xs">🔥 HU</span>
              <span class="font-mono text-[11px] text-white/70">{{ selectedVillain.stats_hu?.hands || 0 }}</span>
            </div>
          </button>
        </div>

        <div class="flex flex-col gap-4">

              <!-- TITRE DYNAMIQUE DU CONTEXTE -->
              <div class="text-center py-2 bg-slate-800/50 rounded-lg border border-slate-700">
                <span class="text-xs font-black uppercase tracking-wider"
                      :class="{
                        'text-unibet-green': contextFilter === 'all',
                        'text-blue-400': contextFilter === '3m',
                        'text-purple-400': contextFilter === 'hu'
                      }">
                  {{ contextFilter === 'all' ? '📊 VUE GLOBALE (TOUS CONTEXTES)' :
                     contextFilter === '3m' ? '🎯 3-MAX UNIQUEMENT' :
                     '🔥 HEADS-UP UNIQUEMENT' }}
                </span>
              </div>

              <!-- V18: GRILLE PRINCIPALE HU - DEUX BLOCS AVEC SAMPLE SIZE -->
              <!-- En mode bucket : grille plate (pas de BTN/BB) -->
              <div v-if="contextFilter === 'hu' && selectedBucket !== null" class="grid grid-cols-2 gap-4">
                <div class="col-span-2 text-center py-2 bg-purple-900/20 border border-purple-500/30 rounded-lg">
                  <span class="text-xs text-purple-400 font-black uppercase tracking-wider">🔥 HEADS-UP — {{ selectedBucket }}</span>
                  <span class="text-xs text-slate-400 font-mono ml-3">{{ currentStats.hands }} mains</span>
                </div>
                <!-- Pas de données pour ce bucket -->
                <div v-if="currentStats.hands === 0" class="col-span-2 text-center py-6 text-slate-500 text-sm italic">
                  Aucune main HU enregistrée à cette profondeur de tapis
                </div>
                <template v-if="currentStats.hands > 0">
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                  <span class="text-xs text-green-400 font-black block uppercase mb-2">VPIP</span>
                  <span class="text-3xl font-black text-white block">{{ currentStats.vpip?.pct || 0 }}%</span>
                  <div class="mt-1"><span class="text-xs text-slate-300 font-mono block">{{ currentStats.vpip?.raw || '-' }}</span></div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                  <span class="text-xs text-red-400 font-black block uppercase mb-2">PFR</span>
                  <span class="text-3xl font-black text-white block">{{ currentStats.pfr?.pct || 0 }}%</span>
                  <div class="mt-1"><span class="text-xs text-slate-300 font-mono block">{{ currentStats.pfr?.raw || '-' }}</span></div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                  <span class="text-xs text-red-400 font-black block uppercase mb-2">3-BET</span>
                  <span class="text-3xl font-black text-white block">{{ currentStats.three_bet?.pct || 0 }}%</span>
                  <div class="mt-1"><span class="text-xs text-slate-300 font-mono block">{{ currentStats.three_bet?.raw || '-' }}</span></div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                  <span class="text-xs text-red-400 font-black block uppercase mb-2">AF</span>
                  <span class="text-3xl font-black text-white block">{{ currentStats.af?.pct || 0 }}</span>
                  <div class="mt-1"><span class="text-xs text-slate-300 font-mono block">{{ currentStats.af?.raw || '-' }}</span></div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                  <span class="text-xs text-blue-400 font-black block uppercase mb-2">C-BET FLOP</span>
                  <span class="text-3xl font-black text-white block">{{ currentStats.cbet?.pct || 0 }}%</span>
                  <div class="mt-1"><span class="text-xs text-slate-300 font-mono block">{{ currentStats.cbet?.raw || '-' }}</span></div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                  <span class="text-xs text-blue-400 font-black block uppercase mb-2">FOLD TO C-BET</span>
                  <span class="text-3xl font-black text-white block">{{ currentStats.fold_to_cbet?.pct || 0 }}%</span>
                  <div class="mt-1"><span class="text-xs text-slate-300 font-mono block">{{ currentStats.fold_to_cbet?.raw || '-' }}</span></div>
                </div>
                </template>
              </div>

              <!-- GRILLE NORMALE (NON-HU) - V18: Sample Size enrichi -->
              <div v-else-if="contextFilter !== 'hu'" class="grid grid-cols-2 gap-4">
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700 relative overflow-hidden">
                    <span class="text-xs text-green-400 font-black block uppercase mb-2">VPIP</span>
                    <span class="text-3xl font-black block" :class="currentStats.vpip?.pct > 50 ? 'text-green-400' : 'text-white'">{{ currentStats.vpip?.pct || 0 }}%</span>
                    <div class="mt-1">
                      <span class="text-xs text-slate-300 font-mono block">{{ currentStats.vpip?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-red-400 font-black block uppercase mb-2">PFR</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.pfr?.pct || 0 }}%</span>
                    <div class="mt-1">
                      <span class="text-xs text-slate-300 font-mono block">{{ currentStats.pfr?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-red-400 font-black block uppercase mb-2">3-BET</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.three_bet?.pct || 0 }}%</span>
                    <div class="mt-1">
                      <span class="text-xs text-slate-300 font-mono block">{{ currentStats.three_bet?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-red-400 font-black block uppercase mb-2">AGRESSION (AF)</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.af?.pct || 0 }}</span>
                    <div class="mt-1">
                      <span class="text-xs text-slate-300 font-mono block">{{ currentStats.af?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-blue-400 font-black block uppercase mb-2">C-BET FLOP</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.cbet?.pct || 0 }}%</span>
                    <div class="mt-1">
                      <span class="text-xs text-slate-300 font-mono block">{{ currentStats.cbet?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-blue-400 font-black block uppercase mb-2">FOLD TO C-BET</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.fold_to_cbet?.pct || 0 }}%</span>
                    <div class="mt-1">
                      <span class="text-xs text-slate-300 font-mono block">{{ currentStats.fold_to_cbet?.raw || '-' }}</span>
                    </div>
                </div>
              </div>

              <!-- ── STATS AVANCÉES (mode bucket uniquement) ── -->
              <template v-if="selectedBucket !== null">

                <!-- Carte 1 : AGRESSION PRÉFLOP -->
                <div class="bg-gradient-to-br from-pink-900/20 to-red-900/10 border border-neon-pink/20 rounded-xl p-3">
                  <div class="text-[10px] font-black uppercase tracking-widest text-neon-pink mb-2.5">⚔️ AGRESSION PRÉFLOP</div>
                  <div class="grid grid-cols-3 gap-2">
                    <div class="bg-black/30 rounded-lg p-2 text-center border border-slate-700/50">
                      <div class="text-[9px] font-black uppercase text-neon-pink mb-1">3-BET</div>
                      <div class="text-lg font-black text-white leading-none">{{ currentStats.three_bet?.pct || 0 }}<span class="text-[9px] text-white/60">%</span></div>
                      <div class="text-[9px] text-slate-500 font-mono mt-0.5">{{ currentStats.three_bet?.raw || '—' }}</div>
                    </div>
                    <div class="bg-black/30 rounded-lg p-2 text-center border border-slate-700/50">
                      <div class="text-[9px] font-black uppercase text-neon-pink mb-1">OPEN SH</div>
                      <div class="text-lg font-black text-white leading-none">{{ currentStats.open_shove?.pct || 0 }}<span class="text-[9px] text-white/60">%</span></div>
                      <div class="text-[9px] text-slate-500 font-mono mt-0.5">{{ currentStats.open_shove?.raw || '—' }}</div>
                    </div>
                    <div class="bg-black/30 rounded-lg p-2 text-center border border-slate-700/50">
                      <div class="text-[9px] font-black uppercase text-neon-pink mb-1">ISO SH</div>
                      <div class="text-lg font-black text-white leading-none">{{ currentStats.iso_shove?.pct || 0 }}<span class="text-[9px] text-white/60">%</span></div>
                      <div class="text-[9px] text-slate-500 font-mono mt-0.5">{{ currentStats.iso_shove?.raw || '—' }}</div>
                    </div>
                  </div>
                </div>

                <!-- Carte 2 : DÉFENSE POSTFLOP -->
                <div class="bg-gradient-to-br from-purple-900/20 to-slate-900/50 border border-neon-purple/20 rounded-xl p-3">
                  <div class="text-[10px] font-black uppercase tracking-widest text-neon-purple mb-2.5">🛡️ DÉFENSE POSTFLOP</div>
                  <div class="grid grid-cols-3 gap-2">
                    <div class="bg-black/30 rounded-lg p-2 text-center border border-slate-700/50">
                      <div class="text-[9px] font-black uppercase text-neon-purple mb-1">XR FLOP</div>
                      <div class="text-lg font-black text-white leading-none">{{ currentStats.xr_flop?.pct || 0 }}<span class="text-[9px] text-white/60">%</span></div>
                      <div class="text-[9px] text-slate-500 font-mono mt-0.5">{{ currentStats.xr_flop?.raw || '—' }}</div>
                    </div>
                    <div class="bg-black/30 rounded-lg p-2 text-center border border-slate-700/50">
                      <div class="text-[9px] font-black uppercase text-neon-cyan mb-1">FOLD XR</div>
                      <div class="text-lg font-black text-white leading-none">{{ currentStats.fold_vs_xr_flop?.pct || 0 }}<span class="text-[9px] text-white/60">%</span></div>
                      <div class="text-[9px] text-slate-500 font-mono mt-0.5">{{ currentStats.fold_vs_xr_flop?.raw || '—' }}</div>
                    </div>
                    <div class="bg-black/30 rounded-lg p-2 text-center border border-slate-700/50">
                      <div class="text-[9px] font-black uppercase text-blue-400 mb-1">C-BET</div>
                      <div class="text-lg font-black text-white leading-none">{{ currentStats.cbet?.pct || 0 }}<span class="text-[9px] text-white/60">%</span></div>
                      <div class="text-[9px] text-slate-500 font-mono mt-0.5">{{ currentStats.cbet?.raw || '—' }}</div>
                    </div>
                  </div>
                </div>

              </template>

              <!-- REPORTS TABLE — position breakdown + stats avancées -->
              <ReportsTable
                :villain="selectedVillain"
                :context="contextFilter"
                :bucket="selectedBucket"
              />

        </div>
      </div>
    </div>

    </div><!-- Fin RECHERCHE NORMALE -->

  </div>
</template>
