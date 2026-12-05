export default defineNuxtConfig({
  // Keep the existing Nuxt 3 root-level app layout during the Nuxt 4 upgrade.
  srcDir: '.',
  devtools: { enabled: false },
  runtimeConfig: { public: { apiBase: process.env.NUXT_PUBLIC_API_BASE || 'http://localhost:8000/api/v1' } },
  app: { head: { title: 'Sovereign AI', meta: [{ name: 'viewport', content: 'width=device-width, initial-scale=1' }, { name: 'referrer', content: 'no-referrer' }] } }
})
