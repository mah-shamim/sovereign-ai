<script setup lang="ts">
const config = useRuntimeConfig()
const route = useRoute()
const api = String(config.public.apiBase).replace(/\/$/, '')
const token = useState<string | null>('access-token', () => null)
const currentUser = useState<any | null>('current-user', () => null)
const authMode = ref(route.query.token ? 'reset' : 'login')
const resetToken = ref(typeof route.query.token === 'string' ? route.query.token : '')
const email = ref('')
const password = ref('')
const otp = ref('')
const recoveryCode = ref('')
const newPassword = ref('')
const currentPassword = ref('')
const question = ref('')
const answer = ref('')
const language = ref<'en'|'bn'>('en')
const status = ref('')
const error = ref('')
const loading = ref(false)
const restoring = ref(true)
const activeModule = ref('Dashboard')
const showPasswordChange = ref(false)
let refreshPromise: Promise<void> | null = null

const modules = [
  { name:'Dashboard', group:'Workspace', permission:'admin.overview.read', description:'Institution overview and operational indicators.' },
  { name:'Data Collection', group:'Workspace', permission:'banking.write', description:'Manual records, CSV/XLSX ingestion and import history.' },
  { name:'Banking & Accounts', group:'Core banking', permission:'banking.read', description:'Tenant-scoped banking accounts and transaction records.' },
  { name:'Transactions', group:'Core banking', permission:'banking.read', description:'Transaction analysis and monitoring.' },
  { name:'Document Intelligence', group:'AI intelligence', permission:'documents.read', description:'Document ingestion, processing and intelligence.' },
  { name:'Private RAG / Knowledge Base', group:'AI intelligence', permission:'ai.chat', description:'Institution-approved private knowledge assistant.' },
  { name:'AML / KYC & Compliance', group:'Compliance', permission:'compliance.read', description:'Compliance cases and review queues.' },
  { name:'Sanctions Screening', group:'Compliance', permission:'sanctions.screen', description:'Screening against imported sanctions sources.' },
  { name:'Risk Management', group:'Risk', permission:'risk.read', description:'Risk assessments and human review.' },
  { name:'Fraud Investigation', group:'Risk', permission:'fraud.cases.read', description:'Fraud cases and investigation workflows.' },
  { name:'Loans & Credit', group:'Banking products', permission:'lending.read', description:'Loan application lifecycle.' },
  { name:'Letters of Credit (LC)', group:'Banking products', permission:'trade.read', description:'Trade finance and letters of credit.' },
]
const permissions = computed<string[]>(() => {
  const granted = currentUser.value?.permissions || []
  // Align frontend permission gates with backend platform_admin access.
  // API endpoints still enforce authorization and tenant scope independently.
  return currentUser.value?.role === 'platform_admin' ? [...new Set([...granted, '*'])] : granted
})
// Platform Admin receives every module in the navigation. This is a UI visibility
// rule only; backend endpoints continue enforcing their own permission and tenant checks.
const isSystemAdmin = computed(() => currentUser.value?.role === 'platform_admin' || permissions.value.includes('*'))
const visibleModules = computed(() => isSystemAdmin.value
  ? modules
  : modules.filter(m => permissions.value.includes(m.permission)))
const isAdmin = computed(() => isSystemAdmin.value || permissions.value.includes('users.manage'))

function authHeaders() {
  return token.value ? { Authorization: `Bearer ${token.value}` } : {}
}
async function refreshSession() {
  if (refreshPromise) return await refreshPromise
  refreshPromise = (async () => {
    const result:any = await $fetch(`${api}/auth/session/refresh`, { method:'POST', credentials:'include' })
    token.value = result.access_token
    await loadMe()
  })()
  try { await refreshPromise }
  finally { refreshPromise = null }
}
async function loadMe() {
  if (!token.value) return
  currentUser.value = await $fetch(`${api}/me`, { headers: authHeaders() })
  if (!visibleModules.value.some(m => m.name === activeModule.value)) activeModule.value = visibleModules.value[0]?.name || ''
}
async function restoreSession() {
  restoring.value = true
  try { await refreshSession() }
  catch { token.value = null; currentUser.value = null }
  finally { restoring.value = false }
}
async function apiFetch<T>(path:string, options:any = {}):Promise<T> {
  const { __retried, ...requestOptions } = options
  try {
    return await $fetch<T>(`${api}${path}`, { ...requestOptions, headers:{ ...authHeaders(), ...(requestOptions.headers || {}) } })
  } catch (e:any) {
    if ((e?.statusCode === 401 || e?.status === 401) && !__retried) {
      await refreshSession()
      return await $fetch<T>(`${api}${path}`, { ...requestOptions, headers:{ ...authHeaders(), ...(requestOptions.headers || {}) } })
    }
    throw e
  }
}
async function login() {
  error.value = ''; status.value = ''
  if (!email.value.trim() || password.value.length < 12) { error.value = 'Enter your email and password.'; return }
  loading.value = true
  try {
    const result:any = await $fetch(`${api}/auth/session/login`, {
      method:'POST', credentials:'include', body:{ email:email.value, password:password.value, ...(otp.value ? { otp:otp.value } : {}), ...(recoveryCode.value ? { recovery_code:recoveryCode.value } : {}) }
    })
    token.value = result.access_token
    password.value = ''; otp.value = ''; recoveryCode.value = ''
    await loadMe()
    status.value = 'Signed in securely.'
  } catch (e:any) { error.value = e?.data?.detail || 'Login failed. Check credentials, MFA requirements and API availability.' }
  finally { loading.value = false }
}
async function logout() {
  try {
    if (token.value) await $fetch(`${api}/auth/session/logout`, {
      method:'POST', credentials:'include', headers:authHeaders()
    })
  } catch { /* Clear local state even if the network is unavailable. */ }
  token.value = null
  currentUser.value = null
  answer.value = ''
  question.value = ''
  activeModule.value = ''
  status.value = 'You have been signed out.'
}
async function ask() {
  if (!question.value.trim()) return
  loading.value = true; answer.value = ''; error.value = ''
  try {
    const result:any = await apiFetch('/ai/chat', { method:'POST', body:{ message:question.value, language:language.value } })
    answer.value = result.answer
  } catch (e:any) { error.value = e?.data?.detail || 'Request failed. Check permissions, API and local model status.' }
  finally { loading.value = false }
}
async function changePassword() {
  error.value = ''
  try {
    await apiFetch('/auth/password/change', { method:'POST', body:{ current_password:currentPassword.value, new_password:newPassword.value } })
    currentPassword.value = ''; newPassword.value = ''; showPasswordChange.value = false
    await logout()
    status.value = 'Password changed. Please sign in again.'
  } catch (e:any) { error.value = e?.data?.detail || 'Password change failed.' }
}
async function requestPasswordReset() {
  try {
    await $fetch(`${api}/auth/password/forgot`, { method:'POST', body:{ email:email.value } })
    status.value = 'If the account exists, reset instructions will be sent.'
    authMode.value = 'login'
  } catch { error.value = 'Unable to submit reset request.' }
}
async function completePasswordReset() {
  try {
    await $fetch(`${api}/auth/password/reset`, { method:'POST', body:{ token:resetToken.value, password:newPassword.value } })
    newPassword.value = ''; resetToken.value = ''; authMode.value = 'login'
    await navigateTo(route.path, { replace:true })
    status.value = 'Password updated. Sign in again.'
  } catch { error.value = 'Reset link is invalid, expired, or could not be used.' }
}
onMounted(restoreSession)
</script>

<template>
  <main class="shell">
    <header class="topbar">
      <div class="brand">◈ SOVEREIGN <span>AI</span></div>
      <div v-if="currentUser" class="account">
        <span class="identity">{{ currentUser.email }} · {{ currentUser.role }}</span>
        <button class="icon-button" title="Change password" aria-label="Change password" @click="showPasswordChange = !showPassword">⚙</button>
        <button class="icon-button logout" title="Logout" aria-label="Logout" @click="logout">↪</button>
      </div>
      <div v-else class="tag">PRIVATE FINANCIAL INTELLIGENCE</div>
    </header>

    <section v-if="!currentUser" class="auth-layout">
      <div class="hero"><p class="eyebrow">INSTITUTION-CONTROLLED AI</p><h1>Your intelligence.<br><em>Your infrastructure.</em></h1><p class="muted">A private AI workspace for financial institutions, with tenant-scoped knowledge and human-governed workflows.</p></div>
      <article class="panel">
        <p v-if="restoring" class="muted">Restoring secure session…</p>
        <template v-else-if="authMode === 'login'">
          <h2>Institution access</h2>
          <label>Email</label><input v-model="email" type="email" autocomplete="username" required>
          <label>Password</label><input v-model="password" type="password" autocomplete="current-password" minlength="12" required>
          <label>Authenticator code (if MFA is enabled)</label><input v-model="otp" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6-digit code">
          <label>Recovery code (instead of authenticator code)</label><input v-model="recoveryCode" type="text" autocomplete="off" placeholder="One-time recovery code">
          <button :disabled="loading" @click="login">{{ loading ? 'Authenticating…' : 'Authenticate →' }}</button>
          <button class="text-link" @click="authMode='forgot'">Forgot password?</button>
        </template>
        <template v-else-if="authMode === 'forgot'">
          <h2>Reset password</h2><label>Email</label><input v-model="email" type="email" autocomplete="email">
          <button @click="requestPasswordReset">Send reset link →</button><button class="text-link" @click="authMode='login'">Back to sign in</button>
        </template>
        <template v-else>
          <h2>Choose a new password</h2><label>New password</label><input v-model="newPassword" type="password" minlength="16" autocomplete="new-password">
          <button :disabled="newPassword.length < 16 || !resetToken" @click="completePasswordReset">Update password →</button>
          <button class="text-link" @click="authMode='login'">Back to sign in</button>
        </template>
        <p v-if="error" class="error" role="alert">{{ error }}</p><p class="hint" aria-live="polite">{{ status }}</p>
      </article>
    </section>

    <template v-else>
      <div class="workspace">
        <aside class="sidebar">
          <div class="side-label">CORE MODULES</div>
          <button v-for="item in visibleModules" :key="item.name" class="nav-item" :class="{selected:activeModule===item.name}" @click="activeModule=item.name">
            <span>{{ item.name }}</span>
          </button>
          <div v-if="isAdmin" class="admin-nav">
            <div class="side-label">ADMINISTRATION</div>
            <button class="nav-item" :class="{selected:activeModule==='Users & Roles'}" @click="activeModule='Users & Roles'">Users & Roles</button>
            <button class="nav-item" :class="{selected:activeModule==='Audit & Security'}" @click="activeModule='Audit & Security'">Audit & Security</button>
            <button class="nav-item" :class="{selected:activeModule==='Settings'}" @click="activeModule='Settings'">Settings</button>
          </div>
          <p class="tenant">Tenant: {{ currentUser.tenant_id }}</p>
        </aside>
        <section class="main-content">
          <template v-if="activeModule==='Dashboard'">
            <DemoDashboard :token="token || ''" />
          </template>
          <template v-else-if="activeModule==='Data Collection'">
            <DataCollection :token="token || ''" :permissions="permissions" />
          </template>
          <template v-else-if="activeModule==='Users & Roles'">
            <UserManagement :token="token || ''" />
          </template>
          <template v-else-if="activeModule==='Private RAG / Knowledge Base'">
            <article class="panel">
              <p class="eyebrow">PRIVATE KNOWLEDGE</p><h2>Private AI assistant</h2><p class="muted">Ask questions about institution-approved knowledge. Responses are advisory and require verification.</p>
              <select v-model="language"><option value="en">English</option><option value="bn">বাংলা</option></select>
              <textarea v-model="question" rows="4" placeholder="Ask a policy or financial operations question…"></textarea>
              <button :disabled="!question.trim() || loading" @click="ask">{{ loading ? 'Thinking…' : 'Ask Sovereign AI →' }}</button>
              <div v-if="answer" class="answer"><strong>AI response</strong><p>{{ answer }}</p></div>
            </article>
          </template>
          <template v-else>
            <div class="module-heading"><p class="eyebrow">{{ activeModule==='Audit & Security' || activeModule==='Settings' ? 'ADMINISTRATION' : 'SOVEREIGN AI WORKSPACE' }}</p><h1>{{ activeModule }}</h1><p class="muted">{{ modules.find(m=>m.name===activeModule)?.description || 'Administrative controls and institution security.' }}</p></div>
            <article class="panel"><h2>Module access</h2><p class="muted">{{ isSystemAdmin ? "System Admin has navigation access to all available modules. Each operation must still pass its backend endpoint authorization and tenant-scope checks." : "Your account has the required navigation permission. Each operation must still pass its backend endpoint authorization and tenant-scope checks." }}</p><p class="hint">Navigation access does not bypass endpoint permissions, tenant isolation, approval rules, or indicate that every workflow in this module is implemented.</p></article>
          </template>
          <section v-if="showPasswordChange" class="panel password-panel">
            <h2>Change your password</h2><label>Current password</label><input v-model="currentPassword" type="password" autocomplete="current-password">
            <label>New password (minimum 16 characters)</label><input v-model="newPassword" type="password" minlength="16" autocomplete="new-password">
            <button :disabled="currentPassword.length===0 || newPassword.length<16" @click="changePassword">Change password</button>
            <button class="text-link" @click="showPasswordChange=false">Cancel</button>
          </section>
          <p v-if="error" class="error" role="alert">{{ error }}</p><p v-if="status" class="hint">{{ status }}</p>
        </section>
      </div>
    </template>
    <footer>SECURE BY DESIGN · TENANT-AWARE · HUMAN OVERSIGHT <span>DEVELOPMENT STARTER · v0.1</span></footer>
  </main>
</template>

<style>
:root{color-scheme:dark;font-family:Arial,sans-serif;background:#080f17;color:#edf4f6}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% 10%,#12353a 0,transparent 38%),#080f17}.shell{max-width:1500px;margin:auto;padding:26px 28px}.topbar,.account,footer{display:flex;align-items:center;justify-content:space-between;gap:14px}.brand{font-weight:800;letter-spacing:.16em}.brand span,.eyebrow{color:#70dfbd}.tag,.eyebrow,.side-label,footer,.hint{font:10px monospace;letter-spacing:.12em;color:#87a5a8}.account{justify-content:flex-end}.identity{font-size:11px;color:#9aadb5}.icon-button{width:36px;height:36px;margin:0;padding:0;border-radius:8px;background:#17352f;color:#9be8cf;font-size:19px}.logout{background:#4a282c;color:#ffc2c2}.auth-layout{display:grid;grid-template-columns:1.2fr .8fr;gap:30px;align-items:center;min-height:75vh}.hero{padding:60px 0}.hero h1{font-size:clamp(42px,6vw,72px);line-height:1.04;letter-spacing:-.06em;margin:18px 0}.hero em{font-style:normal;color:#71ddbd}.muted{color:#9aadb5;line-height:1.7;max-width:680px}.panel{background:#101d27;border:1px solid #203b44;border-radius:14px;padding:24px;min-width:0}.panel h2{font-size:18px}.panel label{display:block;font-size:12px;color:#a9bbc0;margin:18px 0 8px}.panel input,.panel textarea,.panel select{width:100%;background:#09131b;border:1px solid #29434c;border-radius:8px;padding:13px;color:#edf4f6;font:14px Arial}.panel textarea{margin:16px 0;resize:vertical}.panel button{width:100%;padding:14px;margin-top:16px;border:0;border-radius:8px;background:#70dfbd;color:#06221d;font-weight:800;cursor:pointer}.panel button:disabled{opacity:.4}.panel .text-link{background:transparent;color:#8dbeb2;padding:8px;margin-top:5px;text-align:left}.error{color:#ff9e9e;font-size:12px}.hint{letter-spacing:0;line-height:1.5}.workspace{display:grid;grid-template-columns:245px minmax(0,1fr);gap:22px;margin-top:30px;min-height:70vh}.sidebar{padding:16px;background:#0d1922;border:1px solid #203b44;border-radius:12px;display:flex;flex-direction:column;gap:5px}.side-label{padding:12px 9px 7px;color:#70dfbd}.nav-item{width:100%;text-align:left;padding:11px 10px;border:0;border-radius:7px;background:transparent;color:#a9bbc0;font-size:12px;cursor:pointer}.nav-item.selected{background:#183a34;color:#a4f0d5}.nav-item:hover{background:#152c30}.admin-nav{border-top:1px solid #29434c;margin-top:15px;padding-top:8px}.tenant{margin:auto 8px 4px;color:#70878e;font:10px monospace;overflow-wrap:anywhere}.main-content{min-width:0}.module-heading{padding:18px 4px 24px}.module-heading h1{font-size:32px;margin:8px 0}.answer{margin-top:18px;padding:16px;background:#09171b;border-left:2px solid #70dfbd;border-radius:5px;white-space:pre-wrap;line-height:1.7}.password-panel{margin-top:20px}footer{border-top:1px solid #20343d;margin-top:40px;padding-top:18px;font-size:9px}@media(max-width:850px){.auth-layout{grid-template-columns:1fr}.hero{padding:35px 0}.workspace{grid-template-columns:1fr}.sidebar{display:grid;grid-template-columns:1fr 1fr}.side-label,.admin-nav,.tenant{grid-column:1/-1}.admin-nav{display:grid;grid-template-columns:1fr 1fr}.admin-nav .side-label{grid-column:1/-1}}@media(max-width:520px){.shell{padding:18px 14px}.identity{display:none}.sidebar{grid-template-columns:1fr}.admin-nav{grid-template-columns:1fr}footer{flex-direction:column;align-items:flex-start}}
</style>
