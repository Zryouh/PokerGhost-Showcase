import { ref, computed } from 'vue'

/**
 * Ghost Replayer — State machine composable
 * Transforms a linear action list into pre-computed snapshots for visual replay.
 */
export function useHandTimeline({ players, actions, board, hero_cards, showdown_hands, bb_value, button_seat, villain_stats }) {
  const states = ref([])
  const currentIndex = ref(0)
  const isPlaying = ref(false)
  const speed = ref(1) // 1x, 2x, 3x
  let playInterval = null

  // Parse hero cards into [c1, c2] — fallback to showdown_hands if hero_cards is null
  let heroCards = hero_cards
    ? [hero_cards.slice(0, 2), hero_cards.slice(2, 4)]
    : null

  if (!heroCards && showdown_hands) {
    const heroPlayer = (players || []).find(p => p.is_hero)
    if (heroPlayer && showdown_hands[heroPlayer.name]) {
      const hc = showdown_hands[heroPlayer.name]
      if (hc && hc.length >= 4) {
        heroCards = [hc.slice(0, 2), hc.slice(2, 4)]
      }
    }
  }

  // Parse showdown hands into {name: [c1, c2]}
  const showdownMap = {}
  if (showdown_hands) {
    for (const [name, cards] of Object.entries(showdown_hands)) {
      if (cards && cards.length >= 4) {
        showdownMap[name] = [cards.slice(0, 2), cards.slice(2, 4)]
      }
    }
  }

  // Build board cards array for each street
  const boardAtStreet = {
    PREFLOP: [],
    FLOP: board?.flop || [],
    TURN: [...(board?.flop || []), ...(board?.turn ? [board.turn] : [])],
    RIVER: [...(board?.flop || []), ...(board?.turn ? [board.turn] : []), ...(board?.river ? [board.river] : [])]
  }

  function buildStates() {
    const result = []

    // Phase 1 — tracking accumulators
    const potByStreetAccum = { PREFLOP: 0, FLOP: 0, TURN: 0, RIVER: 0 }
    const streetStartIdx = { PREFLOP: 0, FLOP: null, TURN: null, RIVER: null }
    const startingStackByName = {}
    for (const p of players || []) {
      startingStackByName[p.name] = p.stack
    }

    // State 0: Initial state — all players with starting stacks
    const vilStats = villain_stats || {}
    const initialPlayers = (players || []).map(p => ({
      name: p.name,
      seat: p.seat,
      position: p.position,
      stack: p.stack,
      cards: p.is_hero && heroCards ? [...heroCards] : null,
      isHero: p.is_hero,
      isFolded: false,
      isAllIn: false,
      currentBet: 0,
      winnings: p.winnings || 0,
      lastAction: null,
      totalInvested: 0,
      hasActedThisStreet: false,
      vilStats: vilStats[p.name] || null
    }))

    result.push({
      index: 0,
      street: 'PREFLOP',
      pot: 0,
      board: [],
      players: initialPlayers,
      action: null,
      isTerminal: false,
      potByStreet: { PREFLOP: 0, FLOP: 0, TURN: 0, RIVER: 0 },
      potOdds: null,
      streetStartIndex: { PREFLOP: 0, FLOP: null, TURN: null, RIVER: null },
      maxBetThisStreet: 0,
      amountToCall: 0
    })

    let currentStreet = 'PREFLOP'

    for (let i = 0; i < actions.length; i++) {
      const act = actions[i]
      const prev = result[result.length - 1]

      // Deep clone previous state (vilStats is immutable, spread is sufficient)
      const newPlayers = prev.players.map(p => ({ ...p, cards: p.cards ? [...p.cards] : null, vilStats: p.vilStats }))
      let newPot = prev.pot
      let newBoard = [...prev.board]

      // Street change: reveal board cards, reset currentBet + per-player street tracking
      const actStreet = (act.street || '').toUpperCase()
      if (actStreet && actStreet !== currentStreet) {
        currentStreet = actStreet
        newBoard = boardAtStreet[currentStreet] || newBoard
        streetStartIdx[currentStreet] = result.length
        for (const p of newPlayers) {
          p.currentBet = 0
          p.lastAction = null
          p.hasActedThisStreet = false
        }
      }

      // Find the acting player
      const playerIdx = newPlayers.findIndex(p => p.name === act.player)
      if (playerIdx === -1) {
        // Unknown player, skip
        continue
      }

      const player = newPlayers[playerIdx]
      const move = (act.move || '').toUpperCase()
      const amount = act.amount || 0

      if (move === 'FOLD') {
        player.isFolded = true
      } else if (move === 'CHECK') {
        // No money movement
      } else if (move === 'CALL') {
        const toCall = Math.min(amount, player.stack)
        player.stack -= toCall
        player.currentBet += toCall
        newPot += toCall
      } else if (move === 'BET' || move === 'POST') {
        const toBet = Math.min(amount, player.stack)
        player.stack -= toBet
        player.currentBet += toBet
        newPot += toBet
      } else if (move === 'RAISE') {
        // amount is the "raise TO" total — deduct difference from what's already bet
        const totalBet = amount
        const additional = Math.min(totalBet - player.currentBet, player.stack)
        if (additional > 0) {
          player.stack -= additional
          player.currentBet += additional
          newPot += additional
        }
      } else if (move === 'ALL-IN') {
        player.isAllIn = true
        const totalBet = amount
        const additional = Math.min(totalBet - player.currentBet, player.stack)
        if (additional > 0) {
          player.stack -= additional
          player.currentBet += additional
          newPot += additional
        } else {
          // If amount=0 or less than currentBet, just shove remaining stack
          newPot += player.stack
          player.currentBet += player.stack
          player.stack = 0
        }
      }

      // Phase 1 — per-snapshot enrichment
      const potDelta = newPot - prev.pot
      potByStreetAccum[currentStreet] += potDelta

      player.totalInvested = startingStackByName[act.player] - player.stack
      player.lastAction = { move: act.move, amount }
      if (move !== 'POST') {
        player.hasActedThisStreet = true
      }

      // Pot odds: what odds did the acting player face?
      const prevMaxBet = Math.max(0, ...prev.players.filter(p => !p.isFolded).map(p => p.currentBet))
      const playerPrevBet = prev.players.find(p => p.name === act.player)?.currentBet || 0
      const amountToCall = Math.max(0, prevMaxBet - playerPrevBet)
      const potOdds = amountToCall > 0
        ? Math.round((amountToCall / (prev.pot + amountToCall)) * 1000) / 10
        : null

      const maxBetThisStreet = Math.max(0, ...newPlayers.filter(p => !p.isFolded).map(p => p.currentBet))

      result.push({
        index: result.length,
        street: currentStreet,
        pot: Math.round(newPot * 100) / 100,
        board: newBoard,
        players: newPlayers,
        action: { player: act.player, move: act.move, amount },
        isTerminal: false,
        potByStreet: { ...potByStreetAccum },
        potOdds,
        streetStartIndex: { ...streetStartIdx },
        maxBetThisStreet,
        amountToCall
      })
    }

    // If no actions, mark initial state as terminal
    if (result.length === 1) {
      result[0].isTerminal = true
    }

    // Synthetic SHOWDOWN state — reveal all showdown hands
    const hasShowdown = Object.keys(showdownMap).length > 0
    if (hasShowdown && result.length > 1) {
      const lastState = result[result.length - 1]
      const sdPlayers = lastState.players.map(p => {
        const clone = { ...p, cards: p.cards ? [...p.cards] : null }
        if (showdownMap[p.name]) {
          clone.cards = showdownMap[p.name]
        }
        return clone
      })
      const fullBoard = boardAtStreet['RIVER'] && boardAtStreet['RIVER'].length
        ? boardAtStreet['RIVER']
        : lastState.board

      streetStartIdx['SHOWDOWN'] = result.length
      result.push({
        index: result.length,
        street: 'SHOWDOWN',
        pot: lastState.pot,
        board: fullBoard,
        players: sdPlayers,
        action: null,
        isTerminal: true,
        potByStreet: { ...lastState.potByStreet },
        potOdds: null,
        streetStartIndex: { ...streetStartIdx },
        maxBetThisStreet: 0,
        amountToCall: 0
      })
    } else if (result.length > 1) {
      // No showdown — mark last action state as terminal
      result[result.length - 1].isTerminal = true
    }

    states.value = result
    console.log(`[Replayer] buildStates: ${result.length} snapshots built`, result[0])
  }

  function next() {
    if (currentIndex.value < states.value.length - 1) {
      currentIndex.value++
    } else {
      pause()
    }
  }

  function prev() {
    if (currentIndex.value > 0) {
      currentIndex.value--
    }
  }

  function goTo(i) {
    currentIndex.value = Math.max(0, Math.min(i, states.value.length - 1))
  }

  function getIntervalMs() {
    if (speed.value === 3) return 400
    if (speed.value === 2) return 700
    return 1000
  }

  function play() {
    if (currentIndex.value >= states.value.length - 1) {
      currentIndex.value = 0
    }
    isPlaying.value = true
    playInterval = setInterval(() => {
      if (currentIndex.value < states.value.length - 1) {
        currentIndex.value++
      } else {
        pause()
      }
    }, getIntervalMs())
  }

  function pause() {
    isPlaying.value = false
    if (playInterval) {
      clearInterval(playInterval)
      playInterval = null
    }
  }

  function setSpeed(s) {
    speed.value = s
    if (isPlaying.value) {
      pause()
      play()
    }
  }

  const currentState = computed(() => states.value[currentIndex.value] || null)
  const totalSteps = computed(() => states.value.length)

  // Phase 1 — street navigation
  const streetStartMap = computed(() => {
    const last = states.value[states.value.length - 1]
    return last?.streetStartIndex || { PREFLOP: 0, FLOP: null, TURN: null, RIVER: null, SHOWDOWN: null }
  })

  function jumpToStreet(street) {
    const idx = streetStartMap.value[street]
    if (idx != null) { pause(); goTo(idx) }
  }

  // Build on init
  buildStates()

  return {
    states,
    currentIndex,
    currentState,
    totalSteps,
    isPlaying,
    speed,
    next,
    prev,
    goTo,
    play,
    pause,
    setSpeed,
    streetStartMap,
    jumpToStreet
  }
}
