<script setup lang="ts">
const props = defineProps<{ token: string; permissions: string[] }>()
const config = useRuntimeConfig()
const api = String(config.public.apiBase).replace(/\/$/, '')
const busy = ref(false)
const listBusy = ref(false)
const error = ref('')
const notice = ref('')
const activeType = ref('accounts')
const activeView = ref<'create'|'list'>('create')
const records = ref<any[]>([])
const selectedRecord = ref<any|null>(null)
const editingRecord = ref(false)
const editDraft = ref<Record<string, any>>({})
const searchText = ref('')
const statusFilter = ref('')
const page = ref(1)
const pageSize = 10

const account = reactive({ external_ref: '', account_type: 'savings', currency: 'BDT' })
const transaction = reactive({ external_ref: '', account_id: '', amount: '', currency: 'BDT', direction: 'credit', occurred_at: new Date().toISOString().slice(0,16), channel: 'branch', counterparty_ref: '' })
const uploadType = ref<'accounts'|'transactions'>('accounts')
const uploadFile = ref<File|null>(null)
const summary = ref<any>({ counts: {}, recent_imports: [] })
const compliance = reactive({ case_type:'kyc', subject_ref:'', severity:'medium', summary:'' })
const support = reactive({ customer_ref:'', channel:'web', subject:'', description:'', priority:'normal' })
const risk = reactive({ subject_type:'transaction', subject_ref:'', risk_domain:'transactional', score:'50', rating:'unrated', reasons:'Manual analyst review required', model_version:'manual-v1' })
const fraud = reactive({ transaction_ref:'', risk_score:'50', reasons:'Requires investigation; not a confirmed finding' })
const headers = computed(() => ({ Authorization: \`Bearer \${props.token}\` }))
const can = (permission:string) => props.permissions.includes('*') || props.permissions.includes(permission)

const sections = [
  { id:'accounts', label:'Accounts', permission:'banking.read', write:'banking.write', endpoint:'/banking/accounts', title:'Account' },
  { id:'transactions', label:'Transactions', permission:'banking.read', write:'banking.write', endpoint:'/banking/transactions', title:'Transaction' },
  { id:'compliance', label:'Compliance Cases', permission:'compliance.read', write:'compliance.write', endpoint:'/compliance/cases', title:'Compliance case' },
  { id:'support', label:'Support Tickets', permission:'support.read', write:'support.write', endpoint:'/support/tickets', title:'Support ticket' },
  { id:'risk', label:'Risk Assessments', permission:'risk.read', write:'risk.write', endpoint:'/risk/assessments', title:'Risk assessment' },
  { id:'fraud', label:'Fraud Cases', permission:'fraud.cases.read', write:'fraud.cases.write', endpoint:'/fraud/cases', title:'Fraud case' },
  { id:'imports', label:'Data Imports', permission:'banking.read', write:'banking.write', endpoint:'', title:'Import' }
]
const visibleSections = computed(() => sections.filter(s => can(s.permission) || can(s.write)))
const currentSection = computed(() => sections.find(s => s.id === activeType.value) || sections[0])
const canCreate = computed(() => can(currentSection.value.write))
const filteredRecords = computed(() => {
  const q = searchText.value.trim().toLowerCase()
  return records.value.filter(row => {
    const matchesText = !q || JSON.stringify(row).toLowerCase().includes(q)
    const matchesStatus = !statusFilter.value || String(row.status || row.validation_status || '').toLowerCase() === statusFilter.value
    return matchesText && matchesStatus
  })
})
const pageCount = computed(() => Math.max(1, Math.ceil(filteredRecords.value.length / pageSize)))
const pageRecords = computed(() => filteredRecords.value.slice((page.value-1)*pageSize, page.value*pageSize))
const columns:Record<string,string[]> = {
  accounts:['external_ref','account_type','currency','status','created_at'],
  transactions:['external_ref','account_id','amount','currency','direction','channel','occurred_at'],
  compliance:['case_type','subject_ref','severity','status','summary','created_at'],
  support:['customer_ref','subject','description','priority','status','channel','created_at'],
  risk:['subject_ref','subject_type','risk_domain','score','rating','validation_status','human_decision'],
  fraud:['transaction_ref','risk_score','status','assigned_to','created_at'],
  imports:['data_type','source_name','source_format','status','rows_total','rows_created','rows_skipped','created_at']
}
const listColumns = computed(() => columns[activeType.value] || [])
function labelFor(key:string) { return key.replaceAll('_',' ').replace(/\b\w/g, c => c.toUpperCase()) }
function display(value:any) {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}
async function refresh() {
  summary.value = await $fetch(\`\${api}/data-collection/summary\`, { headers: headers.value })
}
async function loadRecords() {
  if (!can(currentSection.value.permission)) { records.value=[]; return }
  listBusy.value=true; error.value=''
  try {
    if (activeType.value === 'imports') {
      await refresh()
      records.value = summary.value.recent_imports || []
    } else {
      const result:any = await $fetch(\`\${api}\${currentSection.value.endpoint}?limit=500\`, { headers:headers.value })
      records.value = result.items || []
    }
    page.value=1
  } catch(e:any) {
    records.value=[]
    error.value=e?.data?.detail || \`Could not load \${currentSection.value.label.toLowerCase()}.\`
  } finally { listBusy.value=false }
}
function selectSection(id:string, view:'create'|'list') {
  activeType.value=id; activeView.value=view; selectedRecord.value=null; searchText.value=''; statusFilter.value=''; page.value=1
  if (view==='list') loadRecords()
  error.value=''; notice.value=''
}
async function submitAccount() {
  busy.value=true; error.value=''; notice.value=''
  try {
    const result:any = await $fetch(\`\${api}/banking/accounts\`, { method:'POST', headers:headers.value, body:account })
    transaction.account_id=result.id
    Object.assign(account,{external_ref:'',account_type:'savings',currency:'BDT'})
    notice.value=\`Account created. ID: \${result.id}\`; await refresh()
  } catch(e:any) { error.value=e?.data?.detail || 'Account could not be created.' }
  finally { busy.value=false }
}
async function submitTransaction() {
  busy.value=true; error.value=''; notice.value=''
  try {
    await $fetch(\`\${api}/banking/transactions\`, { method:'POST', headers:headers.value, body:{...transaction,amount:Number(transaction.amount),occurred_at:new Date(transaction.occurred_at).toISOString()} })
    Object.assign(transaction,{external_ref:'',account_id:'',amount:'',counterparty_ref:''})
    notice.value='Transaction record created.'; await refresh()
  } catch(e:any) { error.value=e?.data?.detail || 'Transaction could not be created.' }
  finally { busy.value=false }
}
async function submitDomain(path:string, body:object, permission:string, label:string) {
  if (!can(permission)) { error.value='Your role does not have permission for this record type.'; return }
  busy.value=true; error.value=''; notice.value=''
  try {
    await $fetch(api+path,{method:'POST',headers:headers.value,body})
    notice.value=label+' record created.'; await refresh()
  } catch(e:any) { error.value=e?.data?.detail || (label+' record could not be created.') }
  finally { busy.value=false }
}
async function importFile() {
  if (!uploadFile.value) return
  busy.value=true; error.value=''; notice.value=''
  try {
    const body=new FormData(); body.append('file',uploadFile.value)
    const result:any=await $fetch(\`\${api}/data-collection/imports/\${uploadType.value}\`,{method:'POST',headers:headers.value,body})
    notice.value=\`Import \${result.status}: \${result.rows_created} created, \${result.rows_skipped} skipped of \${result.rows_total} rows.\`
    uploadFile.value=null
    const picker=document.querySelector<HTMLInputElement>('#data-import-file'); if(picker) picker.value=''
    await refresh()
  } catch(e:any) { error.value=e?.data?.detail || 'Import failed.' }
  finally { busy.value=false }
}
async function openRecord(row:any) {
  selectedRecord.value=row
  if (activeType.value==='fraud' || activeType.value==='risk') {
    try {
      const path=activeType.value==='fraud' ? \`/fraud/cases/\${row.id}\` : \`/risk/assessments/\${row.id}\`
      selectedRecord.value=await $fetch(api+path,{headers:headers.value})
    } catch(e:any) { error.value=e?.data?.detail || 'Could not load record details.' }
  }
}
const editableTypes = ['accounts','compliance','support','fraud']
function startEdit(row:any) {
  if (!editableTypes.includes(activeType.value)) return
  selectedRecord.value = row; editingRecord.value = true
  const fields:any = { accounts:['account_type'], compliance:['case_type','subject_ref','severity','summary','status'], support:['customer_ref','channel','subject','description','priority','status'], fraud:['status'] }
  editDraft.value = Object.fromEntries(fields[activeType.value].map((key:string)=>[key,row[key] ?? '']))
  editDraft.value.note = 'Updated by authorized tenant user.'
}
async function saveEdit() {
  if (!selectedRecord.value?.id) return
  busy.value=true; error.value=''; notice.value=''
  try {
    const id=selectedRecord.value.id
    const path = activeType.value==='accounts' ? '/banking/accounts/'+id : activeType.value==='compliance' ? '/compliance/cases/'+id : activeType.value==='support' ? '/support/tickets/'+id : '/fraud/cases/'+id
    await $fetch(api+path,{method:activeType.value==='accounts'?'PATCH':'PUT',headers:headers.value,body:editDraft.value})
    notice.value=currentSection.value.title+' updated.'; editingRecord.value=false; selectedRecord.value=null; await loadRecords()
  } catch(e:any) { error.value=e?.data?.detail || 'Could not update this record.' } finally { busy.value=false }
}
async function archiveRecord(row:any) {
  if (!editableTypes.includes(activeType.value)) return
  const verb=activeType.value==='accounts'?'deactivate':activeType.value==='compliance'?'dismiss':'close'
  if (!window.confirm('Are you sure you want to '+verb+' this record? The record will be retained for audit.')) return
  busy.value=true; error.value=''; notice.value=''
  try {
    const path=activeType.value==='accounts'?'/banking/accounts/'+row.id:activeType.value==='compliance'?'/compliance/cases/'+row.id:activeType.value==='support'?'/support/tickets/'+row.id:'/fraud/cases/'+row.id
    await $fetch(api+path,{method:'DELETE',headers:headers.value})
    notice.value=currentSection.value.title+' '+(activeType.value==='accounts'?'deactivated':activeType.value==='compliance'?'dismissed':'closed')+'.'
    if(selectedRecord.value?.id===row.id) selectedRecord.value=null; await loadRecords()
  } catch(e:any) { error.value=e?.data?.detail || 'Could not complete this action.' } finally { busy.value=false }
}
watch([searchText,statusFilter],()=>page.value=1)
onMounted(async()=>{ await refresh() })
</script>

<template>
  <section class="collection">
    <div class="heading"><p class="eyebrow">DATA INTAKE · TENANT SCOPED</p><h1>Data Collection</h1><p class="muted">প্রতিটি record type-এর Create এবং List আলাদা মেনুতে পরিচালনা করুন। সকল record tenant-scoped এবং audited।</p></div>
    <p v-if="error" class="error" role="alert">{{ error }}</p><p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div class="counts">
      <article v-for="(value,key) in summary.counts" :key="key"><span>{{ String(key).replaceAll('_',' ') }}</span><strong>{{ value }}</strong></article>
    </div>

    <nav class="type-menu" aria-label="Data record types">
      <button v-for="item in visibleSections" :key="item.id" :class="{active:activeType===item.id}" @click="selectSection(item.id,'create')">{{ item.label }}</button>
    </nav>
    <div class="sub-menu">
      <strong>{{ currentSection.label }}</strong>
      <div>
        <button :class="{active:activeView==='create'}" :disabled="!canCreate" @click="selectSection(activeType,'create')">＋ Create {{ currentSection.title }}</button>
        <button :class="{active:activeView==='list'}" :disabled="!can(currentSection.permission)" @click="selectSection(activeType,'list')">☷ {{ currentSection.label }} List</button>
      </div>
    </div>

    <div v-if="activeView==='create'" class="grid">
      <article v-if="activeType==='accounts' && can('banking.write')" class="panel">
        <h2>Create account</h2><form @submit.prevent="submitAccount">
          <label>External account reference</label><input v-model="account.external_ref" required maxlength="120" placeholder="ACC-10001">
          <label>Account type</label><select v-model="account.account_type"><option>savings</option><option>checking</option><option>business</option></select>
          <label>Currency</label><input v-model="account.currency" required minlength="3" maxlength="3">
          <button :disabled="busy">Save account</button>
        </form>
      </article>
      <article v-if="activeType==='transactions' && can('banking.write')" class="panel">
        <h2>Create transaction</h2><form @submit.prevent="submitTransaction">
          <label>Transaction reference</label><input v-model="transaction.external_ref" required maxlength="120">
          <label>Account ID</label><input v-model="transaction.account_id" required placeholder="Account UUID">
          <label>Amount</label><input v-model="transaction.amount" type="number" min="0.0001" step="0.0001" required>
          <label>Currency</label><input v-model="transaction.currency" minlength="3" maxlength="3" required>
          <label>Direction</label><select v-model="transaction.direction"><option value="credit">Credit</option><option value="debit">Debit</option></select>
          <label>Occurred at</label><input v-model="transaction.occurred_at" type="datetime-local" required>
          <label>Channel</label><select v-model="transaction.channel"><option>branch</option><option>online</option><option>mobile</option><option>card</option><option>transfer</option><option>atm</option><option>salary</option><option>merchant</option></select>
          <label>Counterparty reference (optional)</label><input v-model="transaction.counterparty_ref">
          <button :disabled="busy">Save transaction</button>
        </form>
      </article>
      <article v-if="activeType==='compliance' && can('compliance.write')" class="panel">
        <h2>Create compliance case</h2><form @submit.prevent="submitDomain('/compliance/cases',{...compliance,evidence:[{kind:'user_submitted'}]},'compliance.write','Compliance case')">
          <label>Case type</label><select v-model="compliance.case_type"><option>kyc</option><option>aml</option><option>sanctions</option><option>pep</option><option>regulatory</option></select>
          <label>Subject reference</label><input v-model="compliance.subject_ref" required>
          <label>Severity</label><select v-model="compliance.severity"><option>low</option><option>medium</option><option>high</option><option>critical</option></select>
          <label>Summary</label><textarea v-model="compliance.summary" required minlength="5"></textarea>
          <button :disabled="busy">Create compliance case</button>
        </form>
      </article>
      <article v-if="activeType==='support' && can('support.write')" class="panel">
        <h2>Create support ticket</h2><form @submit.prevent="submitDomain('/support/tickets',support,'support.write','Support ticket')">
          <label>Customer reference</label><input v-model="support.customer_ref" required>
          <label>Channel</label><select v-model="support.channel"><option>web</option><option>email</option><option>phone</option><option>branch</option><option>whatsapp</option><option>api</option></select>
          <label>Subject</label><input v-model="support.subject" required minlength="3">
          <label>Description</label><textarea v-model="support.description" required minlength="5"></textarea>
          <label>Priority</label><select v-model="support.priority"><option>low</option><option>normal</option><option>high</option><option>urgent</option></select>
          <button :disabled="busy">Create support ticket</button>
        </form>
      </article>
      <article v-if="activeType==='risk' && can('risk.write')" class="panel">
        <h2>Create risk assessment</h2><form @submit.prevent="submitDomain('/risk/assessments',{...risk,score:Number(risk.score),reasons:risk.reasons.split(';').map(v=>v.trim()).filter(Boolean)},'risk.write','Risk assessment')">
          <label>Subject type</label><select v-model="risk.subject_type"><option>customer</option><option>account</option><option>transaction</option><option>portfolio</option><option>institution</option></select>
          <label>Subject reference</label><input v-model="risk.subject_ref" required>
          <label>Risk domain</label><select v-model="risk.risk_domain"><option>credit</option><option>operational</option><option>liquidity</option><option>market</option><option>transactional</option></select>
          <label>Score (0–100)</label><input v-model="risk.score" type="number" min="0" max="100" step="0.01" required>
          <label>Rating</label><select v-model="risk.rating"><option>unrated</option><option>low</option><option>medium</option><option>high</option><option>critical</option></select>
          <label>Reasons (separate with semicolons)</label><textarea v-model="risk.reasons"></textarea>
          <label>Assessment version</label><input v-model="risk.model_version" required>
          <button :disabled="busy">Create advisory assessment</button>
        </form>
        <p class="muted">Unvalidated score is advisory only and cannot authorize financial actions.</p>
      </article>
      <article v-if="activeType==='fraud' && can('fraud.cases.write')" class="panel">
        <h2>Create fraud investigation case</h2><form @submit.prevent="submitDomain('/fraud/cases',{...fraud,risk_score:Number(fraud.risk_score),reasons:fraud.reasons.split(';').map(v=>v.trim()).filter(Boolean)},'fraud.cases.write','Fraud case')">
          <label>Transaction reference</label><input v-model="fraud.transaction_ref" required>
          <label>Risk score (0–100)</label><input v-model="fraud.risk_score" type="number" min="0" max="100" step="0.01" required>
          <label>Reasons (separate with semicolons)</label><textarea v-model="fraud.reasons"></textarea>
          <button :disabled="busy">Create fraud case</button>
        </form><p class="muted">A case is a review work item, not a confirmed fraud finding. Human review is required.</p>
      </article>
      <article v-if="activeType==='imports' && can('banking.write')" class="panel import-panel">
        <h2>Import CSV / Excel</h2><p class="muted">Maximum 5 MiB and 5,000 rows. Duplicate references are skipped. Invalid rows are reported.</p>
        <label>Data type</label><select v-model="uploadType"><option value="accounts">Accounts</option><option value="transactions">Transactions</option></select>
        <label>Choose .csv or .xlsx</label><input id="data-import-file" type="file" accept=".csv,.xlsx" @change="uploadFile=($event.target as HTMLInputElement).files?.[0] || null">
        <button :disabled="busy || !uploadFile" @click="importFile">{{ busy ? 'Processing…' : 'Validate & import' }}</button>
        <details><summary>Required file columns</summary><p><strong>Accounts:</strong> external_ref, account_type, currency</p><p><strong>Transactions:</strong> external_ref, account_ref, amount, currency, direction, occurred_at, channel. Optional: counterparty_ref.</p></details>
      </article>
      <p v-if="!canCreate" class="muted">আপনার role-এ এই record type তৈরি করার permission নেই।</p>
    </div>

    <section v-else class="list-panel">
      <div class="list-toolbar">
        <div><h2>{{ currentSection.label }} List</h2><p class="muted">{{ filteredRecords.length }} records · tenant-scoped</p></div>
        <div class="filters"><input v-model="searchText" placeholder="Search records…"><select v-if="['compliance','support','risk','fraud'].includes(activeType)" v-model="statusFilter"><option value="">All statuses</option><option v-for="s in (activeType==='support'?['open','assigned','pending_customer','resolved','closed']:activeType==='risk'?['unvalidated','validated']:activeType==='fraud'?['open','investigating','escalated','confirmed','false_positive','closed']:['open','investigating','escalated','closed','dismissed'])" :key="s" :value="s">{{ s }}</option></select><button @click="loadRecords" :disabled="listBusy">↻ Refresh</button></div>
      </div>
      <p v-if="listBusy" class="muted">Loading records…</p>
      <div v-else-if="!pageRecords.length" class="empty">No matching records found.</div>
      <div v-else class="table-wrap"><table><thead><tr><th v-for="col in listColumns" :key="col">{{ labelFor(col) }}</th><th>Action</th></tr></thead><tbody><tr v-for="(row,index) in pageRecords" :key="row.id || index"><td v-for="col in listColumns" :key="col">{{ display(row[col]) }}</td><td class="row-actions"><button class="view-button" @click="openRecord(row)">View</button><button v-if="editableTypes.includes(activeType) && can(currentSection.write)" class="view-button" @click="startEdit(row)">Edit</button><button v-if="editableTypes.includes(activeType) && can(currentSection.write)" class="danger-button" @click="archiveRecord(row)" :disabled="busy">Archive</button></td></tr></tbody></table></div>
      <div class="pagination"><span>Page {{ page }} of {{ pageCount }}</span><div><button :disabled="page<=1" @click="page--">Previous</button><button :disabled="page>=pageCount" @click="page++">Next</button></div></div>
      <article v-if="editingRecord && selectedRecord" class="detail-card"><div class="detail-heading"><h3>Edit {{ currentSection.title }}</h3><button @click="editingRecord=false">Cancel</button></div><form class="edit-form" @submit.prevent="saveEdit"><label v-for="(value,key) in editDraft" :key="key">{{ labelFor(String(key)) }}<textarea v-if="key==='summary' || key==='note'" v-model="editDraft[key]" rows="3"></textarea><input v-else v-model="editDraft[key]"></label><button :disabled="busy">Save changes</button></form></article>
    <article v-if="selectedRecord && !editingRecord" class="detail-card"><div class="detail-heading"><h3>Record details</h3><button @click="selectedRecord=null">Close</button></div><dl><template v-for="(value,key) in selectedRecord" :key="key"><dt>{{ labelFor(String(key)) }}</dt><dd>{{ display(value) }}</dd></template></dl><p v-if="activeType==='risk' && selectedRecord.validation_status!=='validated'" class="warning">Unvalidated advisory score. Do not use for automated financial decisions.</p><p v-if="activeType==='fraud'" class="muted">Investigation record only. A case is not proof of fraud.</p></article>
    </section>
  </section>
</template>

<style scoped>
.collection{display:grid;gap:16px}.heading h1{margin:4px 0}.muted{color:#91a8b1;font-size:13px;line-height:1.5}.counts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.counts article,.panel,.list-panel,.detail-card{background:#10212a;border:1px solid #29424b;border-radius:12px;padding:16px}.counts span{display:block;color:#9bb1b8;font-size:11px;text-transform:capitalize}.counts strong{display:block;color:#79dfbf;font-size:24px;margin-top:6px}.type-menu{display:flex;flex-wrap:wrap;gap:7px;padding:10px;background:#0b1820;border:1px solid #29424b;border-radius:10px}.type-menu button,.sub-menu button,.pagination button,.filters button,.detail-heading button{border:1px solid #34505a;border-radius:7px;background:#142832;color:#b9cbd0;padding:9px 12px;cursor:pointer}.type-menu button.active,.sub-menu button.active{background:#1c4b40;border-color:#65d8b7;color:#b6f4df}.sub-menu{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 15px;background:#12242d;border:1px solid #29424b;border-radius:10px}.sub-menu strong{color:#d8e8e9}.sub-menu div{display:flex;gap:8px}.sub-menu button:disabled{opacity:.35;cursor:not-allowed}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.panel h2,.list-panel h2{margin:0 0 14px;font-size:17px}.panel form{display:grid;gap:8px}.panel label{font-size:12px;color:#a9c0c5}.panel input,.panel select,.panel textarea,.filters input,.filters select{width:100%;padding:10px;border:1px solid #34505a;border-radius:7px;background:#0b1820;color:#eef7f7;margin-bottom:5px}.panel button{padding:11px;border:0;border-radius:7px;background:#65d8b7;color:#08221d;font-weight:700;cursor:pointer}.panel button:disabled{opacity:.5}.import-panel{align-content:start}.import-panel details{margin-top:14px;color:#b5c9cc;font-size:12px}.error{color:#ffaaaa}.notice{color:#82e0c1}.list-toolbar{display:flex;justify-content:space-between;gap:16px;align-items:center}.list-toolbar h2{margin-bottom:4px}.filters{display:flex;gap:8px;align-items:center}.filters input{min-width:180px}.table-wrap{overflow:auto;margin-top:14px}table{width:100%;border-collapse:collapse;font-size:12px;white-space:nowrap}th,td{text-align:left;padding:11px;border-bottom:1px solid #29424b}th{color:#8edfc4;font-weight:700}td{color:#d1dfe1;max-width:260px;overflow:hidden;text-overflow:ellipsis}.row-actions{display:flex;gap:5px}.danger-button{border:1px solid #8b4c4c;background:#3a2024;color:#ffc4c4;border-radius:6px;padding:6px 10px;cursor:pointer}.edit-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.edit-form label{display:grid;gap:5px;color:#a9c0c5;font-size:12px}.edit-form input,.edit-form textarea{width:100%;padding:9px;border:1px solid #34505a;border-radius:7px;background:#0b1820;color:#eef7f7}.edit-form button{grid-column:1/-1;padding:10px;border:0;border-radius:7px;background:#65d8b7;color:#08221d;font-weight:700}.view-button{border:1px solid #4a786c;background:#153b34;color:#b4f1dc;border-radius:6px;padding:6px 10px;cursor:pointer}.empty{padding:30px;text-align:center;color:#9bb1b8}.pagination{display:flex;justify-content:space-between;align-items:center;margin-top:14px;color:#9bb1b8;font-size:12px}.pagination div{display:flex;gap:8px}.pagination button:disabled{opacity:.35}.detail-card{margin-top:18px}.detail-heading{display:flex;justify-content:space-between;align-items:center}.detail-heading h3{margin:0}.detail-card dl{display:grid;grid-template-columns:minmax(140px,220px) 1fr;gap:8px 14px}.detail-card dt{color:#8caab1;font-size:12px}.detail-card dd{margin:0;overflow-wrap:anywhere;font-size:12px}.warning{color:#ffd28b;font-size:12px}@media(max-width:800px){.edit-form{grid-template-columns:1fr}.grid{grid-template-columns:1fr}.counts{grid-template-columns:repeat(2,minmax(0,1fr))}.sub-menu,.list-toolbar{align-items:stretch;flex-direction:column}.filters{flex-wrap:wrap}.filters input{min-width:0}.detail-card dl{grid-template-columns:1fr;gap:4px}.detail-card dd{margin-bottom:8px}}
</style>
