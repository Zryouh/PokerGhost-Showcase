<script setup>
import { ref, watch, onMounted, onUnmounted } from 'vue'
import api from '../api'
import { Search, User, X, TrendingUp, BarChart2, Target, Save, StickyNote, Check, Lock } from 'lucide-vue-next'

// --- ETAT ---
const query = ref("")
const suggestions = ref([])
const showSuggestions = ref(false)
const selectedVillain = ref(null)
const villainGraph = ref([])
const loading = ref(false)
const searchingAutocomplete = ref(false) // 🔥 NOUVEAU : Indicateur de recherche en cours

// 🚀 INFINITE SCROLL
const currentSkip = ref(0)
const totalResults = ref(0)
const hasMore = ref(false)
const loadingMore = ref(false)

// V12: Filtre de contexte (Tous, HU, 3-Max)
const contextFilter = ref("all") // "all" | "hu" | "3m"
const currentStats = ref({
  hands: 0, vpip: 0, pfr: 0, three_bet: 0, af: 0, cbet: 0, fold_to_cbet: 0
}) // Stats affichées selon le filtre

// V13: Filtre de volume (Clean Database)
const volumeFilter = ref(50) // Par défaut 50+ mains pour qualité optimale

// Etats pour la note
const userNote = ref("")
const noteSaving = ref(false)
const noteSaved = ref(false)

// Drapeau pour empêcher la réouverture de la liste au clic
const isSelecting = ref(false)
// Drapeau : l'input est-il actuellement focus ?
const isInputFocused = ref(false)

// Référence pour la détection de clic extérieur
const searchContainer = ref(null)

// 🔒 VERROU D'INITIALISATION (Give to Get)
const isLocked = ref(true)  // Locked par défaut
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
    if (isInputFocused.value) showSuggestions.value = true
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
    const filterAtFocusTime = volumeFilter.value  // Snapshot pour détecter un changement de filtre
    searchingAutocomplete.value = true
    currentSkip.value = 0

    try {
      const res = await api.get(`/api/v1/villains/search?q=&min_hands=${volumeFilter.value}&skip=0&limit=50`)

      // Annuler si le filtre a changé (clic sur bouton volume) ou si l'input n'est plus focus
      if (volumeFilter.value !== filterAtFocusTime || !isInputFocused.value) return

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

// V13: Setter explicite pour le filtre de volume — ferme le dropdown immédiatement et synchronement
const setVolumeFilter = (value) => {
  showSuggestions.value = false
  isInputFocused.value = false
  volumeFilter.value = value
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
    // HEADS-UP : Stocker les stats séparées BTN/BB
    currentStats.value = {
      hands: v.stats_hu.hands || 0,
      vpip: normalize(v.stats_hu.vpip),
      pfr: normalize(v.stats_hu.pfr),
      three_bet: normalize(v.stats_hu.three_bet),
      af: normalize(v.stats_hu.af),
      cbet: normalize(v.stats_hu.cbet),
      fold_to_cbet: normalize(v.stats_hu.fold_to_cbet),
      // V13: Stats séparées par position en HU
      btn: {
        hands: v.stats_hu.btn?.hands || 0,
        vpip: normalize(v.stats_hu.btn?.vpip),
        pfr: normalize(v.stats_hu.btn?.pfr),
        limp: normalize(v.stats_hu.btn?.limp),
        af: normalize(v.stats_hu.btn?.af),
        cbet: normalize(v.stats_hu.btn?.cbet),
        fold_to_cbet: normalize(v.stats_hu.btn?.fold_to_cbet),
      },
      bb: {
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
}

// V12: Watch sur le filtre pour mettre à jour l'affichage
watch(contextFilter, updateDisplayedStats)

// V13: Watch sur le filtre de volume — met à jour les suggestions sans ouvrir la dropdown
watch(volumeFilter, async () => {
  showSuggestions.value = false  // Toujours fermer la dropdown au changement de filtre
  currentSkip.value = 0
  suggestions.value = []
  totalResults.value = 0
  hasMore.value = false

  if (query.value.length < 1 && volumeFilter.value === 0) return

  try {
    const res = await api.get(`/api/v1/villains/search?q=${query.value}&min_hands=${volumeFilter.value}&skip=0&limit=50`)
    if (res.data.results && Array.isArray(res.data.results)) {
      suggestions.value = res.data.results.map(v => v.name)
      totalResults.value = res.data.total
      hasMore.value = res.data.has_more
      // Ne JAMAIS modifier showSuggestions ici — c'est à l'utilisateur d'ouvrir la dropdown
    }
  } catch (e) {
    // Silencieux
  }
})

// --- 3. RECHERCHE COMPLÈTE ---
const performSearch = async () => {
  if (!query.value) return

  loading.value = true
  showSuggestions.value = false
  selectedVillain.value = null
  villainGraph.value = []
  contextFilter.value = "all" // Reset au filtre par défaut

  try {
    // A. Profil
    const resProfile = await api.get(`/api/v1/villains/profile/${query.value}`)
    if (resProfile.data.error) {
      alert("Joueur introuvable.")
      return
    }
    selectedVillain.value = resProfile.data
    userNote.value = resProfile.data.note || ""
    updateDisplayedStats() // V12: Calculer les stats à afficher 

    // B. Graphique - Limité aux 100 dernières mains pour lisibilité
    const resGraph = await api.get(`/api/v1/villains/graph/${query.value}`)
    if (resGraph.data.data && resGraph.data.data.length > 0) {
        // On garde les 100 dernières mains (les plus récentes)
        const rawData = resGraph.data.data
        const limitedData = rawData.slice(-100)
        villainGraph.value = [{ name: 'Stack', data: limitedData }]
    }

  } catch (e) {
    // Erreur silencieuse
  } finally {
    loading.value = false
  }
}

// --- 4. SAUVEGARDE NOTE ---
const saveNote = async () => {
    if(!selectedVillain.value) return
    noteSaving.value = true
    noteSaved.value = false
    try {
        await api.post(`/api/v1/villains/${selectedVillain.value.name}/note`, { note: userNote.value })
        noteSaved.value = true
        setTimeout(() => { noteSaved.value = false }, 2000)
    } catch(e) { 
        alert("Erreur lors de la sauvegarde") 
    } finally { 
        noteSaving.value = false 
    }
}

const closeCard = () => {
  selectedVillain.value = null
  query.value = ""
}

// Config Graphique - Stack du Villain au fil des mains jouées contre Hero
const chartOptions = {
  chart: {
    type: 'area',
    toolbar: { show: false },
    sparkline: { enabled: false },
    zoom: { enabled: false },
    fontFamily: 'ui-monospace, monospace'
  },
  dataLabels: { enabled: false },
  stroke: { curve: 'smooth', width: 2 },
  colors: ['#3b82f6'],
  fill: {
    type: 'gradient',
    gradient: { shadeIntensity: 1, opacityFrom: 0.5, opacityTo: 0.05, stops: [0, 100] }
  },
  markers: { size: 0, hover: { size: 6 } },
  xaxis: {
    labels: {
      show: true,
      style: { colors: '#64748b', fontSize: '11px', fontWeight: 600 },
      formatter: (val, index) => index % 20 === 0 ? '#' + (index + 1) : ''
    },
    axisBorder: { show: true, color: '#475569' },
    axisTicks: { show: false },
    title: {
      text: '100 DERNIÈRES MAINS',
      style: { color: '#94a3b8', fontSize: '11px', fontWeight: 700 }
    }
  },
  yaxis: {
    labels: {
      style: { colors: '#64748b', fontSize: '11px', fontWeight: 600 },
      formatter: (val) => val >= 1000 ? (val / 1000).toFixed(1) + 'K' : val.toFixed(0)
    },
    title: {
      text: 'STACK (CHIPS)',
      style: { color: '#64748b', fontSize: '10px', fontWeight: 700 }
    }
  },
  grid: {
    borderColor: '#334155',
    strokeDashArray: 3,
    xaxis: { lines: { show: false } },
    yaxis: { lines: { show: true } }
  },
  tooltip: {
    theme: 'dark',
    x: {
      formatter: (val, { dataPointIndex }) => 'Main #' + (dataPointIndex + 1)
    },
    y: {
      formatter: (val) => val.toLocaleString('fr-FR') + ' chips',
      title: { formatter: () => 'Stack :' }
    }
  }
}
</script>

<template>
  <div class="bg-slate-800/50 border border-slate-700 rounded-2xl p-6 shadow-xl backdrop-blur-sm mb-8">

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
      <div class="flex gap-4 relative mb-8">
      <div ref="searchContainer" class="relative flex-1">
        <input v-model="query" @keyup.enter="performSearch" @focus="() => { isInputFocused.value = true; onInputFocus() }" @blur="isInputFocused.value = false" type="text" placeholder="Pseudo du joueur..."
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
      <button @click="performSearch" :disabled="loading" class="bg-unibet-green hover:bg-green-400 text-black font-bold py-3 px-6 rounded-lg transition-colors flex items-center gap-2">
        <Search v-if="!loading" :size="18" /><span v-else class="animate-spin">⌛</span> RECHERCHER
      </button>
    </div>

    <!-- FILTRES DE VOLUME (CLEAN DATABASE) -->
    <div class="flex items-center gap-3 mt-4 pb-4 border-b border-slate-700">
      <span class="text-xs text-slate-400 font-bold uppercase tracking-wide">Filtrer par volume:</span>
      <div class="flex gap-2">
        <button
          @click="setVolumeFilter(0)"
          :class="[
            'px-4 py-2 rounded-lg text-xs font-bold transition-all duration-200 uppercase',
            volumeFilter === 0
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">
          Tous
        </button>
        <button
          @click="setVolumeFilter(50)"
          :class="[
            'px-4 py-2 rounded-lg text-xs font-bold transition-all duration-200 uppercase',
            volumeFilter === 50
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">
          50+ mains
        </button>
        <button
          @click="setVolumeFilter(200)"
          :class="[
            'px-4 py-2 rounded-lg text-xs font-bold transition-all duration-200 uppercase',
            volumeFilter === 200
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">
          200+ mains
        </button>
        <button
          @click="setVolumeFilter(500)"
          :class="[
            'px-4 py-2 rounded-lg text-xs font-bold transition-all duration-200 uppercase',
            volumeFilter === 500
              ? 'bg-unibet-green text-black shadow-lg shadow-green-500/30'
              : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
          ]">
          500+ mains
        </button>
      </div>
      <span class="text-xs text-slate-500 ml-auto font-mono">
        {{ volumeFilter === 0 ? 'Tous les joueurs' : `Minimum ${volumeFilter} mains` }}
      </span>
    </div>

    <!-- FICHE JOUEUR -->
    <div v-if="selectedVillain" class="mt-8 animate-fade-in-up">
      <div class="relative bg-slate-900 border border-slate-600 rounded-xl p-6 shadow-2xl">
        <button @click="closeCard" class="absolute top-4 right-4 text-slate-500 hover:text-white"><X :size="20" /></button>

        <div class="flex items-center gap-4 mb-6">
            <div class="px-3 py-1 rounded-full text-xs font-bold border border-slate-800 uppercase shadow-lg"
                 :style="{ backgroundColor: selectedVillain.color, color: ['#f59e0b', '#34d399', '#10b981'].includes(selectedVillain.color) ? 'black' : 'white' }">
              {{ selectedVillain.tag }}
            </div>
            <h3 class="text-3xl font-black text-white tracking-tight">{{ selectedVillain.name }}</h3>
            <span class="text-sm text-slate-400 font-mono bg-slate-800 px-2 py-1 rounded border border-slate-700">{{ currentStats.hands }} Mains</span>
        </div>

        <!-- ⚠️ AVERTISSEMENT SAMPLE SIZE -->
        <div v-if="currentStats && currentStats.hands > 0 && currentStats.hands < 20" class="mb-4 bg-orange-500/10 border border-orange-500/30 rounded-lg p-3 flex items-center gap-2">
          <span class="text-orange-400 text-xs font-bold">⚠️ ÉCHANTILLON FAIBLE</span>
          <span class="text-orange-300 text-xs">{{ currentStats.hands }} mains - Statistiques peu fiables</span>
        </div>

        <!-- 🎯 FILTRES DE CONTEXTE -->
        <div v-if="selectedVillain.stats_3m && selectedVillain.stats_hu" class="mb-6 flex justify-center gap-3 pb-4 border-b border-slate-700">
          <button
            @click="contextFilter = 'all'"
            :class="[
              'px-8 py-3 rounded-lg font-black text-sm transition-all duration-200 uppercase tracking-wide',
              contextFilter === 'all'
                ? 'bg-unibet-green text-black shadow-xl shadow-green-500/50 scale-105'
                : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            ]">
            <span class="flex items-center gap-2">
              <span>📊</span>
              <span>TOUS</span>
              <span class="text-xs opacity-75">({{ selectedVillain.hands || 0 }})</span>
            </span>
          </button>
          <button
            @click="contextFilter = '3m'"
            :disabled="!selectedVillain.stats_3m?.hands || selectedVillain.stats_3m.hands === 0"
            :class="[
              'px-8 py-3 rounded-lg font-black text-sm transition-all duration-200 uppercase tracking-wide',
              contextFilter === '3m'
                ? 'bg-blue-500 text-white shadow-xl shadow-blue-500/50 scale-105'
                : selectedVillain.stats_3m?.hands === 0
                  ? 'bg-slate-800 text-slate-600 cursor-not-allowed opacity-40'
                  : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            ]">
            <span class="flex items-center gap-2">
              <span>🎯</span>
              <span>3-MAX</span>
              <span class="text-xs opacity-75">({{ selectedVillain.stats_3m?.hands || 0 }})</span>
            </span>
          </button>
          <button
            @click="contextFilter = 'hu'"
            :disabled="!selectedVillain.stats_hu?.hands || selectedVillain.stats_hu.hands === 0"
            :class="[
              'px-8 py-3 rounded-lg font-black text-sm transition-all duration-200 uppercase tracking-wide',
              contextFilter === 'hu'
                ? 'bg-purple-500 text-white shadow-xl shadow-purple-500/50 scale-105'
                : selectedVillain.stats_hu?.hands === 0
                  ? 'bg-slate-800 text-slate-600 cursor-not-allowed opacity-40'
                  : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            ]">
            <span class="flex items-center gap-2">
              <span>🔥</span>
              <span>HEADS-UP</span>
              <span class="text-xs opacity-75">({{ selectedVillain.stats_hu?.hands || 0 }})</span>
            </span>
          </button>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 gap-8">
            
            <!-- GAUCHE : STATS -->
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
              <div v-if="contextFilter === 'hu'" class="grid grid-cols-2 gap-4">

                <!-- BLOC BTN (Dealer / Small Blind) -->
                <div class="bg-gradient-to-br from-green-900/30 to-slate-800 p-4 rounded-xl border-2 border-green-500/50">
                  <div class="text-center mb-4">
                    <div class="text-2xl font-black text-green-400 tracking-wide">🎯 BOUTON (SB)</div>
                    <div class="text-xs text-slate-400 font-mono mt-1">{{ currentStats.btn?.hands || 0 }} mains</div>
                  </div>

                  <div class="grid grid-cols-2 gap-4">
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-green-400 font-black block uppercase mb-2">VPIP</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.btn?.vpip?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.btn?.vpip?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-red-400 font-black block uppercase mb-2">PFR</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.btn?.pfr?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.btn?.pfr?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-green-400 font-black block uppercase mb-2">LIMP</span>
                      <span class="text-3xl font-black text-green-300 block">{{ currentStats.btn?.limp?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.btn?.limp?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-red-400 font-black block uppercase mb-2">AF</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.btn?.af?.pct || 0 }}</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.btn?.af?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-blue-400 font-black block uppercase mb-2">C-BET</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.btn?.cbet?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.btn?.cbet?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-blue-400 font-black block uppercase mb-2">FOLD CB</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.btn?.fold_to_cbet?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.btn?.fold_to_cbet?.raw || '-' }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- BLOC BB (Big Blind) -->
                <div class="bg-gradient-to-br from-orange-900/30 to-slate-800 p-4 rounded-xl border-2 border-orange-500/50">
                  <div class="text-center mb-4">
                    <div class="text-2xl font-black text-orange-400 tracking-wide">🛡️ BIG BLIND</div>
                    <div class="text-xs text-slate-400 font-mono mt-1">{{ currentStats.bb?.hands || 0 }} mains</div>
                  </div>

                  <div class="grid grid-cols-2 gap-4">
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-green-400 font-black block uppercase mb-2">VPIP</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.bb?.vpip?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.bb?.vpip?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-red-400 font-black block uppercase mb-2">3-BET</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.bb?.three_bet?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.bb?.three_bet?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-blue-400 font-black block uppercase mb-2">FOLD STEAL</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.bb?.fold_vs_steal?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.bb?.fold_vs_steal?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-red-400 font-black block uppercase mb-2">AF</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.bb?.af?.pct || 0 }}</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.bb?.af?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-blue-400 font-black block uppercase mb-2">C-BET</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.bb?.cbet?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.bb?.cbet?.raw || '-' }}</span>
                      </div>
                    </div>
                    <div class="bg-slate-900/70 p-4 rounded-lg text-center">
                      <span class="text-xs text-green-400 font-black block uppercase mb-2">PFR</span>
                      <span class="text-3xl font-black text-white block">{{ currentStats.bb?.pfr?.pct || 0 }}%</span>
                      <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                        <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.bb?.pfr?.raw || '-' }}</span>
                      </div>
                    </div>
                  </div>
                </div>

              </div>

              <!-- GRILLE NORMALE (NON-HU) - V18: Sample Size enrichi -->
              <div v-else class="grid grid-cols-2 gap-4">
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700 relative overflow-hidden">
                    <span class="text-xs text-green-400 font-black block uppercase mb-2">VPIP</span>
                    <span class="text-3xl font-black block" :class="currentStats.vpip?.pct > 50 ? 'text-green-400' : 'text-white'">{{ currentStats.vpip?.pct || 0 }}%</span>
                    <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                      <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.vpip?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-red-400 font-black block uppercase mb-2">PFR</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.pfr?.pct || 0 }}%</span>
                    <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                      <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.pfr?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-red-400 font-black block uppercase mb-2">3-BET</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.three_bet?.pct || 0 }}%</span>
                    <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                      <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.three_bet?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-red-400 font-black block uppercase mb-2">AGRESSION (AF)</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.af?.pct || 0 }}</span>
                    <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                      <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.af?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-blue-400 font-black block uppercase mb-2">C-BET FLOP</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.cbet?.pct || 0 }}%</span>
                    <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                      <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.cbet?.raw || '-' }}</span>
                    </div>
                </div>
                <div class="bg-slate-800 p-4 rounded-lg text-center border border-slate-700">
                    <span class="text-xs text-blue-400 font-black block uppercase mb-2">FOLD TO C-BET</span>
                    <span class="text-3xl font-black text-white block">{{ currentStats.fold_to_cbet?.pct || 0 }}%</span>
                    <div class="bg-black/40 rounded px-2 py-0.5 mt-1">
                      <span class="text-xs text-white whitespace-nowrap block">{{ currentStats.fold_to_cbet?.raw || '-' }}</span>
                    </div>
                </div>
              </div>

              <!-- POSITIONS (MASQUÉ EN HU) - V18: Sample size enrichi -->
              <div v-if="contextFilter !== 'hu'" class="bg-slate-800/50 p-6 rounded-xl border border-slate-700">
                <div class="flex items-center gap-2 mb-6 text-base text-slate-300 font-bold uppercase">
                  <Target :size="20" /> Détail Par Position
                </div>

                <div class="grid gap-2 grid-cols-3">

                  <!-- COLONNE BOUTON -->
                  <div class="bg-slate-800 p-3 rounded-lg border border-slate-600 overflow-hidden flex flex-col gap-1">
                    <div class="text-lg text-green-400 font-black border-b border-slate-700 pb-2 mb-2 text-center">BTN</div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-green-400 font-bold uppercase">VPIP</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_btn.vpip?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_btn.vpip?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-red-400 font-bold uppercase">PFR</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_btn.pfr?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_btn.pfr?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-green-400 font-bold uppercase">LIMP</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-green-300 leading-none">{{ selectedVillain.pos_btn.limp?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_btn.limp?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-red-400 font-bold uppercase">AF</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_btn.af?.pct || 0 }}</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_btn.af?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-blue-400 font-bold uppercase">CB</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_btn.cbet?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_btn.cbet?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start">
                      <span class="text-[10px] text-blue-400 font-bold uppercase">FC</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_btn.fold_cb?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_btn.fold_cb?.raw || '-' }}</div>
                      </div>
                    </div>
                  </div>

                  <!-- COLONNE SMALL BLIND -->
                  <div class="bg-slate-800 p-3 rounded-lg border border-slate-600 overflow-hidden flex flex-col gap-1">
                    <div class="text-lg text-purple-400 font-black border-b border-slate-700 pb-2 mb-2 text-center">SB</div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-green-400 font-bold uppercase">VPIP</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_sb.vpip?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_sb.vpip?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-red-400 font-bold uppercase">PFR</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_sb.pfr?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_sb.pfr?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-green-400 font-bold uppercase">LIMP</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-green-300 leading-none">{{ selectedVillain.pos_sb.limp?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_sb.limp?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-red-400 font-bold uppercase">AF</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_sb.af?.pct || 0 }}</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_sb.af?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-blue-400 font-bold uppercase">CB</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_sb.cbet?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_sb.cbet?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start">
                      <span class="text-[10px] text-blue-400 font-bold uppercase">FC</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_sb.fold_cb?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_sb.fold_cb?.raw || '-' }}</div>
                      </div>
                    </div>
                  </div>

                  <!-- COLONNE BIG BLIND -->
                  <div class="bg-slate-800 p-3 rounded-lg border border-slate-600 overflow-hidden flex flex-col gap-1">
                    <div class="text-lg text-orange-400 font-black border-b border-slate-700 pb-2 mb-2 text-center">BB</div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-green-400 font-bold uppercase">VPIP</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_bb.vpip?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_bb.vpip?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-red-400 font-bold uppercase">PFR</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_bb.pfr?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_bb.pfr?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-green-400 font-bold uppercase">LIMP</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-green-300 leading-none">{{ selectedVillain.pos_bb.limp?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_bb.limp?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-red-400 font-bold uppercase">AF</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_bb.af?.pct || 0 }}</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_bb.af?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start border-b border-slate-800 pb-1 mb-1">
                      <span class="text-[10px] text-blue-400 font-bold uppercase">CB</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_bb.cbet?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_bb.cbet?.raw || '-' }}</div>
                      </div>
                    </div>

                    <div class="flex justify-between items-start">
                      <span class="text-[10px] text-blue-400 font-bold uppercase">FC</span>
                      <div class="flex flex-col items-end">
                        <div class="text-lg font-black text-white leading-none">{{ selectedVillain.pos_bb.fold_cb?.pct || 0 }}%</div>
                        <div class="text-[9px] text-white bg-black/40 px-1 rounded whitespace-nowrap mt-0.5">{{ selectedVillain.pos_bb.fold_cb?.raw || '-' }}</div>
                      </div>
                    </div>
                  </div>

                </div>
              </div>

            </div>

            <!-- DROITE : GRAPH + NOTES -->
            <div class="flex flex-col gap-4 h-full">
                <!-- GRAPHIQUE -->
                <div class="bg-slate-800/30 rounded-xl p-5 border border-slate-700 h-[250px] relative flex flex-col">
                    <div class="flex justify-between items-center mb-3">
                        <div class="text-sm text-slate-300 font-bold flex items-center gap-2">
                            <BarChart2 :size="18" class="text-unibet-green"/> ÉVOLUTION DU STACK
                        </div>
                        <div class="text-xs text-slate-500 bg-slate-800 px-2 py-1 rounded">
                            {{ villainGraph.length && villainGraph[0].data ? villainGraph[0].data.length : 0 }} mains
                        </div>
                    </div>
                    <p class="text-[10px] text-slate-500 mb-2 -mt-1">Stack du villain au cours des confrontations contre vous</p>
                    <div class="flex-grow relative h-full">
                        <apexchart v-if="villainGraph.length && villainGraph[0].data.length > 0" width="100%" height="100%" type="area" :options="chartOptions" :series="villainGraph" />
                        <div v-else class="absolute inset-0 flex items-center justify-center text-slate-600 text-sm italic">
                            Pas assez de données (min. 2 mains)
                        </div>
                    </div>
                </div>

                <!-- ZONE DE NOTES -->
                <div class="bg-yellow-500/10 border border-yellow-500/30 rounded-xl p-4 flex flex-col flex-grow min-h-[200px]">
                    <div class="flex justify-between items-center mb-2">
                        <span class="text-xs text-yellow-500 font-bold flex items-center gap-2">
                            <StickyNote :size="14"/> NOTES
                        </span>
                        
                        <button @click="saveNote" 
                                :disabled="noteSaving"
                                :class="[
                                  'text-xs px-3 py-1 rounded transition-all duration-300 flex items-center gap-1 font-bold',
                                  noteSaved 
                                    ? 'bg-green-500/20 text-green-400 border border-green-500/50' 
                                    : 'bg-yellow-600/20 hover:bg-yellow-600 text-yellow-500'
                                ]">
                            <Check v-if="noteSaved" :size="12" />
                            <Save v-else :size="12"/> 
                            {{ noteSaved ? 'RÉUSSI !' : (noteSaving ? '...' : 'SAVE') }}
                        </button>
                    </div>
                    <textarea v-model="userNote" 
                        class="w-full h-full bg-transparent text-yellow-100 text-sm focus:outline-none resize-none placeholder-yellow-500/30 font-mono"
                        placeholder="Ecrire une note sur ce joueur (ex: Bluff river, Passif preflop...)"></textarea>
                </div>
            </div>

        </div>
      </div>
    </div>

    </div><!-- Fin RECHERCHE NORMALE -->

  </div>
</template>