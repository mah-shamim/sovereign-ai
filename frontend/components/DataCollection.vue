<script setup lang="ts">
const props = defineProps<{ token: string; permissions: string[] }>()
const config = useRuntimeConfig()
const api = String(config.public.apiBase).replace(/\/$/, '')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const account = reactive({ external_ref: '', account_type: 'savings', currency: 'BDT' })
const transaction = reactive({ external_ref: '', account_id: '', amount: '', currency: 'BDT', direction: 'credit', occurred_at: new Date().toISOString().slice(0,16), channel: 'branch', counterparty_ref: '' })
const uploadType = ref<'accounts'|'transactions'>('accounts')
const uploadFile = ref<File|null>(null)
const summary = ref<any>({ counts: {}, recent_imports: [] })
const can = (permission:string) => props.permissions.includes('*') || props.permissions.includes(permission)
const compliance = reactive({ case_type:'kyc', subject_ref:'', severity:'medium', summary:'' })
const support = reactive({ customer_ref:'', channel:'web', subject:'', description:'', priority:'normal' })
const risk = reactive({ subject_type:'transaction', subject_ref:'', risk_domain:'transactional', score:'50', rating:'unrated', reasons:'Manual analyst review required', model_version:'manual-v1' })
const fraud = reactive({ transaction_ref:'', risk_score:'50', reasons:'Requires investigation; not a confirmed finding' })
const headers = computed(() => ({ Authorization: `Bearer ${props.token}` }))
async function refresh() {
  summary.value = await $fetch(`${api}/data-collection/summary`, { headers: headers.value })
}
async function submitAccount() {
  busy.value = true; error.value=''; notice.value=''
  try {
    const result:any = await $fetch(`${api}/banking/accounts`, { method:'POST', headers:headers.value, body:account })
    transaction.account_id = result.id
    Object.assign(account, { external_ref:'', account_type:'savings', currency:'BDT' })
    notice.value=`Account created. ID: ${result.id} (copied into the transaction form).`; await refresh()
  } catch(e:any) { error.value=e?.data?.detail || 'Account could not be created.' }
  finally { busy.value=false }
}
async function submitTransaction() {
  busy.value = true; error.value=''; notice.value=''
  try {
    await $fetch(`${api}/banking/transactions`, { method:'POST', headers:headers.value, body:{...transaction, amount:Number(transaction.amount), occurred_at:new Date(transaction.occurred_at).toISOString()} })
    Object.assign(transaction, { external_ref:'', account_id:'', amount:'', counterparty_ref:'' })
    notice.value='Transaction record created.'; await refresh()
  } catch(e:any) { error.value=e?.data?.detail || 'Transaction could not be created.' }
  finally { busy.value=false }
}
async function submitDomain(path:string, body:object, permission:string, label:string) {
  if (!can(permission)) { error.value='Your role does not have permission for this record type.'; return }
  busy.value=true; error.value=''; notice.value=''
  try {
    await $fetch(api + path, { method:'POST', headers:headers.value, body })
    notice.value=label + ' record created.'; await refresh()
  } catch(e:any) { error.value=e?.data?.detail || (label + ' record could not be created.') }
  finally { busy.value=false }
}
async function importFile() {
  if (!uploadFile.value) return
  busy.value=true; error.value=''; notice.value=''
  try {
    const body = new FormData(); body.append('file', uploadFile.value)
    const result:any = await $fetch(`${api}/data-collection/imports/${uploadType.value}`, { method:'POST', headers:headers.value, body })
    notice.value=`Import ${result.status}: ${result.rows_created} created, ${result.rows_skipped} skipped of ${result.rows_total} rows.`
    uploadFile.value=null
    const picker=document.querySelector<HTMLInputElement>('#data-import-file'); if(picker) picker.value=''
    await refresh()
  } catch(e:any) { error.value=e?.data?.detail || 'Import failed.' }
  finally { busy.value=false }
}
onMounted(refresh)
</script>

<template>
  <section class="collection">
    <div class="heading"><p class="eyebrow">DATA INTAKE · TENANT SCOPED</p><h1>Data Collection</h1><p class="muted">Create records manually or import validated CSV/XLSX files. Every submission is tenant-scoped and audited.</p></div>
    <p v-if="error" class="error" role="alert">{{ error }}</p><p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div class="counts">
      <article v-for="(value,key) in summary.counts" :key="key"><span>{{ String(key).replaceAll('_',' ') }}</span><strong>{{ value }}</strong></article>
    </div>
    <div class="grid">
      <article class="panel">
        <h2>Create account</h2>
        <form @submit.prevent="submitAccount">
          <label>External account reference</label><input v-model="account.external_ref" required maxlength="120" placeholder="ACC-10001">
          <label>Account type</label><select v-model="account.account_type"><option>savings</option><option>checking</option><option>business</option></select>
          <label>Currency</label><input v-model="account.currency" required minlength="3" maxlength="3">
          <button :disabled="busy">Save account</button>
        </form>
      </article>
      <article class="panel">
        <h2>Record transaction</h2>
        <form @submit.prevent="submitTransaction">
          <label>Transaction reference</label><input v-model="transaction.external_ref" required maxlength="120">
          <label>Account ID</label><input v-model="transaction.account_id" required placeholder="ID returned when account was created">
          <label>Amount</label><input v-model="transaction.amount" type="number" min="0.0001" step="0.0001" required>
          <label>Currency</label><input v-model="transaction.currency" minlength="3" maxlength="3" required>
          <label>Direction</label><select v-model="transaction.direction"><option value="credit">Credit</option><option value="debit">Debit</option></select>
          <label>Occurred at</label><input v-model="transaction.occurred_at" type="datetime-local" required>
          <label>Channel</label><select v-model="transaction.channel"><option>branch</option><option>online</option><option>mobile</option><option>card</option><option>transfer</option><option>atm</option><option>salary</option><option>merchant</option></select>
          <label>Counterparty reference (optional)</label><input v-model="transaction.counterparty_ref">
          <button :disabled="busy">Save transaction</button>
        </form>
      </article>

      <article v-if="can('compliance.write')" class="panel">
        <h2>New compliance case</h2>
        <form @submit.prevent="submitDomain('/compliance/cases', {...compliance, evidence:[{kind:'user_submitted'}]}, 'compliance.write', 'Compliance')">
          <label>Case type</label><select v-model="compliance.case_type"><option>kyc</option><option>aml</option><option>sanctions</option><option>pep</option><option>regulatory</option></select>
          <label>Subject reference</label><input v-model="compliance.subject_ref" required>
          <label>Severity</label><select v-model="compliance.severity"><option>low</option><option>medium</option><option>high</option><option>critical</option></select>
          <label>Summary</label><textarea v-model="compliance.summary" required minlength="5"></textarea>
          <button :disabled="busy">Create compliance case</button>
        </form>
      </article>
      <article v-if="can('support.write')" class="panel">
        <h2>New support ticket</h2>
        <form @submit.prevent="submitDomain('/support/tickets', support, 'support.write', 'Support ticket')">
          <label>Customer reference</label><input v-model="support.customer_ref" required>
          <label>Channel</label><select v-model="support.channel"><option>web</option><option>email</option><option>phone</option><option>branch</option><option>whatsapp</option><option>api</option></select>
          <label>Subject</label><input v-model="support.subject" required minlength="3">
          <label>Description</label><textarea v-model="support.description" required minlength="5"></textarea>
          <label>Priority</label><select v-model="support.priority"><option>low</option><option>normal</option><option>high</option><option>urgent</option></select>
          <button :disabled="busy">Create support ticket</button>
        </form>
      </article>
      <article v-if="can('risk.write')" class="panel">
        <h2>New risk assessment</h2>
        <form @submit.prevent="submitDomain('/risk/assessments', {...risk, score:Number(risk.score), reasons:risk.reasons.split(';').map(v=>v.trim()).filter(Boolean)}, 'risk.write', 'Risk assessment')">
          <label>Subject type</label><select v-model="risk.subject_type"><option>customer</option><option>account</option><option>transaction</option><option>portfolio</option><option>institution</option></select>
          <label>Subject reference</label><input v-model="risk.subject_ref" required>
          <label>Risk domain</label><select v-model="risk.risk_domain"><option>credit</option><option>operational</option><option>liquidity</option><option>market</option><option>transactional</option></select>
          <label>Score (0–100)</label><input v-model="risk.score" type="number" min="0" max="100" step="0.01" required>
          <label>Rating</label><select v-model="risk.rating"><option>unrated</option><option>low</option><option>medium</option><option>high</option><option>critical</option></select>
          <label>Reasons (separate with semicolons)</label><textarea v-model="risk.reasons"></textarea>
          <label>Assessment version</label><input v-model="risk.model_version" required>
          <button :disabled="busy">Create advisory assessment</button>
        </form>
      </article>
      <article v-if="can('fraud.cases.write')" class="panel">
        <h2>New fraud investigation case</h2>
        <form @submit.prevent="submitDomain('/fraud/cases', {...fraud, risk_score:Number(fraud.risk_score), reasons:fraud.reasons.split(';').map(v=>v.trim()).filter(Boolean)}, 'fraud.cases.write', 'Fraud case')">
          <label>Transaction reference</label><input v-model="fraud.transaction_ref" required>
          <label>Risk score (0–100)</label><input v-model="fraud.risk_score" type="number" min="0" max="100" step="0.01" required>
          <label>Reasons (separate with semicolons)</label><textarea v-model="fraud.reasons"></textarea>
          <button :disabled="busy">Create fraud case</button>
        </form>
        <p class="muted">A case is a review work item, not a confirmed fraud finding. Human review is required.</p>
      </article>
      <article class="panel import-panel">
        <h2>Import CSV / Excel</h2>
        <p class="muted">Maximum 5 MiB and 5,000 rows. Duplicate references are skipped. Invalid rows are reported, not silently accepted.</p>
        <label>Data type</label><select v-model="uploadType"><option value="accounts">Accounts</option><option value="transactions">Transactions</option></select>
        <label>Choose .csv or .xlsx</label><input id="data-import-file" type="file" accept=".csv,.xlsx" @change="uploadFile=($event.target as HTMLInputElement).files?.[0] || null">
        <button :disabled="busy || !uploadFile" @click="importFile">{{ busy ? 'Processing…' : 'Validate & import' }}</button>
        <details><summary>Required file columns</summary>
          <p><strong>Accounts:</strong> external_ref, account_type, currency</p>
          <p><strong>Transactions:</strong> external_ref, account_ref, amount, currency, direction, occurred_at, channel. Optional: counterparty_ref.</p>
        </details>
      </article>
      <article class="panel import-panel">
        <h2>Recent imports</h2>
        <p v-if="!summary.recent_imports?.length" class="muted">No import jobs yet.</p>
        <div v-for="job in summary.recent_imports" :key="job.id" class="job">
          <strong>{{ job.data_type }} · {{ job.source_name }}</strong>
          <small>{{ job.status }} · {{ job.rows_created }} created / {{ job.rows_skipped }} skipped</small>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.collection{display:grid;gap:18px}.heading h1{margin:4px 0}.muted{color:#91a8b1;font-size:13px;line-height:1.5}.counts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.counts article,.panel{background:#10212a;border:1px solid #29424b;border-radius:12px;padding:16px}.counts span,.job small{display:block;color:#9bb1b8;font-size:11px;text-transform:capitalize}.counts strong{display:block;color:#79dfbf;font-size:24px;margin-top:6px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.panel h2{margin:0 0 14px;font-size:17px}.panel form{display:grid;gap:8px}.panel label{font-size:12px;color:#a9c0c5}.panel input,.panel select{width:100%;padding:10px;border:1px solid #34505a;border-radius:7px;background:#0b1820;color:#eef7f7;margin-bottom:5px}.panel button{padding:11px;border:0;border-radius:7px;background:#65d8b7;color:#08221d;font-weight:700;cursor:pointer}.panel button:disabled{opacity:.5}.import-panel{align-content:start}.import-panel details{margin-top:14px;color:#b5c9cc;font-size:12px}.job{padding:10px 0;border-bottom:1px solid #29424b}.job strong{font-size:12px}.error{color:#ffaaaa}.notice{color:#82e0c1}@media(max-width:800px){.grid{grid-template-columns:1fr}.counts{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
