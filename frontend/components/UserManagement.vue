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
const permissionCatalog = ref<string[]>([])
const selectedRoleKey = ref('')
const selectedPermissions = ref<string[]>([])
const roleReadOnly = ref(true)
const roleName = ref('')
const roleKeyDraft = ref('')
const roleBusy = ref(false)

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
    const permissionResult: any = await $fetch(`${config.public.apiBase}/admin/permissions`, { headers: headers.value })
    permissionCatalog.value = permissionResult.items || []
    allowed.value = true
    if (!selectedRoleKey.value && roles.value.length) await selectRole(roles.value[0].role_key)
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

async function selectRole(roleKey: string) {
  selectedRoleKey.value = roleKey
  selectedPermissions.value = []
  try {
    const result: any = await $fetch(`${config.public.apiBase}/admin/roles/${encodeURIComponent(roleKey)}/permissions`, { headers: headers.value })
    selectedPermissions.value = result.permission_keys || []
    roleReadOnly.value = !!result.read_only
  } catch (e: any) {
    error.value = e?.data?.detail || 'Could not load role permissions.'
  }
}

function togglePermission(key: string, checked: boolean) {
  if (checked && !selectedPermissions.value.includes(key)) selectedPermissions.value.push(key)
  if (!checked) selectedPermissions.value = selectedPermissions.value.filter(item => item !== key)
}

async function saveRolePermissions() {
  if (!selectedRoleKey.value || roleReadOnly.value) return
  roleBusy.value = true
  error.value = ''
  try {
    await $fetch(`${config.public.apiBase}/admin/roles/${encodeURIComponent(selectedRoleKey.value)}/permissions`, {
      method: 'PUT', headers: headers.value, body: { permission_keys: selectedPermissions.value },
    })
    await selectRole(selectedRoleKey.value)
  } catch (e: any) {
    error.value = e?.data?.detail || 'Role permissions could not be saved.'
  } finally { roleBusy.value = false }
}

async function createRole() {
  roleBusy.value = true
  error.value = ''
  try {
    const result: any = await $fetch(`${config.public.apiBase}/admin/roles`, {
      method: 'POST', headers: headers.value, body: { name: roleName.value, ...(roleKeyDraft.value ? { role_key: roleKeyDraft.value } : {}) },
    })
    roleName.value = ''
    roleKeyDraft.value = ''
    await load()
    await selectRole(result.role_key)
  } catch (e: any) {
    error.value = e?.data?.detail || 'Custom role could not be created.'
  } finally { roleBusy.value = false }
}

async function deleteRole() {
  if (!selectedRoleKey.value || roleReadOnly.value) return
  if (!confirm(`Delete custom role "${selectedRoleKey.value}"? This cannot be undone.`)) return
  roleBusy.value = true
  error.value = ''
  try {
    await $fetch(`${config.public.apiBase}/admin/roles/${encodeURIComponent(selectedRoleKey.value)}`, { method: 'DELETE', headers: headers.value })
    selectedRoleKey.value = ''
    await load()
  } catch (e: any) {
    error.value = e?.data?.detail || 'Role could not be deleted. Reassign users first.'
  } finally { roleBusy.value = false }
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
    <section class="role-permissions">
      <div class="role-title"><div><h3>Role-wise CRUD permissions</h3><p class="muted">Select a role, then grant only the operations it needs. Shared/system roles are read-only.</p></div></div>
      <form class="role-create" @submit.prevent="createRole">
        <input v-model="roleName" required minlength="2" maxlength="80" placeholder="New custom role name">
        <input v-model="roleKeyDraft" maxlength="64" pattern="[a-z][a-z0-9_]{1,63}" placeholder="Optional role key">
        <button type="submit" :disabled="roleBusy || !roleName.trim()">Create role</button>
      </form>
      <div class="role-editor">
        <aside class="role-picker">
          <button v-for="role in roles" :key="role.role_key" type="button" :class="{selected:selectedRoleKey===role.role_key}" @click="selectRole(role.role_key)">{{ role.name }} <small>{{ role.role_key }}</small></button>
        </aside>
        <div class="permission-editor" v-if="selectedRoleKey">
          <div class="permission-toolbar"><strong>{{ selectedRoleKey }}</strong><span v-if="roleReadOnly" class="readonly">Read-only system role</span></div>
          <div class="permission-grid">
            <label v-for="permission in permissionCatalog" :key="permission" class="permission-item">
              <input type="checkbox" :checked="selectedPermissions.includes(permission)" :disabled="roleReadOnly || roleBusy" @change="togglePermission(permission, ($event.target as HTMLInputElement).checked)">
              <span>{{ permission }}</span>
            </label>
          </div>
          <div class="role-actions">
            <button type="button" :disabled="roleReadOnly || roleBusy" @click="saveRolePermissions">Save permissions</button>
            <button type="button" class="delete-role" :disabled="roleReadOnly || roleBusy" @click="deleteRole">Delete custom role</button>
          </div>
          <p class="muted">Permission changes apply on the next login/session refresh. Backend endpoint checks remain authoritative.</p>
        </div>
        <p v-else class="muted">Create a custom role or select an existing role.</p>
      </div>
    </section>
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
.role-permissions{margin:20px 0;padding:16px;background:#0b1821;border:1px solid #29434c;border-radius:10px}.role-title h3{margin:0 0 6px}.role-create{display:grid;grid-template-columns:1.2fr 1fr auto;gap:8px;margin:14px 0}.role-create button,.role-actions button{width:auto;margin:0;padding:10px}.role-editor{display:grid;grid-template-columns:minmax(150px,240px) 1fr;gap:14px}.role-picker{display:grid;align-content:start;gap:6px}.role-picker button{text-align:left;background:#142832;border:1px solid #34505a;color:#d1dfe1;border-radius:7px;padding:9px;cursor:pointer}.role-picker button.selected{border-color:#70dfbd;background:#183b35}.role-picker small{display:block;color:#8ca6aa;font-size:9px;margin-top:4px}.permission-toolbar{display:flex;justify-content:space-between;gap:10px;align-items:center}.readonly{font-size:10px;color:#d9c58a}.permission-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:12px 0}.permission-item{display:flex;align-items:center;gap:8px;padding:8px;background:#12232e;border:1px solid #27434b;border-radius:6px;overflow-wrap:anywhere}.permission-item input{width:auto;min-width:0}.permission-item span{font-size:11px}.role-actions{display:flex;gap:8px;flex-wrap:wrap}.role-actions .delete-role{background:#4a282c;color:#ffc2c2}.user-admin{margin-top:24px;padding:24px;border:1px solid #29454d;border-radius:14px;background:#101d27;color:#edf4f6}.heading{display:flex;justify-content:space-between;align-items:center;gap:16px}.heading h2{margin:6px 0}.eyebrow{font:10px monospace;letter-spacing:.14em;color:#70dfbd}.muted{font-size:12px;color:#9aadb5}.refresh{width:auto;margin:0;padding:10px 15px}.create{display:grid;grid-template-columns:1.4fr 1fr 1.2fr auto;gap:12px;align-items:end;margin:20px 0;padding:16px;background:#0b1821;border:1px solid #29434c;border-radius:10px}label{display:block;font-size:11px;color:#a9bbc0;margin-bottom:7px}input,select{width:100%;min-width:0;background:#09131b;border:1px solid #29434c;border-radius:7px;padding:11px;color:#edf4f6;font-size:12px}.create button{width:auto;margin:0;padding:12px}.user-row{display:grid;grid-template-columns:1.5fr 1fr 1.5fr;gap:12px;align-items:center;padding:12px 8px;border-top:1px solid #27404a;font-size:12px}.user-head{color:#8ba5aa;font:10px monospace;text-transform:uppercase}.user-row strong,.user-row small{display:block;overflow-wrap:anywhere}.user-row small{margin-top:4px;color:#7f969c;font-size:9px}.actions{display:flex;align-items:center;gap:7px;flex-wrap:wrap}.active{color:#70dfbd}.inactive{color:#ff9e9e}.small-action,.dismiss{width:auto;margin:0;padding:7px 9px;font-size:10px;background:#244d49;color:#b7f2df}.edit-panel{margin:16px 0;padding:16px;background:#0b1821;border:1px solid #39735f;border-radius:10px}.edit-panel label{display:block;margin:12px 0 6px;font-size:11px}.edit-panel select{width:100%;background:#09131b;border:1px solid #29434c;border-radius:7px;padding:11px;color:#edf4f6}.edit-actions{display:flex;gap:8px;margin-top:12px}.credential{margin:16px 0;padding:14px;background:#102b25;border:1px solid #39735f;border-radius:9px}.credential code{display:block;margin:10px 0;overflow-wrap:anywhere;color:#a5f3d5}.credential p{font-size:11px;color:#c2d9d1}.dismiss{background:#28423d}.error{color:#ff9e9e;font-size:12px}@media(max-width:850px){.role-editor{grid-template-columns:1fr}.role-picker{grid-template-columns:repeat(2,minmax(0,1fr))}.role-create{grid-template-columns:1fr}.permission-grid{grid-template-columns:1fr}.create{grid-template-columns:1fr 1fr}.user-row{grid-template-columns:1fr 1fr}.user-row>div:last-child{grid-column:1/-1}}@media(max-width:560px){.heading{align-items:flex-start;flex-direction:column}.create{grid-template-columns:1fr}.user-row{grid-template-columns:1fr}.user-head{display:none}.user-row>div:last-child{grid-column:auto}}
</style>
