<script setup lang="ts">
const props = defineProps<{ token: string }>()
const config = useRuntimeConfig()
const busy = ref(false)
const counts = reactive<Record<string, number>>({})
const error = ref('')
const detailBusy = ref(false)
const selectedFraud = ref<any | null>(null)
const selectedRisk = ref<any | null>(null)
const data = reactive({
  accounts: [] as any[], transactions: [] as any[], compliance: [] as any[],
  support: [] as any[], risk: [] as any[], fraud: [] as any[],
})
const headers = computed(() => ({ Authorization: `Bearer ${props.token}` }))
async function list(path: string) {
  const result: any = await $fetch(`${config.public.apiBase}${path}`, { headers: headers.value })
  return result.items || []
}
async function act(path: string, method: 'PATCH' | 'POST', body: object) {
  try {
    await $fetch(`${config.public.apiBase}${path}`, {
      method, headers: headers.value, body,
    })
    await refresh()
  } catch {
    error.value = 'Action was not accepted. Check role permissions, maker-checker rules and validation status.'
  }
}
async function investigateCompliance(row: any) {
  await act(`/compliance/cases/${row.id}`, 'PATCH', {
    status: 'investigating', note: 'Synthetic demo case assigned for human review.',
  })
}
async function investigateFraud(row: any) {
  await act(`/fraud/cases/${row.id}`, 'PATCH', {
    status: 'investigating', note: 'Synthetic demo investigation started by analyst.',
  })
}
async function rejectUnvalidatedRisk(row: any) {
  await act(`/risk/assessments/${row.id}/review`, 'POST', {
    decision: 'rejected', note: 'Demo reviewer rejected the unvalidated advisory score.',
  })
}
async function viewFraudDetails(row: any) {
  detailBusy.value = true
  error.value = ''
  try {
    selectedRisk.value = null
    selectedFraud.value = await $fetch(`${config.public.apiBase}/fraud/cases/${row.id}`, { headers: headers.value })
  } catch (e: any) {
    error.value = e?.data?.detail || 'Could not load fraud investigation details.'
  } finally {
    detailBusy.value = false
  }
}
async function viewRiskDetails(row: any) {
  detailBusy.value = true
  error.value = ''
  try {
    selectedFraud.value = null
    selectedRisk.value = await $fetch(`${config.public.apiBase}/risk/assessments/${row.id}`, { headers: headers.value })
  } catch (e: any) {
    error.value = e?.data?.detail || 'Could not load risk assessment details.'
  } finally {
    detailBusy.value = false
  }
}
function closeDetails() {
  selectedFraud.value = null
  selectedRisk.value = null
}
async function refresh() {
  if (!props.token) return
  busy.value = true
  error.value = ''
  try {
    const overview:any = await $fetch(`${config.public.apiBase}/data-collection/summary`, { headers: headers.value })
    Object.assign(counts, overview.counts || {})
    const paths = await Promise.all([
      '/banking/accounts', '/banking/transactions', '/compliance/cases',
      '/support/tickets', '/risk/assessments', '/fraud/cases',
    ].map(async path => {
      try { return await list(path) } catch { return [] }
    }))
    ;[data.accounts, data.transactions, data.compliance, data.support, data.risk, data.fraud] = paths
  } catch {
    error.value = 'Could not load institution data. Verify API availability and account permissions.'
  } finally {
    busy.value = false
  }
}
onMounted(refresh)
</script>

<template>
  <section class="demo-dashboard">
    <div class="dash-head">
      <div><p class="eyebrow">SYNTHETIC SHOWCASE ENVIRONMENT</p><h2>Sovereign Demo Bank</h2><p class="muted">Fictional institution · synthetic records only · human review required</p></div>
      <button class="refresh" :disabled="busy" @click="refresh">{{ busy ? 'Refreshing…' : 'Refresh data ↻' }}</button>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="stats">
      <article><span>Accounts</span><strong>{{ counts.accounts ?? data.accounts.length }}</strong></article>
      <article><span>Transactions</span><strong>{{ counts.transactions ?? data.transactions.length }}</strong></article>
      <article><span>Compliance cases</span><strong>{{ counts.compliance_cases ?? data.compliance.length }}</strong></article>
      <article><span>Support tickets</span><strong>{{ counts.support_tickets ?? data.support.length }}</strong></article>
      <article><span>Risk reviews</span><strong>{{ counts.risk_assessments ?? data.risk.length }}</strong></article>
      <article><span>Fraud investigations</span><strong>{{ counts.fraud_cases ?? data.fraud.length }}</strong></article>
    </div>
    <div class="tables">
      <article class="table-card">
        <h3>Recent transactions</h3>
        <div v-for="row in data.transactions.slice(0,5)" :key="row.id" class="item">
          <div><strong>{{ row.external_ref }}</strong><small>{{ row.channel }} · {{ row.direction }}</small></div>
          <b>{{ Number(row.amount).toLocaleString() }} {{ row.currency }}</b>
        </div>
        <p v-if="!data.transactions.length" class="muted">No transaction records loaded.</p>
      </article>
      <article class="table-card">
        <h3>Compliance queue</h3>
        <div v-for="row in data.compliance.slice(0,5)" :key="row.id" class="item">
          <div><strong>{{ row.case_type.toUpperCase() }} · {{ row.subject_ref }}</strong><small>{{ row.summary }}</small></div>
          <div class="row-actions"><b>{{ row.severity }} / {{ row.status }}</b><button v-if="row.status === 'open'" class="mini" @click="investigateCompliance(row)">Start review</button></div>
        </div>
        <p v-if="!data.compliance.length" class="muted">No compliance cases loaded.</p>
      </article>
      <article class="table-card">
        <h3>Risk assessments</h3>
        <div v-for="row in data.risk.slice(0,5)" :key="row.id" class="item">
          <div><strong>{{ row.subject_ref }}</strong><small>{{ row.risk_domain }} · {{ row.model_version }}</small></div>
          <div class="row-actions"><b>{{ row.score }} / {{ row.validation_status }}</b><button class="mini" @click="viewRiskDetails(row)">View details</button><button v-if="row.human_decision === 'pending'" class="mini" @click="rejectUnvalidatedRisk(row)">Reject unvalidated</button></div>
        </div>
        <p class="notice">All demo scores are unvalidated and advisory. They cannot authorize financial actions.</p>
      </article>
      <article class="table-card">
        <h3>Fraud investigations</h3>
        <div v-for="row in data.fraud.slice(0,5)" :key="row.id" class="item">
          <div><strong>{{ row.transaction_ref }}</strong><small>{{ (row.reasons || []).join(' · ') }}</small></div>
          <div class="row-actions"><b>{{ row.risk_score }} / {{ row.status }}</b><button class="mini" @click="viewFraudDetails(row)">View details</button><button v-if="row.status === 'open'" class="mini" @click="investigateFraud(row)">Start investigation</button></div>
        </div>
        <p v-if="!data.fraud.length" class="muted">No fraud cases loaded.</p>
      </article>
    </div>
    <div v-if="detailBusy" class="detail-overlay" role="status">Loading record details…</div>
    <section v-if="selectedFraud" class="detail-panel" role="dialog" aria-modal="true" aria-labelledby="fraud-detail-title">
      <div class="detail-head"><div><p class="eyebrow">SYNTHETIC INVESTIGATION RECORD</p><h3 id="fraud-detail-title">Fraud investigation · {{ selectedFraud.transaction_ref }}</h3></div><button class="mini" @click="closeDetails">Close ×</button></div>
      <p class="notice">SYNTHETIC_DEMO_ONLY · Analyst training record · Not a real fraud finding.</p>
      <div class="detail-grid">
        <div><small>Case ID</small><strong>{{ selectedFraud.id }}</strong></div>
        <div><small>Risk score</small><strong>{{ selectedFraud.risk_score }} / 100</strong></div>
        <div><small>Status</small><strong>{{ selectedFraud.status }}</strong></div>
        <div><small>Assigned to</small><strong>{{ selectedFraud.assigned_to || 'Unassigned' }}</strong></div>
        <div><small>Created</small><strong>{{ selectedFraud.created_at || '—' }}</strong></div>
        <div><small>Last updated</small><strong>{{ selectedFraud.updated_at || '—' }}</strong></div>
      </div>
      <h4>Detection reasons</h4><ul><li v-for="(reason, i) in selectedFraud.reasons || []" :key="i">{{ reason }}</li><li v-if="!(selectedFraud.reasons || []).length">No reasons recorded.</li></ul>
      <h4>Linked transaction</h4>
      <div v-if="selectedFraud.linked_transaction_id" class="detail-grid">
        <div><small>Transaction ID</small><strong>{{ selectedFraud.linked_transaction_id }}</strong></div>
        <div><small>Account ID</small><strong>{{ selectedFraud.linked_account_id }}</strong></div>
        <div><small>Amount</small><strong>{{ selectedFraud.transaction_amount }} {{ selectedFraud.transaction_currency }}</strong></div>
        <div><small>Direction</small><strong>{{ selectedFraud.transaction_direction }}</strong></div>
        <div><small>Channel</small><strong>{{ selectedFraud.transaction_channel }}</strong></div>
        <div><small>Occurred at</small><strong>{{ selectedFraud.transaction_occurred_at }}</strong></div>
        <div><small>Counterparty reference</small><strong>{{ selectedFraud.counterparty_ref || '—' }}</strong></div>
      </div>
      <p v-else class="muted">No matching transaction record was found for this reference in the current tenant.</p>
      <h4>Investigation disposition</h4><p>{{ selectedFraud.disposition_note || 'No analyst disposition recorded yet.' }}</p>
      <p class="muted">Created by: {{ selectedFraud.created_by || '—' }}</p>
    </section>
    <section v-if="selectedRisk" class="detail-panel" role="dialog" aria-modal="true" aria-labelledby="risk-detail-title">
      <div class="detail-head"><div><p class="eyebrow">ADVISORY ASSESSMENT RECORD</p><h3 id="risk-detail-title">Risk assessment · {{ selectedRisk.subject_ref }}</h3></div><button class="mini" @click="closeDetails">Close ×</button></div>
      <p class="notice">UNVALIDATED scores are advisory only and must not authorize or trigger financial actions.</p>
      <div class="detail-grid">
        <div><small>Assessment ID</small><strong>{{ selectedRisk.id }}</strong></div>
        <div><small>Subject type</small><strong>{{ selectedRisk.subject_type }}</strong></div>
        <div><small>Risk domain</small><strong>{{ selectedRisk.risk_domain }}</strong></div>
        <div><small>Score</small><strong>{{ selectedRisk.score }} / 100</strong></div>
        <div><small>Rating</small><strong>{{ selectedRisk.rating }}</strong></div>
        <div><small>Model version</small><strong>{{ selectedRisk.model_version }}</strong></div>
        <div><small>Validation</small><strong>{{ selectedRisk.validation_status }}</strong></div>
        <div><small>Human decision</small><strong>{{ selectedRisk.human_decision }}</strong></div>
        <div><small>Created</small><strong>{{ selectedRisk.created_at || '—' }}</strong></div>
      </div>
      <h4>Assessment reasons</h4><ul><li v-for="(reason, i) in selectedRisk.reasons || []" :key="i">{{ reason }}</li><li v-if="!(selectedRisk.reasons || []).length">No reasons recorded.</li></ul>
      <h4>Human review</h4><div class="detail-grid"><div><small>Reviewer ID</small><strong>{{ selectedRisk.reviewer_id || 'Not reviewed' }}</strong></div><div><small>Reviewer note</small><strong>{{ selectedRisk.reviewer_note || 'No review note recorded' }}</strong></div></div>
      <p class="muted">Created by: {{ selectedRisk.created_by || '—' }}</p>
    </section>
    <p class="footnote">DEMO DATA ONLY · No real institution, customer, account, sanctions subject, payment or financial decision is represented.</p>
  </section>
</template>

<style scoped>
.demo-dashboard{margin-top:24px;background:#0c1922;border:1px solid #24434b;border-radius:16px;padding:24px;color:#edf4f6}.dash-head{display:flex;align-items:center;justify-content:space-between;gap:16px}.dash-head h2{margin:8px 0;font-size:25px}.eyebrow{font:10px monospace;letter-spacing:.14em;color:#70dfbd}.muted{color:#9aadb5;font-size:12px;line-height:1.5}.refresh{width:auto;margin:0;padding:12px 18px}.stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:22px 0}.stats article,.table-card{background:#12232e;border:1px solid #27434b;border-radius:10px;padding:15px;min-width:0}.stats span{display:block;color:#a4b8bd;font-size:11px}.stats strong{display:block;font-size:28px;margin-top:8px;color:#70dfbd}.tables{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.table-card h3{font-size:14px;margin:0 0 12px}.item{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid #27404a;font-size:11px}.item strong,.item small{display:block}.item small{margin-top:4px;color:#9aadb5;max-width:380px;line-height:1.4}.item b{white-space:nowrap;color:#8de1c4;font-size:11px}.row-actions{display:flex;align-items:flex-end;flex-direction:column;gap:7px}.mini{width:auto;margin:0;padding:6px 9px;font-size:10px;background:#244d49;color:#b7f2df}.notice,.footnote{color:#d6c18a;font-size:11px;line-height:1.5}.footnote{margin:18px 0 0;color:#829da3;font-family:monospace}.detail-panel{margin-top:16px;padding:18px;background:#102630;border:1px solid #3b7770;border-radius:12px}.detail-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}.detail-head h3{margin:6px 0 12px;font-size:17px}.detail-panel h4{margin:18px 0 8px;color:#8de1c4;font-size:12px}.detail-panel ul{padding-left:20px;color:#d8e6e7;font-size:12px;line-height:1.8}.detail-panel p{font-size:12px;line-height:1.6}.detail-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin:14px 0}.detail-grid>div{min-width:0;padding:10px;background:#172f39;border-radius:8px}.detail-grid small,.detail-grid strong{display:block;overflow-wrap:anywhere}.detail-grid small{color:#9aadb5;font-size:10px;margin-bottom:6px}.detail-grid strong{font-size:11px;color:#edf4f6}.detail-overlay{padding:8px;color:#9be8cf;font-size:11px}@media(max-width:600px){.detail-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.detail-head{align-items:flex-start}}.error{color:#ff9e9e}@media(max-width:850px){.stats{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:600px){.dash-head{align-items:flex-start;flex-direction:column}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.tables{grid-template-columns:1fr}}
</style>
