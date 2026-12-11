import { computed, onScopeDispose, ref, watch } from 'vue'
import { api, ApiError, ensureSession, errorText, getSessionScope } from '../api/client'
import { plans, type PlanOutline, type PlanStyle, type PlanView } from '../api/plans'
import { projects, type Project } from '../api/projects'

type Busy = '' | 'generate' | 'confirm' | 'create-project' | 'render' | 'export'
type Address = (planId: string, projectId?: string) => Promise<unknown>
const copyOutline = (rows: PlanOutline[]) => rows.map(row => ({ title: row.title, body: row.body }))

/** Server revisions and confirmation remain authoritative; browser drafts never store confirmation. */
export function useWizard(address: Address) {
  const plan = ref<PlanView | null>(null)
  const project = ref<Project | null>(null)
  const rawText = ref('')
  const style = ref<PlanStyle>('modern')
  const pageCount = ref(6)
  const outline = ref<PlanOutline[]>([])
  const checkedFacts = ref<string[]>([])
  const recent = ref<PlanView[]>([])
  const loading = ref(false)
  const busy = ref<Busy>('')
  const error = ref('')
  const requestId = ref('')
  const listError = ref('')
  const draftNote = ref('')
  const notice = ref('')
  const mode = ref<'mock' | 'real' | null>(null)
  const polling = ref(false)
  /** 轮询连续失败达到上限后置真：进度不再自动更新，但计划、项目与已生成结果都保留。 */
  const pollFailed = ref(false)
  const elapsed = ref(0)
  const conflicted = ref(false)
  let context = 0
  let pollFailures = 0
  let disposed = false
  let scope = ''
  let pollTimer: ReturnType<typeof setTimeout> | undefined
  let waitTimer: ReturnType<typeof setInterval> | undefined
  let generation: AbortController | undefined

  const inputDirty = computed(() => !!plan.value && (rawText.value !== plan.value.rawText ||
    style.value !== plan.value.style || pageCount.value !== plan.value.pageCount))
  const outlineDirty = computed(() => !!plan.value && JSON.stringify(outline.value) !== JSON.stringify(plan.value.outline))
  const dirty = computed(() => inputDirty.value || outlineDirty.value)
  const confirmed = computed(() => !!plan.value && plan.value.status === 'confirmed' &&
    plan.value.confirmedRevision === plan.value.revision && !dirty.value && !conflicted.value)
  const canConfirm = computed(() => !!plan.value?.plan && plan.value.status === 'needs_confirmation' &&
    !dirty.value && !conflicted.value && !busy.value &&
    plan.value.plan.facts.every(fact => checkedFacts.value.includes(fact.id)))
  const canExport = computed(() => confirmed.value && !!project.value?.summary.exportable &&
    project.value.source?.planId === plan.value?.id &&
    project.value.source?.planRevision === plan.value?.confirmedRevision && !busy.value && !polling.value)

  function stopPolling() {
    if (pollTimer) clearTimeout(pollTimer)
    pollTimer = undefined
    polling.value = false
  }
  function apply(value: PlanView) {
    plan.value = value
    rawText.value = value.rawText
    style.value = value.style || 'modern'
    pageCount.value = value.pageCount
    outline.value = copyOutline(value.outline)
    checkedFacts.value = value.status === 'confirmed' ? value.plan?.facts.map(fact => fact.id) || [] : []
    conflicted.value = false
  }
  function report(cause: unknown) {
    error.value = errorText(cause)
    requestId.value = cause instanceof ApiError ? cause.requestId : ''
    if (cause instanceof ApiError && cause.code === 'PLAN_REVISION_CONFLICT') {
      conflicted.value = true
      error.value = '计划已在其他位置更新。你的输入仍保留，请重新载入最新版本后核对。'
    }
  }
  const draftKey = () => scope ? `ycy:wizard:${scope}:${plan.value?.id || 'new'}` : ''
  function restoreDraft() {
    const key = draftKey()
    if (!key) return
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) || 'null')
      if (!saved || saved.revision !== (plan.value?.revision || 0) || typeof saved.rawText !== 'string' ||
          saved.rawText.length > 20000 || !Number.isInteger(saved.pageCount) || saved.pageCount < 1 || saved.pageCount > 10 ||
          !['modern', 'fresh', 'elegant', 'retro', 'lively', 'asymmetric'].includes(saved.style) ||
          !Array.isArray(saved.outline) || saved.outline.length > 10 || saved.outline.some((row: PlanOutline) =>
            !row || typeof row.title !== 'string' || typeof row.body !== 'string' || row.title.length > 80 || row.body.length > 2000)) return
      rawText.value = saved.rawText
      style.value = saved.style
      pageCount.value = saved.pageCount
      outline.value = copyOutline(saved.outline)
      draftNote.value = '已恢复本标签页暂存；未提交的修改仍需重新规划和确认。'
    } catch { draftNote.value = '浏览器暂存不可用，请及时生成规划以保存到服务端。' }
  }
  watch([rawText, style, pageCount, outline], () => {
    if (dirty.value) checkedFacts.value = []
    const key = draftKey()
    if (!key || loading.value) return
    try {
      sessionStorage.setItem(key, JSON.stringify({ revision: plan.value?.revision || 0,
        rawText: rawText.value, style: style.value, pageCount: pageCount.value, outline: outline.value }))
    } catch { draftNote.value = '浏览器暂存不可用，请及时保存；服务端已有内容仍保留。' }
  }, { deep: true })

  async function load(planId?: string, projectId?: string) {
    const token = ++context
    scope = ''
    stopPolling()
    generation?.abort()
    if (waitTimer) clearInterval(waitTimer)
    waitTimer = undefined
    loading.value = true
    busy.value = ''
    error.value = ''; requestId.value = ''; notice.value = ''; draftNote.value = ''; listError.value = ''
    plan.value = null; project.value = null; recent.value = []; checkedFacts.value = []; conflicted.value = false
    pollFailures = 0; pollFailed.value = false
    rawText.value = ''; style.value = 'modern'; pageCount.value = 6; outline.value = []
    try {
      const [, health] = await Promise.all([ensureSession(), api.health()])
      if (disposed || token !== context) return
      scope = getSessionScope()
      mode.value = health.mode
      if (planId) {
        const planDoc = await plans.detail(planId)
        if (disposed || token !== context) return
        if (planDoc.scenario !== 'article_image') throw new Error('这个计划不是横版演示，请返回创建新的多页演示。')
        apply(planDoc)
        restoreDraft()
        if (projectId) {
          const value = await projects.detail(projectId)
          if (disposed || token !== context) return
          if (!value.source || value.source.planId !== planId || value.source.planRevision !== planDoc.confirmedRevision) {
            throw new Error('项目与当前确认版本不匹配，请从当前计划重新生成；原项目仍保留在我的作品中。')
          }
          project.value = value
          schedulePoll()
        }
      } else {
        restoreDraft()
        try {
          const result = await plans.list()
          if (!disposed && token === context) recent.value = result.items.filter(item => item.scenario === 'article_image').slice(0, 6)
        } catch (cause) { if (!disposed && token === context) listError.value = errorText(cause) }
      }
    } catch (cause) { if (!disposed && token === context) report(cause) }
    finally { if (!disposed && token === context) loading.value = false }
  }

  async function act(name: Busy, action: (token: number) => Promise<void>) {
    if (busy.value || loading.value || disposed) return
    const token = context
    busy.value = name; error.value = ''; requestId.value = ''; notice.value = ''; elapsed.value = 0
    const ownWait = name === 'generate' ? setInterval(() => { if (current(token)) elapsed.value += 1 }, 1000) : undefined
    if (ownWait) waitTimer = ownWait
    try { await action(token) }
    catch (cause) { if (!disposed && token === context) report(cause) }
    finally {
      if (ownWait) clearInterval(ownWait)
      if (waitTimer === ownWait) waitTimer = undefined
      if (!disposed && token === context) busy.value = ''
    }
  }
  const current = (token: number) => !disposed && token === context

  async function generate() {
    if (conflicted.value) return
    if (!rawText.value.trim() || rawText.value.length > 20000 || !Number.isInteger(pageCount.value) || pageCount.value < 1 || pageCount.value > 10) {
      error.value = '请填写1–20000字资料，并选择1–10页。'; return
    }
    await act('generate', async token => {
      let value = plan.value
      if (!value) {
        value = await plans.create({ rawText: rawText.value, scenario: 'article_image', style: style.value, pageCount: pageCount.value })
        if (!current(token)) return
        apply(value)
        try { sessionStorage.removeItem(`ycy:wizard:${scope}:new`) } catch { /* current server draft is saved */ }
        await address(value.id)
      } else if (dirty.value) {
        const sourceChanged = rawText.value !== value.rawText || pageCount.value !== value.pageCount
        value = await plans.patch(value.id, { expectedRevision: value.revision,
          ...(rawText.value !== value.rawText ? { rawText: rawText.value } : {}),
          ...(style.value !== value.style ? { style: style.value } : {}),
          ...(pageCount.value !== value.pageCount ? { pageCount: pageCount.value } : {}),
          ...(!sourceChanged && outlineDirty.value ? { outline: copyOutline(outline.value) } : {}) })
        if (!current(token)) return
        apply(value); project.value = null; stopPolling()
        await address(value.id)
      }
      if (!current(token)) return
      generation = new AbortController()
      value = await plans.generate(value.id, value.revision, generation.signal)
      if (!current(token)) return
      apply(value)
      project.value = null; stopPolling()
      await address(value.id)
      if (!current(token)) return
      notice.value = value.status === 'needs_input' ? '请根据追问补充原文或大纲，再重新规划。' : '规划已保存。请核对大纲与事实，再集中确认。'
    })
  }
  async function confirm() {
    if (!canConfirm.value || !plan.value) return
    const value = plan.value
    await act('confirm', async token => {
      const result = await plans.confirm(value.id, value.revision, [...checkedFacts.value])
      if (current(token)) { apply(result); notice.value = '事实已确认，可以开始生成全部页面。' }
    })
  }
  async function createProject() {
    if (!confirmed.value || !plan.value) return
    const value = plan.value
    await act('create-project', async token => {
      const result = await projects.fromPlan(value.id, value.revision)
      if (!current(token)) return
      project.value = result.project
      await address(value.id, result.project.id)
      if (!current(token)) return
      notice.value = result.render.failed.length ? '部分页面未排上队，可稍后重试未完成页面；已完成页面会保留。' :
        result.created ? '项目已创建，正在逐页生成。' : '已恢复该确认版本的原项目。'
      schedulePoll()
    })
  }
  function schedulePoll(delay = 1500) {
    stopPolling()
    if (!project.value?.pages.some(page => page.activeJob)) return
    polling.value = true
    pollTimer = setTimeout(() => { void refreshProject(true) }, delay)
  }
  /**
   * 读取项目进度。单次失败不再直接停止：连续失败最多重试 3 次（间隔 1s、2s），
   * 仍失败才停止并保留明确错误，由 resumePolling() 手动恢复。
   */
  async function refreshProject(quiet = false) {
    const id = project.value?.id
    const token = context
    if (!id) return
    if (!quiet) { error.value = ''; requestId.value = '' }
    try {
      const value = await projects.detail(id)
      if (!current(token) || project.value?.id !== id) return
      project.value = value
      pollFailures = 0
      pollFailed.value = false
      schedulePoll()
    } catch (cause) {
      if (!current(token)) return
      pollFailures += 1
      if (pollFailures < 3) {
        // 保留现有项目与已生成结果，短暂退避后再试
        schedulePoll(1000 * pollFailures)
        return
      }
      stopPolling()
      pollFailed.value = true
      report(cause)
      notice.value = '读取进度中断，页面可能仍在生成。请点「恢复进度」继续查看；已生成的结果不受影响。'
    }
  }
  /** 手动恢复：重新读取详情；若仍有生成任务就把轮询接上。 */
  async function resumePolling() {
    if (polling.value) return
    pollFailed.value = false
    pollFailures = 0
    notice.value = ''
    await refreshProject()
  }
  async function retry(pageId?: string) {
    if (!project.value || dirty.value || conflicted.value) return
    const value = project.value
    await act('render', async token => {
      if (pageId) {
        const page = value.pages.find(item => item.id === pageId)
        if (!page || page.previewFresh || page.activeJob || page.confirmedRevision !== page.revision) return
        await api.start(page.id, 'render', page.revision, crypto.randomUUID())
      } else {
        const result = await projects.render(value.id)
        if (current(token) && result.failed.length) notice.value = result.failed.map(row => row.message).join('；')
      }
      if (current(token)) await refreshProject()
    })
  }
  async function download(format: 'pptx' | 'pdf') {
    if (!canExport.value || !project.value) return
    const value = project.value
    await act('export', async token => {
      const result = await (format === 'pptx' ? projects.exportPptx : projects.exportPdf)(value.id, value.revision, value.title)
      if (current(token)) notice.value = `已下载${result.pages || value.pages.length}页${format.toUpperCase()}。`
    })
  }
  function dispose() {
    disposed = true; context++; scope = ''; generation?.abort(); stopPolling()
    if (waitTimer) clearInterval(waitTimer)
  }
  onScopeDispose(dispose)
  return { plan, project, rawText, style, pageCount, outline, checkedFacts, recent, loading, busy, error, requestId,
    listError, draftNote, notice, mode, polling, pollFailed, elapsed, conflicted, inputDirty, dirty, confirmed, canConfirm, canExport,
    load, generate, confirm, createProject, refreshProject, resumePolling, retry, download }
}
