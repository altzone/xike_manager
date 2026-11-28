<template>
  <div class="space-y-5">
    <div class="flex items-start justify-between gap-4 flex-wrap">
      <p class="hint max-w-2xl">{{ t('lag.tip') }}</p>
      <Btn v-if="can('lag')" variant="primary" icon="plus" @click="openCreate">{{ t('lag.create') }}</Btn>
      <Badge v-else-if="auth.isAdmin && sw.readOnly('lag')" tone="neutral" :title="t('v2.readOnlyTip')"><Icon name="lock" :size="12" /> {{ t('v2.readOnly') }}</Badge>
    </div>

    <div v-if="groups.length" class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div v-for="g in groups" :key="g.key" class="card">
        <div class="card-head items-center">
          <div class="flex items-center gap-3 min-w-0">
            <span class="w-11 h-11 rounded-lg flex items-center justify-center font-semibold shrink-0" :class="g.allUp ? 'bg-ok-soft text-ok-ink' : 'bg-warn-soft text-warn-ink'">G{{ g.id }}</span>
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <input v-if="auth.isAdmin" v-model="names[g.id]" @blur="rename(g.id)" @keydown.enter="$event.target.blur()" maxlength="64" :aria-label="`${t('lag.name')} – LAG ${g.id}`"
                  class="bg-transparent border-0 border-b border-transparent hover:border-line-strong focus:border-accent outline-none font-semibold text-ink px-0 py-0 w-44 truncate"
                  :placeholder="`LAG ${g.id}`" />
                <span v-else class="font-semibold text-ink truncate">{{ names[g.id] || `LAG ${g.id}` }}</span>
                <Badge :tone="g.mode === 2 ? 'accent' : 'neutral'">{{ g.mode === 2 ? t('lag.lacp') : t('lag.static') }}</Badge>
              </div>
              <p class="hint">{{ g.ports.length === 1 ? t('lag.memberOne') : t('lag.members', { n: g.ports.length }) }} · {{ g.ports.reduce((s, p) => s + (p.port >= 9 ? 10 : 2.5), 0) }}G</p>
            </div>
          </div>
          <Btn v-if="can('lag')" variant="ghost" size="sm" icon="trash" icon-only :aria-label="t('common.remove')" class="hover:text-danger" @click="removeGroup(g)" />
        </div>
        <div class="px-4 py-3 flex gap-2 flex-wrap">
          <div v-for="p in g.ports" :key="p.port" class="flex-1 min-w-[72px] rounded-lg border p-2.5 text-center" :class="p.state === 1 ? 'border-ok/50 bg-ok-soft' : 'border-line bg-surface-2'">
            <div class="text-sm font-semibold" :class="p.state === 1 ? 'text-ok-ink' : 'text-muted'">{{ p.port >= 9 ? 'SFP+' : 'P' }}{{ p.port }}</div>
            <div class="text-[10px] mt-0.5" :class="p.state === 1 ? 'text-ok' : 'text-faint'">{{ p.state === 1 ? t('lag.active') : t('ports.down') }}</div>
            <div v-if="g.mode === 2" class="text-[10px] text-muted mt-0.5">{{ p.timeout === 0 ? t('lag.fast') : t('lag.slow') }}</div>
          </div>
        </div>
      </div>
    </div>
    <div v-else class="card">
      <EmptyState icon="lag" :title="loadError ? t('common.failedLoad') : t('lag.noGroups')" :text="loadError || (can('lag') ? t('lag.createDesc') : '')">
        <Btn v-if="loadError" size="sm" icon="refresh" @click="load">{{ t('ui.retry') }}</Btn>
        <Btn v-else-if="can('lag')" variant="primary" icon="plus" @click="openCreate">{{ t('lag.create') }}</Btn>
      </EmptyState>
    </div>

    <div class="card card-body flex items-center gap-4 flex-wrap">
      <div class="flex-1 min-w-[200px]">
        <h3 class="h2">{{ t('lag.priority') }}</h3><p class="hint">{{ t('lag.priorityDesc') }}</p>
      </div>
      <input v-model.number="systemPriority" type="number" min="0" max="65535" :disabled="!can('lag')" class="input input-sm num w-28" />
      <Btn v-if="can('lag')" size="sm" @click="applyPriority">{{ t('lag.save') }}</Btn>
    </div>

    <!-- Create -->
    <Modal :open="modal" :title="t('lag.create')" @close="modal = false">
      <div class="space-y-4">
        <div>
          <label class="label" for="lag-name">{{ t('lag.name') }}</label>
          <input id="lag-name" v-model.trim="draft.name" maxlength="64" class="input" :placeholder="t('lag.namePlaceholder')" autofocus />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="label" for="lag-group">{{ t('lag.groupNum') }}</label>
            <select id="lag-group" v-model.number="draft.id" class="select"><option v-for="n in availableGroupIds" :key="n" :value="n">LAG {{ n }}</option></select>
          </div>
          <div v-if="draft.mode === 2">
            <label class="label" for="lag-timeout">{{ t('lag.timeout') }}</label>
            <select id="lag-timeout" v-model.number="draft.timeout" class="select"><option :value="0">{{ t('lag.timeoutShort') }}</option><option :value="1">{{ t('lag.timeoutLong') }}</option></select>
          </div>
        </div>
        <div role="group" aria-labelledby="lag-mode-label">
          <span id="lag-mode-label" class="label">{{ t('lag.mode') }}</span>
          <div class="grid grid-cols-2 gap-2">
            <button v-for="m in [2, 1]" :key="m" type="button" @click="draft.mode = m" :aria-pressed="draft.mode === m" class="rounded-lg border-2 p-3 text-start transition" :class="draft.mode === m ? 'border-accent bg-accent-soft' : 'border-line hover:border-line-strong'">
              <div class="text-sm font-semibold" :class="draft.mode === m ? 'text-accent-ink' : 'text-ink'">{{ m === 2 ? t('lag.lacp') : t('lag.static') }}</div>
              <div class="hint mt-0.5">{{ m === 2 ? t('lag.lacpDesc') : t('lag.staticDesc') }}</div>
            </button>
          </div>
        </div>
        <div role="group" aria-labelledby="lag-ports-label">
          <span id="lag-ports-label" class="label">{{ t('lag.selectPorts') }}</span>
          <div class="grid grid-cols-5 gap-2">
            <button v-for="p in availablePorts" :key="p.port" type="button" @click="togglePort(p.port)" :aria-pressed="draft.ports.includes(p.port)" class="rounded-lg border-2 py-2 text-center text-xs font-semibold transition"
              :class="draft.ports.includes(p.port) ? 'border-accent bg-accent-soft text-accent-ink' : 'border-line text-muted hover:border-line-strong'">
              {{ p.port >= 9 ? 'SFP+' : 'P' }}{{ p.port }}
              <div class="text-[10px] font-normal opacity-70">{{ p.port >= 9 ? '10G' : '2.5G' }}</div>
            </button>
          </div>
          <p v-if="draft.ports.length < 2" class="hint mt-2">{{ t('lag.minPorts') }}</p>
          <p v-if="mixedMedia" class="text-xs text-warn-ink bg-warn-soft px-3 py-2 rounded-lg mt-2">{{ t('lag.mixedMedia') }}</p>
          <p v-if="draft.ports.includes(1)" class="text-xs text-warn-ink bg-warn-soft px-3 py-2 rounded-lg mt-2">{{ t('lag.mgmtWarn') }}</p>
        </div>
      </div>
      <template #footer>
        <Btn @click="modal = false">{{ t('common.cancel') }}</Btn>
        <Btn variant="primary" :disabled="draft.ports.length < 2" :loading="applying" @click="createGroup">{{ t('vlans.create') }}</Btn>
      </template>
    </Modal>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { api } from '../composables/useApi.js'
import { useToast } from '../composables/useToast.js'
import { useConfirm } from '../composables/useConfirm.js'
import { useAuthStore } from '../stores/auth.js'
import { useSwitchesStore } from '../stores/switches.js'
import { useI18n } from '../i18n/index.js'
import Btn from '../components/ui/Btn.vue'
import Badge from '../components/ui/Badge.vue'
import Icon from '../components/ui/Icon.vue'
import Modal from '../components/ui/Modal.vue'
import EmptyState from '../components/ui/EmptyState.vue'

const props = defineProps({ switchId: Number })
const { t } = useI18n()
const toast = useToast()
const { confirm } = useConfirm()
const auth = useAuthStore()
const sw = useSwitchesStore()
// admin and the setting is changeable on this switch's firmware (2.0.0.x: see read_only from the backend)
const can = (feature) => auth.isAdmin && !sw.readOnly(feature)

const allPorts = ref([])
const names = ref({})
const savedNames = ref({})
const systemPriority = ref(32768)
const modal = ref(false)
const applying = ref(false)
const loadError = ref('')
const draft = reactive({ id: 1, name: '', mode: 2, timeout: 0, ports: [] })

// A port is in a group as soon as its type is static LAG (1) or LACP (2). The groups are 0-15,
// group 0 included: on 2.0.0.x (issue #3) and on 1.0.0.x too (a 1.0.0.6 SKS3200-8E2X reports the
// members of an LACP group made on its own page as group 0). A static group and an LACP group of
// the same number are two groups (the switch keeps them apart).
const FIRST_GROUP = 0
const groups = computed(() => {
  const map = {}
  allPorts.value.filter(p => p.type > 0 && p.group >= FIRST_GROUP).forEach(p => {
    const key = `${p.type}-${p.group}`
    if (!map[key]) map[key] = { key, id: p.group, mode: p.type, ports: [], allUp: true }
    map[key].ports.push(p)
    if (p.state !== 1) map[key].allUp = false
  })
  return Object.values(map).sort((a, b) => a.id - b.id || b.mode - a.mode)
})
const usedPorts = computed(() => new Set(groups.value.flatMap(g => g.ports.map(p => p.port))))
const availablePorts = computed(() => allPorts.value.filter(p => !usedPorts.value.has(p.port)))
const availableGroupIds = computed(() => {
  const used = new Set(groups.value.map(g => g.id))
  return Array.from({ length: 16 - FIRST_GROUP }, (_, i) => i + FIRST_GROUP).filter(i => !used.has(i))
})
const mixedMedia = computed(() => draft.ports.some(p => p >= 9) && draft.ports.some(p => p < 9))

function togglePort(port) { const i = draft.ports.indexOf(port); i >= 0 ? draft.ports.splice(i, 1) : draft.ports.push(port) }

async function load() {
  try {
    const data = await api(`/api/switches/${props.switchId}/lag`)
    const prio = data.system_priority === '' || data.system_priority == null ? NaN : Number(data.system_priority)
    systemPriority.value = Number.isFinite(prio) ? prio : 32768  // 0 is a valid priority
    allPorts.value = data.ports
    names.value = { ...(data.group_names || {}) }
    savedNames.value = { ...(data.group_names || {}) }
    loadError.value = ''
  } catch (e) { loadError.value = e.message }
}

function openCreate() {
  Object.assign(draft, { id: availableGroupIds.value[0] ?? FIRST_GROUP, name: '', mode: 2, timeout: 0, ports: [] })
  modal.value = true
}

function rowsPayload(mapper) {
  return allPorts.value.map(p => ({ port: p.port, type: p.type, timeout: p.timeout, priority: p.priority ?? 128, group: p.group, ...(mapper(p) || {}) }))
}

async function createGroup() {
  applying.value = true
  try {
    const ports = rowsPayload(p => draft.ports.includes(p.port) ? { type: draft.mode, group: draft.id, timeout: draft.timeout } : null)
    const group_names = { ...savedNames.value, [draft.id]: draft.name || `LAG ${draft.id}` }
    const res = await api(`/api/switches/${props.switchId}/lag`, { method: 'POST', body: JSON.stringify({ system_priority: systemPriority.value, ports, group_names }) })
    modal.value = false
    toast.success(t('lag.created'))
    for (const w of res.warnings || []) toast.error(w)
    await load()
  } catch (e) { toast.error(e.message); load() }  // a refused change may still have reached the switch
  finally { applying.value = false }
}

async function removeGroup(g) {
  if (!await confirm({ title: t('common.remove'), message: t('lag.removeConfirm', { id: g.id }), danger: true, confirmText: t('common.remove') })) return
  try {
    const members = new Set(g.ports.map(p => p.port))
    const ports = rowsPayload(p => members.has(p.port) ? { type: 0, group: 0, timeout: 0 } : null)
    const res = await api(`/api/switches/${props.switchId}/lag`, { method: 'POST', body: JSON.stringify({ system_priority: systemPriority.value, ports }) })
    toast.success(t('lag.removed'))
    for (const w of res.warnings || []) toast.error(w)
    await load()
  } catch (e) { toast.error(e.message); load() }
}

async function rename(id) {
  if ((names.value[id] || '') === (savedNames.value[id] || '')) return
  try {
    const res = await api(`/api/switches/${props.switchId}/lag/names`, { method: 'PUT', body: JSON.stringify({ group_names: { [id]: names.value[id] || `LAG ${id}` } }) })
    savedNames.value = { ...res.group_names }
    toast.success(t('lag.renamed'))
  } catch (e) { toast.error(e.message) }
}

async function applyPriority() {
  try {
    const res = await api(`/api/switches/${props.switchId}/lag`, { method: 'POST', body: JSON.stringify({ system_priority: systemPriority.value, ports: rowsPayload(() => null) }) })
    toast.success(t('lag.priorityUpdated'))
    for (const w of res.warnings || []) toast.error(w)
  } catch (e) { toast.error(e.message); load() }
}

onMounted(load)
</script>
