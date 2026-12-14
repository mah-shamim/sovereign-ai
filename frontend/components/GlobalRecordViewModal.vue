<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'

const props = withDefaults(defineProps<{
  open: boolean
  title?: string
  record: Record<string, any> | null
  notice?: string
  loading?: boolean
  error?: string
}>(), {
  title: 'Record details',
  notice: '',
  loading: false,
  error: '',
})

const emit = defineEmits<{ close: [] }>()

function labelFor(key: string) {
  return key.replaceAll('_', ' ').replace(/\b\w/g, char => char.toUpperCase())
}

function formatValue(value: any): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  return String(value)
}

function onKeydown(event: KeyboardEvent) {
  if (props.open && event.key === 'Escape') emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="record-modal-backdrop" @click.self="emit('close')">
      <section class="record-modal" role="dialog" aria-modal="true" aria-labelledby="record-modal-title" tabindex="-1">
        <header class="record-modal-header">
          <div>
            <p class="record-modal-eyebrow">TENANT-SCOPED RECORD</p>
            <h2 id="record-modal-title">{{ title }}</h2>
          </div>
          <button class="record-modal-close" type="button" aria-label="Close record details" @click="emit('close')">×</button>
        </header>

        <p v-if="notice" class="record-modal-notice">{{ notice }}</p>
        <p v-if="loading" class="record-modal-state" role="status">Loading complete record details…</p>
        <p v-if="error" class="record-modal-error" role="alert">{{ error }}</p>

        <dl v-if="record && Object.keys(record).length" class="record-modal-fields">
          <template v-for="(value, key) in record" :key="String(key)">
            <div class="record-modal-field">
              <dt>{{ labelFor(String(key)) }}</dt>
              <dd><pre>{{ formatValue(value) }}</pre></dd>
            </div>
          </template>
        </dl>
        <p v-else-if="!loading && !error" class="record-modal-state">No record details are available.</p>

        <footer class="record-modal-footer">
          <span>Information shown is limited to fields returned by the authorized API.</span>
          <button type="button" @click="emit('close')">Close</button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style>
.record-modal-backdrop{position:fixed;inset:0;z-index:10000;display:flex;align-items:center;justify-content:center;padding:20px;background:rgba(2,8,13,.78);backdrop-filter:blur(5px)}
.record-modal{width:min(900px,100%);max-height:min(86vh,900px);overflow:auto;background:#10212a;border:1px solid #39736b;border-radius:14px;box-shadow:0 24px 90px rgba(0,0,0,.55);color:#edf4f6;padding:22px}
.record-modal-header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;padding-bottom:14px;border-bottom:1px solid #29424b}
.record-modal-eyebrow{margin:0 0 6px;color:#70dfbd;font:10px monospace;letter-spacing:.14em}
.record-modal-header h2{margin:0;font-size:20px;overflow-wrap:anywhere}
.record-modal-close{flex:0 0 36px;width:36px;height:36px;margin:0;padding:0;border:1px solid #45616a;border-radius:8px;background:#172f39;color:#edf4f6;font-size:25px;line-height:1;cursor:pointer}
.record-modal-notice,.record-modal-state,.record-modal-error{font-size:12px;line-height:1.6;padding:10px 12px;border-radius:8px;background:#172f39;color:#c9dadd;overflow-wrap:anywhere}
.record-modal-notice{border-left:3px solid #d6c18a;color:#e8d7a9}
.record-modal-error{border-left:3px solid #ff9e9e;color:#ffbaba}
.record-modal-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:16px 0}
.record-modal-field{min-width:0;padding:12px;background:#0b1820;border:1px solid #29424b;border-radius:8px}
.record-modal-field dt{margin-bottom:7px;color:#8edfc4;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em}
.record-modal-field dd{margin:0;min-width:0;color:#edf4f6;font-size:12px;overflow-wrap:anywhere}
.record-modal-field pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;line-height:1.55}
.record-modal-footer{display:flex;justify-content:space-between;align-items:center;gap:14px;padding-top:14px;border-top:1px solid #29424b;color:#829da3;font-size:10px;line-height:1.5}
.record-modal-footer button{flex:0 0 auto;margin:0;padding:9px 16px;border:0;border-radius:7px;background:#65d8b7;color:#08221d;font-weight:700;cursor:pointer}
@media(max-width:650px){.record-modal-backdrop{padding:10px;align-items:flex-end}.record-modal{max-height:90vh;padding:16px;border-radius:14px 14px 8px 8px}.record-modal-fields{grid-template-columns:1fr}.record-modal-header h2{font-size:17px}.record-modal-footer{align-items:flex-start;flex-direction:column}.record-modal-footer button{width:100%}}
</style>
