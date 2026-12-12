<script setup lang="ts">
const props = defineProps<{ token: string }>()
const config = useRuntimeConfig()
const headers = computed(() => ({ Authorization: `Bearer ${props.token}` }))
const allowed = ref(false)
const loading = ref(false)
const error = ref('')
const users = ref<any[]>([])
const roles = ref<any[]>([])
const email = ref('')
const roleKey = ref('employee')
const password = ref('')
const issuedPassword = ref('')
const issuedFor = ref('')
const busyId = ref('')
const editTarget = ref<any | null>(null)
const editRole = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [userResult, roleResult]: any[] = await Promise.all([
      $fetch(`${config.public.apiBase}/admin/users`, { headers: headers.value }),
      $fetch(`${config.public.apiBase}/admin/roles`, { headers: headers.value }),
    ])
    users.value = userResult.items || []
    roles.value = roleResult.items || []
    allowed.value = true
    if (!roles.value.some((role: any) => role.role_key === roleKey.value)) {
      roleKey.value = roles.value[0]?.role_key || ''
    }
  } catch (e: any) {
    if (e?.statusCode === 403 || e?.status === 403) {
      allowed.value = false
    } else {
      error.value = 'Could not load user administration. Check API availability.'
    }
  } finally {
    loading.value = false
  }
}

async function createUser() {
  error.value = ''
  issuedPassword.value = ''
  try {
    const body: any = { email: email.value, roles: [roleKey.value] }
    if (password.value) body.password = password.value
    const result: any = await $fetch(`${config.public.apiBase}/admin/users`, {
      method: 'POST', headers: headers.value, body,
    })
    if (result.temporary_password) {
      issuedPassword.value = result.temporary_password
      issuedFor.value = result.email
    }
    email.value = ''
    password.value = ''
    await load()
  } catch (e: any) {
    error.value = e?.data?.detail || 'User could not be created. Check email and role permissions.'
  }
}

async function changeRole(row: any, event: Event) {
  const selected = (event.target as HTMLSelectElement).value
  busyId.value = row.id
  error.value = ''
  try {
    await $fetch(`${config.public.apiBase}/admin/users/${row.id}/roles`, {
      method: 'PUT', headers: headers.value, body: { roles: [selected] },
    })
    await load()
  } catch (e: any) {
    error.value = e?.data?.detail || 'Role assignment failed.'
  } finally {
    busyId.value = ''
  }
}


function openEdit(row: any) {
  editTarget.value = row
  editRole.value = row.role || row.roles?.[0] || 'employee'
}
async function saveEdit() {
  if (!editTarget.value || !editRole.value) return
  const row = editTarget.value
  busyId.value = row.id
  error.value = ''
  try {
    await $fetch(config.public.apiBase + '/admin/users/' + row.id + '/roles', { method:'PUT', headers:headers.value, body:{ roles:[editRole.value] } })
    editTarget.value = null
    await load()
  } catch (e:any) { error.value = e?.data?.detail || 'User role update failed.' }
  finally { busyId.value = '' }
}

async function toggleActive(row: any) {
  busyId.value = row.id
  error.value = ''
  try {
    await $fetch(`${config.public.apiBase}/admin/users/${row.id}/status`, {
      method: 'PATCH', headers: headers.value, body: { active: !row.active },
    })
    await load()
  } catch (e: any) {
    error.value = e?.data?.detail || 'Account status could not be changed.'
  } finally {
    busyId.value = ''
  }
}

async function resetPassword(row: any) {
  busyId.value = row.id
  error.value = ''
  issuedPassword.value = ''
  try {
    const result: any = await $fetch(`${config.public.apiBase}/admin/users/${row.id}/reset-password`, {
      method: 'POST', headers: headers.value,
    })
    issuedPassword.value = result.temporary_password
    issuedFor.value = row.email
  } catch (e: any) {
    error.value = e?.data?.detail || 'Password reset failed.'
  } finally {
    busyId.value = ''
  }
}

onMounted(load)
</script>

<template>
  <section v-if="allowed" class="user-admin">
    <div class="heading">
      <div><p class="eyebrow">IDENTITY & ACCESS MANAGEMENT</p><h2>Users & roles</h2><p class="muted">Create institution users, assign access and manage account status.</p></div>
      <button class="refresh" :disabled="loading" @click="load">{{ loading ? 'Loading…' : 'Refresh' }}</button>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div v-if="issuedPassword" class="credential" role="status">
      <strong>One-time password for {{ issuedFor }}</strong>
      <code>{{ issuedPassword }}</code>
      <p>Copy this now. It will not be shown again; deliver it through a secure channel.</p>
      <button class="dismiss" @click="issuedPassword = ''">Dismiss</button>
    </div>
    <form class="create" @submit.prevent="createUser">
      <div><label for="new-user-email">New user email</label><input id="new-user-email" v-model="email" type="email" required autocomplete="off"></div>
      <div><label for="new-user-role">Role</label><select id="new-user-role" v-model="roleKey" required><option v-for="role in roles" :key="role.role_key" :value="role.role_key">{{ role.name }}</option></select></div>
      <div><label for="new-user-password">Password (optional)</label><input id="new-user-password" v-model="password" type="password" minlength="16" autocomplete="new-password" placeholder="Leave blank to generate"></div>
      <button type="submit" :disabled="!email || !roleKey">Create user</button>
    </form>
    <div v-if="editTarget" class="edit-panel" role="dialog" aria-modal="true" aria-label="Edit user roles">
      <strong>Edit access: {{ editTarget.email }}</strong>
      <label>Assigned role</label><select v-model="editRole"><option v-for="role in roles" :key="role.role_key" :value="role.role_key">{{ role.name }}</option></select>
      <div class="edit-actions"><button class="small-action" :disabled="busyId === editTarget.id" @click="saveEdit">Save changes</button><button class="small-action" @click="editTarget=null">Cancel</button></div>
      <p class="muted">Role changes revoke existing sessions. Email editing is not offered because the backend has no verified email-change workflow.</p>
    </div>
    <div class="user-list">
      <div class="user-row user-head"><span>Email / ID</span><span>Assigned role</span><span>Status / actions</span></div>
      <div v-for="row in users" :key="row.id" class="user-row">
        <div><strong>{{ row.email }}</strong><small>{{ row.id }}</small></div>
        <div><select :value="row.role" :disabled="busyId === row.id" @change="changeRole(row, $event)">
          <option v-for="role in roles" :key="role.role_key" :value="role.role_key">{{ role.name }}</option>
        </select><small>{{ (row.roles || []).join(', ') }}</small></div>
        <div class="actions"><span :class="row.active ? 'active' : 'inactive'">{{ row.active ? 'Active' : 'Disabled' }}</span><button class="small-action" :disabled="busyId === row.id" @click="openEdit(row)">Edit roles</button><button class="small-action" :disabled="busyId === row.id" @click="toggleActive(row)">{{ row.active ? 'Disable' : 'Enable' }}</button><button class="small-action" :disabled="busyId === row.id" @click="resetPassword(row)">Reset password</button></div>
      </div>
      <p v-if="!users.length && !loading" class="muted">No users found.</p>
    </div>
  </section>
</template>

<style scoped>
.user-admin{margin-top:24px;padding:24px;border:1px solid #29454d;border-radius:14px;background:#101d27;color:#edf4f6}.heading{display:flex;justify-content:space-between;align-items:center;gap:16px}.heading h2{margin:6px 0}.eyebrow{font:10px monospace;letter-spacing:.14em;color:#70dfbd}.muted{font-size:12px;color:#9aadb5}.refresh{width:auto;margin:0;padding:10px 15px}.create{display:grid;grid-template-columns:1.4fr 1fr 1.2fr auto;gap:12px;align-items:end;margin:20px 0;padding:16px;background:#0b1821;border:1px solid #29434c;border-radius:10px}label{display:block;font-size:11px;color:#a9bbc0;margin-bottom:7px}input,select{width:100%;min-width:0;background:#09131b;border:1px solid #29434c;border-radius:7px;padding:11px;color:#edf4f6;font-size:12px}.create button{width:auto;margin:0;padding:12px}.user-row{display:grid;grid-template-columns:1.5fr 1fr 1.5fr;gap:12px;align-items:center;padding:12px 8px;border-top:1px solid #27404a;font-size:12px}.user-head{color:#8ba5aa;font:10px monospace;text-transform:uppercase}.user-row strong,.user-row small{display:block;overflow-wrap:anywhere}.user-row small{margin-top:4px;color:#7f969c;font-size:9px}.actions{display:flex;align-items:center;gap:7px;flex-wrap:wrap}.active{color:#70dfbd}.inactive{color:#ff9e9e}.small-action,.dismiss{width:auto;margin:0;padding:7px 9px;font-size:10px;background:#244d49;color:#b7f2df}.edit-panel{margin:16px 0;padding:16px;background:#0b1821;border:1px solid #39735f;border-radius:10px}.edit-panel label{display:block;margin:12px 0 6px;font-size:11px}.edit-panel select{width:100%;background:#09131b;border:1px solid #29434c;border-radius:7px;padding:11px;color:#edf4f6}.edit-actions{display:flex;gap:8px;margin-top:12px}.credential{margin:16px 0;padding:14px;background:#102b25;border:1px solid #39735f;border-radius:9px}.credential code{display:block;margin:10px 0;overflow-wrap:anywhere;color:#a5f3d5}.credential p{font-size:11px;color:#c2d9d1}.dismiss{background:#28423d}.error{color:#ff9e9e;font-size:12px}@media(max-width:850px){.create{grid-template-columns:1fr 1fr}.user-row{grid-template-columns:1fr 1fr}.user-row>div:last-child{grid-column:1/-1}}@media(max-width:560px){.heading{align-items:flex-start;flex-direction:column}.create{grid-template-columns:1fr}.user-row{grid-template-columns:1fr}.user-head{display:none}.user-row>div:last-child{grid-column:auto}}
</style>
