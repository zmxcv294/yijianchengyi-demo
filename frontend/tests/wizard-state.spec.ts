import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiError } from '../src/api/client'
import type { PlanView } from '../src/api/plans'
import type { FromPlanResult, Project, ProjectPage } from '../src/api/projects'
import { useWizard } from '../src/composables/useWizard'

const mock = vi.hoisted(() => ({
  scope: 'scope_A_123', ensureSession: vi.fn(), health: vi.fn(), start: vi.fn(),
  plans: { list: vi.fn(), detail: vi.fn(), create: vi.fn(), patch: vi.fn(), generate: vi.fn(), confirm: vi.fn() },
  projects: { detail: vi.fn(), fromPlan: vi.fn(), render: vi.fn(), exportPptx: vi.fn(), exportPdf: vi.fn() },
}))
vi.mock('../src/api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../src/api/client')>(),
  ensureSession: mock.ensureSession, getSessionScope: () => mock.scope,
  api: { health: mock.health, start: mock.start },
}))
vi.mock('../src/api/plans', () => ({ plans: mock.plans }))
vi.mock('../src/api/projects', () => ({ projects: mock.projects }))

const stamp = '2026-12-09T10:00:00Z'
const factIds = ['time', 'location', 'organizer']
const GENERAL_TITLE = '中小企业数字化转型'
const GENERAL_RAW = '标题：中小企业数字化转型。正文：分析企业的日常成本。识别自动化机会。汇总订单与库存。梳理客户服务流程。核对风险。提出后续改进建议。'
const GENERAL_OUTLINE = [
  { title: GENERAL_TITLE, body: '分析企业的日常成本。' },
  { title: '第 2 页', body: '识别自动化机会。' },
  { title: '第 3 页', body: '汇总订单与库存。' },
  { title: '第 4 页', body: '梳理客户服务流程。' },
  { title: '第 5 页', body: '核对风险。' },
  { title: '第 6 页', body: '提出后续改进建议。' },
]
function makePlan(overrides: Partial<PlanView> = {}): PlanView {
  const outline = Array.from({ length: 6 }, (_, index) => ({ title: `第${index + 1}页`, body: `资料段落${index + 1}。` }))
  return {
    id: 'plan-1', revision: 2, status: 'needs_confirmation',
    rawText: '标题：软件工程讲座\n时间：2026年12月9日\n地点：广楼204\n主办方：软件学院\n介绍架构设计与开发实践。',
    scenario: 'article_image', style: 'modern', pageCount: 6, outline,
    plan: {
      title: '软件工程讲座', theme: { scenario: 'article_image', style: 'modern' },
      pages: outline.map((row, index) => ({ ...row, index, kind: index === 0 ? 'cover' : 'content', templateId: 'article-image-modern-v2' })),
      facts: [
        { id: 'time', kind: 'time', value: '2026年12月9日' },
        { id: 'location', kind: 'location', value: '广楼204' },
        { id: 'organizer', kind: 'person', value: '软件学院' },
      ], warnings: [],
    },
    missing: [], questions: [], analysisMode: 'mock', confirmedRevision: null,
    createdAt: stamp, updatedAt: stamp, lastError: null, ...overrides,
  }
}
const confirmedPlan = (overrides: Partial<PlanView> = {}) => makePlan({ status: 'confirmed', confirmedRevision: 2, ...overrides })
function makeGeneralPlan(overrides: Partial<PlanView> = {}): PlanView {
  return makePlan({
    rawText: GENERAL_RAW, outline: GENERAL_OUTLINE.map(row => ({ ...row })),
    plan: {
      title: GENERAL_TITLE, theme: { scenario: 'article_image', style: 'modern' },
      pages: GENERAL_OUTLINE.map((row, index) => ({
        ...row, index, kind: index === 0 ? 'cover' : index === 5 ? 'closing' : 'content',
        templateId: 'article-image-modern-v2',
      })),
      facts: [], warnings: [],
    },
    missing: [], questions: [], ...overrides,
  })
}

function makePage(overrides: Partial<ProjectPage> = {}): ProjectPage {
  return {
    id: 'page-1', position: 0, revision: 2, scenario: 'article_image', style: 'modern', rawText: '页面资料',
    fields: { title: '第1页', subtitle: '', body: '页面资料', time: '', location: '', organizer: '' },
    assetIds: [], templateId: 'article-image-modern-v2', templateVersion: 2, analysis: null, analysisMode: 'mock',
    confirmedRevision: 2, previewAssetId: 'preview-1', previewRevision: 2, previewFresh: true, phase: 'preview_ready',
    lastError: null, createdAt: stamp, updatedAt: stamp, userEditedFields: [], displayName: null,
    managementRevision: 1, activeJob: null, ...overrides,
  }
}
function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: 'project-1', scenario: 'article_image', title: '软件工程讲座', revision: 1,
    source: { planId: 'plan-1', planRevision: 2, analysisMode: 'mock' }, createdAt: stamp, updatedAt: stamp,
    pages: [makePage()],
    summary: { total: 1, fresh: 1, rendering: 0, failed: 0, needsConfirmation: 0, exportable: true },
    ...overrides,
  }
}
const fromPlanResult = (project = makeProject()): FromPlanResult => ({
  created: true, project, render: { projectId: project.id, queued: [], skipped: [], failed: [] },
})
function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (cause: unknown) => void
  const promise = new Promise<T>((done, fail) => { resolve = done; reject = fail })
  return { promise, resolve, reject }
}
const wrappers: { unmount(): void }[] = []
function harness() {
  let wizard!: ReturnType<typeof useWizard>
  wrappers.push(mount(defineComponent({ setup() { wizard = useWizard(() => Promise.resolve()); return () => h('div') } })))
  return wizard
}

beforeEach(() => {
  vi.resetAllMocks()
  sessionStorage.clear()
  mock.scope = 'scope_A_123'
  mock.ensureSession.mockResolvedValue({ expiresAt: stamp })
  mock.health.mockResolvedValue({ status: 'ok', mode: 'mock', version: '0.1.0' })
  mock.plans.list.mockResolvedValue({ items: [] })
  mock.plans.detail.mockResolvedValue(makePlan())
  mock.plans.create.mockResolvedValue(makePlan({ revision: 1, status: 'draft', plan: null, outline: [], analysisMode: null }))
  mock.plans.patch.mockResolvedValue(makePlan({ revision: 3, status: 'draft', plan: null, analysisMode: null }))
  mock.plans.generate.mockResolvedValue(makePlan())
  mock.plans.confirm.mockResolvedValue(confirmedPlan())
  mock.projects.detail.mockResolvedValue(makeProject())
  mock.projects.fromPlan.mockResolvedValue(fromPlanResult())
  mock.projects.render.mockResolvedValue(fromPlanResult().render)
  mock.projects.exportPptx.mockResolvedValue({ pages: 6 })
  mock.projects.exportPdf.mockResolvedValue({ pages: 6 })
})
afterEach(() => {
  wrappers.splice(0).forEach(wrapper => wrapper.unmount())
  vi.useRealTimers()
  vi.restoreAllMocks()
  sessionStorage.clear()
})

describe('整套演示向导状态与恢复', () => {
  it('confirms and exports a general deck with no event facts while keeping physical default titles', async () => {
    const general = makeGeneralPlan()
    const confirmed = makeGeneralPlan({ status: 'confirmed', confirmedRevision: 2 })
    mock.plans.generate.mockResolvedValue(general)
    mock.plans.confirm.mockResolvedValue(confirmed)
    const wizard = harness()
    await wizard.load()
    wizard.rawText.value = GENERAL_RAW
    await wizard.generate()

    expect(wizard.plan.value?.missing).toEqual([])
    expect(wizard.plan.value?.plan?.facts).toEqual([])
    expect(wizard.outline.value.map(row => row.title)).toEqual(GENERAL_OUTLINE.map(row => row.title))
    expect(wizard.canConfirm.value).toBe(true)
    await wizard.confirm()
    expect(mock.plans.confirm).toHaveBeenCalledWith('plan-1', 2, [])
    expect(wizard.confirmed.value).toBe(true)
    mock.projects.fromPlan.mockResolvedValue(fromPlanResult(makeProject({ title: GENERAL_TITLE })))
    await wizard.createProject()
    expect(mock.projects.fromPlan).toHaveBeenCalledWith('plan-1', 2)
    await wizard.download('pptx')
    expect(mock.projects.exportPptx).toHaveBeenCalledWith('project-1', 1, GENERAL_TITLE)
  })

  it('submits a manually edited second-page title without replacing it with an automatic label', async () => {
    const generated = makeGeneralPlan()
    const editedOutline = GENERAL_OUTLINE.map((row, index) =>
      index === 1 ? { ...row, title: '自动化机会详解' } : row)
    mock.plans.generate.mockResolvedValueOnce(generated).mockResolvedValueOnce(makeGeneralPlan({
      revision: 4, outline: editedOutline,
      plan: { ...generated.plan!, pages: generated.plan!.pages.map((page, index) =>
        index === 1 ? { ...page, title: '自动化机会详解' } : page) },
    }))
    mock.plans.patch.mockResolvedValue({
      ...generated, revision: 3, status: 'draft', plan: null, confirmedRevision: null,
    })
    const wizard = harness()
    await wizard.load()
    wizard.rawText.value = GENERAL_RAW
    await wizard.generate()
    wizard.outline.value[1].title = '自动化机会详解'
    await nextTick()
    await wizard.generate()

    expect(mock.plans.patch).toHaveBeenCalledWith('plan-1', {
      expectedRevision: 2,
      outline: editedOutline,
    })
    expect(mock.plans.generate).toHaveBeenLastCalledWith('plan-1', 3, expect.any(AbortSignal))
    expect(wizard.outline.value[1].title).toBe('自动化机会详解')
    expect(wizard.plan.value?.plan?.pages[1].title).toBe('自动化机会详解')
  })

  it('runs input → plan → all-fact confirmation → project → PPTX, without confirming unchecked facts', async () => {
    const wizard = harness()
    await wizard.load()
    wizard.rawText.value = makePlan().rawText
    await wizard.generate()
    expect(mock.plans.create).toHaveBeenCalledWith(expect.objectContaining({ scenario: 'article_image', style: 'modern', pageCount: 6 }))
    expect(mock.plans.generate).toHaveBeenCalledWith('plan-1', 1, expect.any(AbortSignal))
    await wizard.confirm()
    wizard.checkedFacts.value = ['time', 'location']
    await wizard.confirm()
    expect(mock.plans.confirm).not.toHaveBeenCalled()
    expect(wizard.canConfirm.value).toBe(false)
    wizard.checkedFacts.value = [...factIds]
    await wizard.confirm()
    expect(mock.plans.confirm).toHaveBeenCalledWith('plan-1', 2, factIds)
    expect(wizard.confirmed.value).toBe(true)
    await wizard.createProject()
    expect(mock.projects.fromPlan).toHaveBeenCalledWith('plan-1', 2)
    await wizard.download('pptx')
    expect(mock.projects.exportPptx).toHaveBeenCalledWith('project-1', 1, '软件工程讲座')
    expect(wizard.notice.value).toContain('6页PPTX')
  })

  it('invalidates confirmation/export and clears checked facts when a confirmed outline is edited', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    expect(wizard.confirmed.value).toBe(true)
    expect(wizard.canExport.value).toBe(true)
    wizard.outline.value[0].body = '尚未提交的新正文'
    await nextTick()
    expect(wizard.dirty.value).toBe(true)
    expect(wizard.checkedFacts.value).toEqual([])
    expect(wizard.confirmed.value).toBe(false)
    expect(wizard.canExport.value).toBe(false)
    await wizard.createProject()
    await wizard.download('pptx')
    expect(mock.projects.fromPlan).not.toHaveBeenCalled()
    expect(mock.projects.exportPptx).not.toHaveBeenCalled()
  })

  it('saves changed source against its revision and drops the old project before regenerating', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    mock.plans.generate.mockResolvedValue(makePlan({ revision: 4 }))
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    wizard.rawText.value += '\n补充新资料。'
    await nextTick()
    expect(wizard.checkedFacts.value).toEqual([])
    await wizard.generate()
    expect(mock.plans.patch).toHaveBeenCalledWith('plan-1', { expectedRevision: 2, rawText: expect.stringContaining('补充新资料。') })
    expect(mock.plans.generate).toHaveBeenCalledWith('plan-1', 3, expect.any(AbortSignal))
    expect(wizard.project.value).toBeNull()
    expect(wizard.confirmed.value).toBe(false)
    expect(mock.plans.confirm).not.toHaveBeenCalled()
  })

  it('invalidates the previous project when the unchanged confirmed input is planned again', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    mock.plans.generate.mockResolvedValue(makePlan({ revision: 3 }))
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    expect(wizard.canExport.value).toBe(true)
    await wizard.generate()
    expect(mock.plans.patch).not.toHaveBeenCalled()
    expect(wizard.plan.value?.revision).toBe(3)
    expect(wizard.confirmed.value).toBe(false)
    expect(wizard.project.value).toBeNull()
    expect(wizard.canExport.value).toBe(false)
    await wizard.download('pptx')
    expect(mock.projects.exportPptx).not.toHaveBeenCalled()
  })

  it('coalesces double clicks and allows only an explicit same-revision retry after a lost from-plan response', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const pending = deferred<FromPlanResult>()
    mock.projects.fromPlan.mockReturnValueOnce(pending.promise)
    const wizard = harness()
    await wizard.load('plan-1')
    const first = wizard.createProject()
    await wizard.createProject()
    expect(mock.projects.fromPlan).toHaveBeenCalledTimes(1)
    pending.reject(new ApiError(0, 'NETWORK_ERROR', '连接失败'))
    await first
    expect(wizard.plan.value?.confirmedRevision).toBe(2)
    expect(wizard.project.value).toBeNull()
    expect(wizard.error.value).toBe('连接失败')
    expect(mock.projects.fromPlan).toHaveBeenCalledTimes(1)
    await wizard.createProject()
    expect(mock.projects.fromPlan.mock.calls).toEqual([['plan-1', 2], ['plan-1', 2]])
    expect(wizard.project.value?.id).toBe('project-1')
  })

  it('restores a URL project through GET and trusts its server-side plan source without creating another project', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    expect(mock.projects.detail).toHaveBeenCalledWith('project-1')
    expect(wizard.project.value?.source).toEqual({ planId: 'plan-1', planRevision: 2, analysisMode: 'mock' })
    expect(mock.projects.fromPlan).not.toHaveBeenCalled()
    expect(mock.plans.confirm).not.toHaveBeenCalled()
  })

  it.each([
    ['manual project', null],
    ['different plan', { planId: 'other-plan', planRevision: 2, analysisMode: 'mock' as const }],
    ['different confirmed revision', { planId: 'plan-1', planRevision: 1, analysisMode: 'mock' as const }],
  ] as const)('rejects URL restoration for a %s instead of attaching it to the current plan', async (_reason, source) => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    mock.projects.detail.mockResolvedValue(makeProject({ source }))
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    expect(wizard.project.value).toBeNull()
    expect(wizard.error.value).toContain('项目与当前确认版本不匹配')
    expect(mock.projects.fromPlan).not.toHaveBeenCalled()
  })

  it('ignores an old route load that finishes after a newer plan has been opened', async () => {
    const old = deferred<PlanView>()
    mock.plans.detail.mockImplementation((id: string) => id === 'old-plan' ? old.promise : Promise.resolve(makePlan({ id, rawText: '新路由资料' })))
    const wizard = harness()
    const first = wizard.load('old-plan')
    await flushPromises()
    await wizard.load('new-plan')
    old.resolve(makePlan({ id: 'old-plan', rawText: '旧路由迟回资料' }))
    await first
    expect(wizard.plan.value?.id).toBe('new-plan')
    expect(wizard.rawText.value).toBe('新路由资料')
    expect(wizard.loading.value).toBe(false)
    expect(wizard.error.value).toBe('')
  })

  it('keeps only the new generation timer when an aborted old request responds late', async () => {
    vi.useFakeTimers()
    const old = deferred<PlanView>()
    const latest = deferred<PlanView>()
    mock.plans.detail.mockImplementation((id: string) => Promise.resolve(makePlan({ id })))
    // A delayed transport may still settle after AbortSignal is raised.
    mock.plans.generate.mockReturnValueOnce(old.promise).mockReturnValueOnce(latest.promise)
    const wizard = harness()
    await wizard.load('old-plan')
    const first = wizard.generate()
    await vi.advanceTimersByTimeAsync(1000)
    expect(wizard.elapsed.value).toBe(1)
    await wizard.load('new-plan')
    expect(mock.plans.generate.mock.calls[0][2].aborted).toBe(true)
    // jsdom queues zero-delay storage events; drain these before counting owned interval timers.
    await vi.advanceTimersByTimeAsync(0)
    expect(vi.getTimerCount()).toBe(0)
    const second = wizard.generate()
    await vi.advanceTimersByTimeAsync(1000)
    expect(wizard.elapsed.value).toBe(1)
    old.resolve(makePlan({ id: 'old-plan', revision: 3 }))
    await first
    await vi.advanceTimersByTimeAsync(0)
    expect(wizard.plan.value?.id).toBe('new-plan')
    expect(wizard.busy.value).toBe('generate')
    expect(vi.getTimerCount()).toBe(1)
    await vi.advanceTimersByTimeAsync(1000)
    expect(wizard.elapsed.value).toBe(2)
    latest.resolve(makePlan({ id: 'new-plan', revision: 3 }))
    await second
    await vi.advanceTimersByTimeAsync(0)
    expect(wizard.plan.value?.id).toBe('new-plan')
    expect(wizard.plan.value?.revision).toBe(3)
    expect(wizard.busy.value).toBe('')
    expect(vi.getTimerCount()).toBe(0)
  })

  it('retains an in-flight project when polling loses the network and resumes through manual refresh', async () => {
    vi.useFakeTimers()
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const page = makePage({ previewFresh: false, previewAssetId: null, previewRevision: null, phase: 'rendering',
      activeJob: { id: 'job-1', taskId: 'page-1', kind: 'render', revision: 2, status: 'running', stage: 'rendering',
        progress: 40, result: null, error: null, createdAt: stamp, startedAt: stamp, finishedAt: null } })
    const rendering = makeProject({ pages: [page], summary: { total: 1, fresh: 0, rendering: 1, failed: 0, needsConfirmation: 0, exportable: false } })
    mock.projects.detail.mockResolvedValueOnce(rendering).mockRejectedValue(new ApiError(0, 'NETWORK_ERROR', '读取失败'))
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    expect(wizard.polling.value).toBe(true)
    await vi.advanceTimersByTimeAsync(1500)
    expect(wizard.polling.value).toBe(true)
    expect(wizard.pollFailed.value).toBe(false)
    await vi.advanceTimersByTimeAsync(1000)
    expect(wizard.polling.value).toBe(true)
    await vi.advanceTimersByTimeAsync(2000)
    expect(mock.projects.detail).toHaveBeenCalledTimes(4)
    expect(wizard.pollFailed.value).toBe(true)
    expect(wizard.project.value?.id).toBe('project-1')
    expect(wizard.project.value?.pages[0].activeJob?.id).toBe('job-1')
    expect(wizard.polling.value).toBe(false)
    expect(wizard.notice.value).toContain('已有项目保留')
    mock.projects.detail.mockResolvedValueOnce(makeProject())
    await wizard.refreshProject()
    expect(wizard.project.value?.summary.exportable).toBe(true)
    expect(wizard.error.value).toBe('')
    expect(wizard.notice.value).toBe('')
    expect(wizard.pollFailed.value).toBe(false)
    expect(mock.projects.fromPlan).not.toHaveBeenCalled()
  })

  it('shows a manual refresh failure for idle projects and preserves the last result', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    mock.projects.detail.mockRejectedValueOnce(new ApiError(0, 'NETWORK_ERROR', '进度读取失败'))
    await wizard.refreshProject()
    expect(wizard.error.value).toBe('进度读取失败')
    expect(wizard.project.value?.id).toBe('project-1')
    expect(wizard.polling.value).toBe(false)
    expect(wizard.pollFailed.value).toBe(true)
    await wizard.resumePolling()
    expect(wizard.error.value).toBe('')
    expect(wizard.canExport.value).toBe(true)
  })

  it('ignores a late progress response after a newer refresh', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    const pending = deferred<Project>()
    mock.projects.detail.mockReturnValueOnce(pending.promise).mockResolvedValueOnce(makeProject({ revision: 5 }))
    const earlier = wizard.refreshProject()
    await wizard.refreshProject()
    pending.resolve(makeProject({ revision: 4 }))
    await earlier
    expect(wizard.project.value?.revision).toBe(5)
  })

  it('keeps the edited outline when replacing the source is cancelled', async () => {
    const wizard = harness()
    await wizard.load('plan-1')
    wizard.outline.value[0].title = '新封面'
    wizard.rawText.value += '新增资料。'
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    await wizard.generate()
    expect(confirm).toHaveBeenCalledOnce()
    expect(wizard.outline.value[0].title).toBe('新封面')
    expect(mock.plans.patch).not.toHaveBeenCalled()
    expect(mock.plans.generate).not.toHaveBeenCalled()
    expect(wizard.busy.value).toBe('')
  })

  it('treats a missing theme as the displayed modern default and shows the selected download format', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan({ style: null }))
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    expect(wizard.dirty.value).toBe(false)
    expect(wizard.canExport.value).toBe(true)
    const pending = deferred<{ pages: number }>()
    mock.projects.exportPdf.mockReturnValueOnce(pending.promise)
    const download = wizard.download('pdf')
    expect(wizard.busy.value).toBe('export-pdf')
    expect(wizard.canExport.value).toBe(false)
    pending.resolve({ pages: 1 })
    await download
    expect(wizard.notice.value).toContain('PDF')
    expect(wizard.canExport.value).toBe(true)
  })

  it('keeps real mode and its server draft after a provider failure without falling back to mock', async () => {
    mock.health.mockResolvedValue({ status: 'ok', mode: 'real', version: '0.1.0' })
    mock.plans.generate.mockRejectedValue(new ApiError(503, 'PLAN_GENERATION_FAILED', '模型未能完成规划', {}, 'real-failure-1'))
    const wizard = harness()
    await wizard.load()
    wizard.rawText.value = makePlan().rawText
    await wizard.generate()
    expect(wizard.mode.value).toBe('real')
    expect(wizard.plan.value?.status).toBe('draft')
    expect(wizard.rawText.value).toBe(makePlan().rawText)
    expect(wizard.requestId.value).toBe('real-failure-1')
    expect(mock.plans.generate).toHaveBeenCalledTimes(1)
    expect(mock.projects.fromPlan).not.toHaveBeenCalled()
    expect(wizard.project.value).toBeNull()
  })

  it('retries only an idle, confirmed, stale page and leaves fresh/unconfirmed/busy pages alone', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const busyPage = makePage({ id: 'busy', previewFresh: false, activeJob: {
      id: 'job-1', taskId: 'busy', kind: 'render', revision: 2, status: 'queued', stage: 'queued', progress: 0,
      result: null, error: null, createdAt: stamp, startedAt: null, finishedAt: null,
    } })
    const project = makeProject({ pages: [makePage({ id: 'fresh' }), makePage({ id: 'unconfirmed', previewFresh: false, confirmedRevision: null }),
      busyPage, makePage({ id: 'retry-me', previewFresh: false, phase: 'failed' })] })
    mock.projects.detail.mockResolvedValue(project)
    const wizard = harness()
    await wizard.load('plan-1', 'project-1')
    for (const id of ['fresh', 'unconfirmed', 'busy', 'not-in-project']) await wizard.retry(id)
    expect(mock.start).not.toHaveBeenCalled()
    await wizard.retry('retry-me')
    expect(mock.start).toHaveBeenCalledWith('retry-me', 'render', 2, expect.any(String))
    expect(mock.start).toHaveBeenCalledTimes(1)
    expect(mock.projects.render).not.toHaveBeenCalled()
  })

  it('stores input only, isolates session scopes, and restores edits without restoring confirmation', async () => {
    mock.plans.detail.mockResolvedValue(confirmedPlan())
    const first = harness()
    await first.load('plan-1')
    first.rawText.value += '\n标签页未提交的资料。'
    await nextTick()
    const saved = JSON.parse(sessionStorage.getItem('ycy:wizard:scope_A_123:plan-1') || 'null')
    expect(Object.keys(saved).sort()).toEqual(['outline', 'pageCount', 'rawText', 'revision', 'style'])
    expect(saved.rawText).toContain('标签页未提交的资料')
    expect(saved).not.toHaveProperty('confirmedRevision')
    expect(saved).not.toHaveProperty('checkedFacts')
    mock.scope = 'scope_B_456'
    const second = harness()
    await second.load('plan-1')
    expect(second.rawText.value).toBe(makePlan().rawText)
    mock.scope = 'scope_A_123'
    const restored = harness()
    await restored.load('plan-1')
    await nextTick()
    expect(restored.rawText.value).toContain('标签页未提交的资料')
    expect(restored.checkedFacts.value).toEqual([])
    expect(restored.confirmed.value).toBe(false)
    expect(mock.plans.confirm).not.toHaveBeenCalled()
  })
})
