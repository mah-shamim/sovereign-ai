<script setup lang="ts">
const config = useRuntimeConfig()
const route = useRoute()
const authMode = ref(route.query.token ? 'reset' : 'login')
const resetToken = ref(typeof route.query.token === 'string' ? route.query.token : '')
const newPassword = ref('')
const token = useState<string | null>('token', () => null)
const email = ref('admin@example.com')
const password = ref('')
const question = ref('')
const answer = ref('')
const language = ref<'en'|'bn'>('en')
const status = ref('')
const loading = ref(false)
async function login() {
  status.value = ''
  if (!email.value.trim() || password.value.length < 12) {
    status.value = 'Enter a valid email and a password with at least 12 characters.'
    return
  }
  try {
    const result:any = await $fetch(`${config.public.apiBase}/auth/login`, { method:'POST', body:{email:email.value,password:password.value} })
    token.value = result.access_token
    status.value = 'Signed in'
  } catch { status.value = 'Login failed. Check credentials and API availability.' }
}
async function requestPasswordReset() {
  status.value = ''
  try {
    await $fetch(`${config.public.apiBase}/auth/password/forgot`, {
      method: 'POST', body: { email: email.value }
    })
    status.value = 'If the account exists, password reset instructions will be sent.'
    authMode.value = 'login'
  } catch {
    status.value = 'Unable to submit the request. Please try again later.'
  }
}
async function completePasswordReset() {
  status.value = ''
  try {
    await $fetch(`${config.public.apiBase}/auth/password/reset`, {
      method: 'POST', body: { token: resetToken.value, password: newPassword.value }
    })
    newPassword.value = ''
    password.value = ''
    resetToken.value = ''
    authMode.value = 'login'
    await navigateTo(route.path, { replace: true })
    status.value = 'Password updated. Please sign in again.'
  } catch {
    status.value = 'The reset link is invalid, expired, or could not be used.'
  }
}
async function ask() {
  if (!token.value || !question.value.trim()) return
  loading.value = true; answer.value = ''
  try {
    const result:any = await $fetch(`${config.public.apiBase}/ai/chat`, { method:'POST', headers:{Authorization:`Bearer ${token.value}`}, body:{message:question.value,language:language.value} })
    answer.value = result.answer
  } catch { answer.value = 'Request failed. Check API, token, and local model status.' }
  finally { loading.value = false }
}
</script>

<template>
  <main class="shell">
    <header><div class="brand">◈ SOVEREIGN <span>AI</span></div><div class="tag">PRIVATE FINANCIAL INTELLIGENCE</div></header>
    <section class="hero"><div><p class="eyebrow">INSTITUTION-CONTROLLED AI</p><h1>Your intelligence.<br><em>Your infrastructure.</em></h1><p class="muted">A private AI workspace for financial institutions, with tenant-scoped knowledge and human-governed workflows.</p></div><div class="orb">◈</div></section>
    <section class="grid">
      <article class="panel">
        <div class="panel-head"><h2>Institution access</h2><span class="dot">● PRIVATE</span></div>
        <template v-if="authMode === 'login'">
          <label>Email</label><input v-model="email" type="email" autocomplete="username" required>
          <label>Password</label><input v-model="password" type="password" autocomplete="current-password" minlength="12" required>
          <button @click="login">Authenticate <span>→</span></button>
          <button class="text-link" @click="authMode = 'forgot'">Forgot password?</button>
        </template>
        <template v-else-if="authMode === 'forgot'">
          <p class="muted small">Enter your account email. If it matches an active account, we will send a one-time reset link.</p>
          <label>Email</label><input v-model="email" type="email" autocomplete="email">
          <button @click="requestPasswordReset">Send reset link <span>→</span></button>
          <button class="text-link" @click="authMode = 'login'">Back to sign in</button>
        </template>
        <template v-else>
          <p class="muted small">Choose a new password with at least 12 characters. Reset links expire and can only be used once.</p>
          <label>New password</label><input v-model="newPassword" type="password" autocomplete="new-password" minlength="12">
          <button :disabled="newPassword.length < 12 || !resetToken" @click="completePasswordReset">Update password <span>→</span></button>
          <button class="text-link" @click="authMode = 'login'">Back to sign in</button>
        </template>
        <p class="hint" aria-live="polite">{{ status || (authMode === 'login' ? 'Use the bootstrap credentials configured in your .env file.' : '') }}</p>
      </article>
      <article class="panel chat">
        <div class="panel-head"><h2>Private AI assistant</h2><span class="pill">LOCAL MODEL</span></div>
        <p class="muted small">Ask questions about institution-approved knowledge. AI responses are advisory and require verification.</p>
        <select v-model="language"><option value="en">English</option><option value="bn">বাংলা</option></select>
        <textarea v-model="question" rows="4" placeholder="Ask a policy or financial operations question…"></textarea>
        <button :disabled="!token || loading" @click="ask">{{ loading ? 'Thinking…' : 'Ask Sovereign AI' }} <span>→</span></button>
        <div v-if="answer" class="answer"><strong>AI response</strong><p>{{ answer }}</p></div>
      </article>
    </section>
    <DemoDashboard v-if="token" :token="token || ''" />
    <UserManagement v-if="token" :token="token || ''" />
    <section class="foot"><span>SECURE BY DESIGN · TENANT-AWARE · HUMAN OVERSIGHT</span><span>DEVELOPMENT STARTER · v0.1</span></section>
  </main>
</template>

<style>
:root{color-scheme:dark;font-family:Arial, sans-serif;background:#080f17;color:#edf4f6}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% 10%,#12353a 0,transparent 38%),#080f17}.shell{max-width:1180px;margin:auto;padding:32px 28px}header,.panel-head,.foot{display:flex;align-items:center;justify-content:space-between}.brand{font-weight:800;letter-spacing:.16em}.brand span{color:#6de0c0}.tag,.eyebrow,.foot,.hint{font:11px monospace;letter-spacing:.12em;color:#87a5a8}.hero{display:flex;justify-content:space-between;align-items:center;padding:90px 0 65px}.eyebrow{color:#6de0c0}.hero h1{font-size:clamp(42px,6vw,72px);line-height:1.04;letter-spacing:-.06em;margin:18px 0}.hero em{font-style:normal;color:#71ddbd}.muted{color:#9aadb5;line-height:1.7;max-width:580px}.orb{width:180px;height:180px;border:1px solid #2d6e67;border-radius:50%;display:grid;place-items:center;color:#75e4c2;font-size:80px;box-shadow:0 0 90px #1a6b5b55}.grid{display:grid;grid-template-columns:1fr 1.3fr;gap:20px}.panel{background:#101d27;border:1px solid #203b44;border-radius:16px;padding:26px;min-width:0}.panel h2{font-size:17px}.dot{font:10px monospace;color:#70e0b9}.pill{font:10px monospace;padding:7px 10px;border:1px solid #32695e;border-radius:20px;color:#7be0bd}label{display:block;font-size:12px;color:#a9bbc0;margin:18px 0 8px}input,textarea,select{width:100%;background:#09131b;border:1px solid #29434c;border-radius:8px;padding:13px;color:#edf4f6;font:14px Arial}textarea{margin:16px 0;resize:vertical}button{width:100%;padding:14px;margin-top:18px;border:0;border-radius:8px;background:#70dfbd;color:#06221d;font-weight:800;cursor:pointer}button:disabled{opacity:.4;cursor:not-allowed}.text-link{background:transparent;color:#8dbeb2;padding:8px;margin-top:8px;font-weight:600;text-align:left}.text-link:hover{text-decoration:underline}button span{float:right}.hint{letter-spacing:0;line-height:1.5}.small{font-size:12px}.answer{margin-top:18px;padding:16px;background:#09171b;border-left:2px solid #70dfbd;border-radius:5px;white-space:pre-wrap;line-height:1.7}.foot{border-top:1px solid #20343d;margin-top:50px;padding-top:20px;font-size:9px}@media(max-width:760px){.hero{padding:55px 0 35px}.orb{display:none}.grid{grid-template-columns:1fr}.foot{gap:12px;flex-direction:column;align-items:flex-start}}
</style>
