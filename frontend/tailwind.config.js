/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{vue,js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Legacy colors (preserved for compatibility)
        'unibet-green': '#10b981',
        'poker-dark': '#0f172a',
        'poker-card': '#1e293b',

        // Spectral V3 Palette (Cyber-Gothic)
        'spectral-bg': '#0a0e1a',       // Deeper black-blue background
        'spectral-surface': '#141828',  // Surface layer
        'spectral-border': '#1e2435',   // Subtle borders

        // Neon Spectrum
        'neon-green': '#00ff88',        // Primary (aggressive stats)
        'neon-cyan': '#00d4ff',         // Info (neutral stats)
        'neon-pink': '#ff0080',         // Danger (bluffs, leaks)
        'neon-purple': '#b800ff',       // Premium (value hands)
        'neon-gold': '#ffd700',         // Highlight (hero stats)
      },

      backgroundImage: {
        'spectral-glow': 'radial-gradient(circle at 50% 0%, rgba(0, 255, 136, 0.1), transparent 50%)',
        'glass-panel': 'linear-gradient(135deg, rgba(20, 24, 40, 0.7), rgba(10, 14, 26, 0.7))',
      },

      boxShadow: {
        'neon-green': '0 0 20px rgba(0, 255, 136, 0.5)',
        'neon-cyan': '0 0 20px rgba(0, 212, 255, 0.5)',
        'neon-pink': '0 0 20px rgba(255, 0, 128, 0.5)',
        'neon-purple': '0 0 20px rgba(184, 0, 255, 0.5)',
        'neon-gold': '0 0 20px rgba(255, 215, 0, 0.5)',
      },
    },
  },
  plugins: [],
}