import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, reactive, ref } from 'vue'
import { mount } from '@vue/test-utils'
import App from '../src/App.vue'
import CreatePage from '../src/pages/CreatePage.vue'
import WizardPage from '../src/pages/WizardPage.vue'
import { modelFallbackPrefix, modelFallbackWarning } from '../src/api/modelFallback'
import { emptyFields, type Task } from '../src/api/types'
import type { PlanView } from '../src/api/plans'
import type { Project } from '../src/api/projects'

const mock = vi.hoisted(() => ({ creator: undefined as unknown, wizard: undefined as unknown, service: undefined as unknown }))
vi.mock('../src/composables/useCreator', () => ({ useCreator: () => mock.creator }))
vi.mock('../src/composables/useWizard', () => ({ useWizard: () => mock.wizard }))
vi.mock('../src/stores/service', () => ({ useServiceStore: () => mock.service }))
vi.mock('vue-router', async importOriginal => ({
  ...await importOriginal<typeof import('vue-router')>(),
  useRoute: () => ({ params: {}, query: {}, name: 'Wizard' }),
  useRouter: () => ({ replace: vi.fn() }),
}))

const stamp = '2026-12-09T10:00:00Z'
const warning = `${modelFallbackPrefix}模型响应超时，请核对规则生成的内容。`
function makeTask(mode: Task['analysisMode'], warnings: string[] = []): Task {
  const fields = { ...emptyFields(), title: '活动标题', body: '活动正文' }
  return {
    id: 'task-1', revision: 2, scenario: 'poster', style: 'modern', rawText: '活动资料', fields, assetIds: [],
    templateId: null, templateVersion: null,
    analysis: { intentType: 'event', summary: '活动', fields, missingFields: [], questions: [], facts: [], warnings, recommendedTemplateIds: [] },
    analysisMode: mode, confirmedRevision: 2, previewAssetId: 'preview-1', previewRevision: 2, phase: 'preview_ready',
    lastError: null, createdAt: stamp, updatedAt: stamp, userEditedFields: [], displayName: null, managementRevision: 1, activeJob: null,
  }
}
function makePlan(mode: PlanView['analysisMode'], warnings: string[] = []): PlanView {
  return {
    id: 'plan-1', revision: 2, status: 'confirmed', rawText: '活动资料', scenario: 'article_image', style: 'modern', pageCount: 1,
    outline: [{ title: '活动标题', body: '活动正文' }],
    plan: { title: '活动标题', theme: { scenario: 'article_image', style: 'modern' },
      pages: [{ index: 0, kind: 'cover', title: '活动标题', body: '活动正文', templateId: 'article-image-modern-v2' }], facts: [], warnings },
    missing: [], questions: [], analysisMode: mode, confirmedRevision: 2, createdAt: stamp, updatedAt: stamp, lastError: null,
  }
}
function creatorState() {
  return {
    task: ref<Task | null>(null), draft: reactive({ rawText: '活动资料', scenario: 'poster', style: null, templateId: null, assetIds: [], fields: emptyFields() }),
    template: ref(null), visibleTemplates: ref([]), loading: ref(false), busy: ref(false), operation: ref(''), error: ref(''), requestId: ref(''),
    conflict: ref(false), saveError: ref(''), dirty: ref(false), recovered: ref(null), recoveryText: ref(''), checked: ref([]), job: ref(null),
    waitLong: ref(false), step: ref(1), currentPreview: ref(false), canConfirm: ref(false), saveLabel: ref('已保存'), progressLabel: ref(''),
    sessionLost: ref(false), crossSessionRecovery: ref(false), restoringJob: ref(false), styleFilter: ref('all'), recommendedIds: ref([]),
    beforeFields: ref(null), proposedFields: ref(null), exportScale: ref(1), saving: ref(false), localStorageError: ref(false), fieldRequired: () => false,
  }
}
function wizardState() {
  return {
    plan: ref<PlanView | null>(null), project: ref<Project | null>(null), rawText: ref('活动资料'), style: ref('modern'), pageCount: ref(1),
    outline: ref([{ title: '活动标题', body: '活动正文' }]), checkedFacts: ref([]), recent: ref([]), loading: ref(false), busy: ref(''),
    error: ref(''), requestId: ref(''), listError: ref(''), draftNote: ref(''), notice: ref(''), mode: ref<'mock' | 'real' | null>('real'),
    polling: ref(false), elapsed: ref(0), conflicted: ref(false), inputDirty: ref(false), dirty: ref(false), confirmed: ref(true),
    canConfirm: ref(false), canExport: ref(true), load: vi.fn().mockResolvedValue(undefined),
  }
}
let creator: ReturnType<typeof creatorState>
let wizard: ReturnType<typeof wizardState>
const wrappers: { unmount(): void }[] = []
function render(component: typeof App | typeof CreatePage | typeof WizardPage) {
  const wrapper = mount(component, { global: { stubs: ['RouterLink', 'RouterView', 'AppIcon', 'LayoutEditor', 'MaterialPicker'] } })
  wrappers.push(wrapper)
  return wrapper
}

beforeEach(() => {
  creator = creatorState(); wizard = wizardState()
  mock.creator = creator; mock.wizard = wizard
  mock.service = reactive({ health: { status: 'ok', mode: 'real', version: '0.1.0' }, error: '', connect: vi.fn() })
})
afterEach(() => wrappers.splice(0).forEach(wrapper => wrapper.unmount()))

describe('真实模型回退提示识别', () => {
  it('returns the recorded warning including its reason only for mock mode and the exact prefix', () => {
    expect(modelFallbackWarning('mock', ['普通检查提示', warning])).toBe(warning)
    expect(modelFallbackWarning('mock', [`说明：${warning}`])).toBe('')
    expect(modelFallbackWarning('mock', ['正常 Mock 规则生成'])).toBe('')
    expect(modelFallbackWarning('mock', [])).toBe('')
    expect(modelFallbackWarning('mock', null)).toBe('')
    expect(modelFallbackWarning('mock')).toBe('')
    for (const mode of ['real', null, undefined] as const) expect(modelFallbackWarning(mode, [warning])).toBe('')
  })
})

describe('单页创作显示本次记录的模式', () => {
  it('keeps the fallback reason visible while moving from analysis to generated preview', async () => {
    creator.task.value = makeTask('mock', [warning])
    creator.step.value = 2
    const wrapper = render(CreatePage)
    expect(wrapper.get('.model-fallback-notice').text()).toBe(warning)
    creator.step.value = 3; creator.currentPreview.value = true
    await nextTick()
    expect(wrapper.get('.model-fallback-notice').text()).toBe(warning)
    expect(wrapper.get('.export-info').text()).toContain('Mock 演示模式')
    expect(wrapper.find('.generated-preview').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('真实模型处理')
  })

  it('uses actual mock task mode even when health is real, and treats new real drafts as an attempt', async () => {
    creator.task.value = makeTask('mock')
    const wrapper = render(CreatePage)
    expect(wrapper.text()).toContain('本次分析由 Mock 本地规则完成')
    expect(wrapper.find('.model-fallback-notice').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('不调用真实大模型')
    creator.task.value = null
    await nextTick()
    expect(wrapper.text()).toContain('将尝试真实模型')
    expect(wrapper.text()).not.toContain('本次分析由真实模型完成')
  })

  it('does not label a real record as fallback even if warnings contain the marker', () => {
    creator.task.value = makeTask('real', [warning])
    const wrapper = render(CreatePage)
    expect(wrapper.find('.model-fallback-notice').exists()).toBe(false)
    expect(wrapper.text()).toContain('本次分析由真实模型完成')
  })
})

describe('多页向导保留规划来源', () => {
  it('keeps the fallback warning and reason after the plan becomes generated project results', async () => {
    wizard.plan.value = makePlan('mock', [warning])
    const wrapper = render(WizardPage)
    expect(wrapper.get('.model-fallback-notice').text()).toBe(warning)
    expect(wrapper.text()).toContain('本次规划由本地规则生成')
    wizard.project.value = {
      id: 'project-1', title: '活动演示', scenario: 'article_image', revision: 1,
      source: { planId: 'plan-1', planRevision: 2, analysisMode: 'mock' }, createdAt: stamp, updatedAt: stamp,
      pages: [], summary: { total: 1, fresh: 1, rendering: 0, failed: 0, needsConfirmation: 0, exportable: true },
    }
    await nextTick()
    expect(wrapper.find('#outline-title').exists()).toBe(false)
    expect(wrapper.get('#results-title').text()).toBe('活动演示')
    expect(wrapper.get('.model-fallback-notice').text()).toBe(warning)
    expect(wrapper.text()).toContain('本次规划由本地规则生成')
    expect(wrapper.text()).toContain('PPTX 每页是一张图片')
    expect(wrapper.text()).not.toContain('不调用真实大模型')
  })

  it('distinguishes configured real mode from successful real planning and ordinary mock results', async () => {
    const wrapper = render(WizardPage)
    expect(wrapper.text()).toContain('将尝试真实模型规划')
    expect(wrapper.text()).not.toContain('本次规划由真实模型生成')
    expect(wrapper.find('.model-fallback-notice').exists()).toBe(false)
    wizard.plan.value = makePlan('real', [warning])
    await nextTick()
    expect(wrapper.text()).toContain('本次规划由真实模型生成')
    expect(wrapper.find('.model-fallback-notice').exists()).toBe(false)
    wizard.plan.value = makePlan('mock')
    await nextTick()
    expect(wrapper.text()).toContain('本次规划由本地规则生成')
    expect(wrapper.find('.model-fallback-notice').exists()).toBe(false)
  })
})

it('describes global real configuration without claiming any work succeeded or fallback is enabled', () => {
  const wrapper = render(App)
  expect(wrapper.get('.header-status').text()).toContain('真实模型已配置')
  expect(wrapper.get('.site-footer').text()).toContain('结果模式以作品记录为准')
  expect(wrapper.text()).not.toContain('真实模型模式')
  expect(wrapper.text()).not.toContain('回退已开启')
})
