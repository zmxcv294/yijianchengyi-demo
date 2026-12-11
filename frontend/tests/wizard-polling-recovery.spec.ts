/**
 * 向导轮询异常恢复回归。
 *
 * 对应角色E 验收「断网恢复重试」：单次 /projects/{id} 失败不再直接停止轮询，
 * 连续失败 3 次才停并保留明确错误，由「恢复进度」手动接上。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount } from '@vue/test-utils'
import { ApiError } from '../src/api/client'
import type { PlanView } from '../src/api/plans'
import type { Project, ProjectPage } from '../src/api/projects'
import { useWizard } from '../src/composables/useWizard'

const mock = vi.hoisted(() => ({
  scope: 'scope_poll_123',
  ensureSession: vi.fn(),
  health: vi.fn(),
  plans: { detail: vi.fn() },
  projects: { detail: vi.fn() },
}))

vi.mock('../src/api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../src/api/client')>(),
  ensureSession: mock.ensureSession,
  getSessionScope: () => mock.scope,
  api: { health: mock.health, start: vi.fn() },
}))
vi.mock('../src/api/plans', () => ({ plans: mock.plans }))
vi.mock('../src/api/projects', () => ({ projects: mock.projects }))

const stamp = '2026-12-10T00:00:00Z'

function makePlan(): PlanView {
  const outline = Array.from({ length: 3 }, (_, index) => ({ title: `第${index + 1}页`, body: `正文${index + 1}` }))
  return {
    id: 'plan-1', revision: 2, status: 'confirmed', rawText: '标题：轮询测试',
    scenario: 'article_image', style: 'modern', pageCount: 3, outline,
    plan: {
      title: '轮询测试', theme: { scenario: 'article_image', style: 'modern' },
      pages: outline.map((row, index) => ({ ...row, index, kind: 'content' as const, templateId: 'article-image-modern-v2' })),
      facts: [], warnings: [],
    },
    missing: [], questions: [], analysisMode: 'real', confirmedRevision: 2,
    createdAt: stamp, updatedAt: stamp, lastError: null,
  }
}

function makePage(overrides: Partial<ProjectPage> = {}): ProjectPage {
  return {
    id: 'page-1', position: 0, revision: 2, scenario: 'article_image', style: 'modern', rawText: '正文',
    fields: { title: '第1页', subtitle: '', body: '正文', time: '', location: '', organizer: '' },
    assetIds: [], templateId: 'article-image-modern-v2', templateVersion: 2, analysis: null, analysisMode: 'real',
    confirmedRevision: 2, previewAssetId: 'preview-1', previewRevision: 2, previewFresh: true,
    phase: 'preview_ready', lastError: null, createdAt: stamp, updatedAt: stamp,
    userEditedFields: [], displayName: null, managementRevision: 1, activeJob: null,
    ...overrides,
  }
}

function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: 'project-1', scenario: 'article_image', title: '轮询测试', revision: 1,
    source: { planId: 'plan-1', planRevision: 2, analysisMode: 'real' },
    createdAt: stamp, updatedAt: stamp,
    pages: [makePage()],
    summary: { total: 1, fresh: 1, rendering: 0, failed: 0, needsConfirmation: 0, exportable: true },
    ...overrides,
  }
}

const renderingPage = () => makePage({
  activeJob: { id: 'job-1', kind: 'render', status: 'running' } as ProjectPage['activeJob'],
  previewAssetId: null,
  previewFresh: false,
  phase: 'rendering',
})
const renderingProject = () => makeProject({
  pages: [renderingPage()],
  summary: { total: 1, fresh: 0, rendering: 1, failed: 0, needsConfirmation: 0, exportable: false },
})

const wrappers: { unmount(): void }[] = []
function harness() {
  let wizard!: ReturnType<typeof useWizard>
  wrappers.push(mount(defineComponent({
    setup() { wizard = useWizard(() => Promise.resolve()); return () => h('div') },
  })))
  return wizard
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.resetAllMocks()
  sessionStorage.clear()
  mock.ensureSession.mockResolvedValue({ expiresAt: stamp })
  mock.health.mockResolvedValue({ status: 'ok', mode: 'real', version: '0.1.0' })
  mock.plans.detail.mockResolvedValue(makePlan())
  mock.projects.detail.mockResolvedValue(renderingProject())
})

afterEach(() => {
  wrappers.splice(0).forEach(wrapper => wrapper.unmount())
  vi.useRealTimers()
  sessionStorage.clear()
})

describe('向导轮询异常恢复', () => {
  it('keeps polling after a single progress failure', async () => {
    const wizard = harness()
    mock.projects.detail
      .mockResolvedValueOnce(renderingProject())
      .mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', '服务暂时不可用'))
      .mockResolvedValue(makeProject())

    await wizard.load('plan-1', 'project-1')
    await vi.advanceTimersByTimeAsync(1500)   // 第一次轮询失败，进入 1s 退避
    await vi.advanceTimersByTimeAsync(1000)   // 重试成功，页面已完成

    expect(wizard.pollFailed.value).toBe(false)
    expect(wizard.polling.value).toBe(false)
    expect(mock.projects.detail.mock.calls.length).toBeGreaterThanOrEqual(3)
  })

  it('stops after three failures with an explicit error, then recovers on demand', async () => {
    const wizard = harness()
    mock.projects.detail
      .mockResolvedValueOnce(renderingProject())
      .mockRejectedValue(new ApiError(503, 'SERVICE_UNAVAILABLE', '服务暂时不可用'))

    await wizard.load('plan-1', 'project-1')
    await vi.advanceTimersByTimeAsync(1500)   // 失败 1
    await vi.advanceTimersByTimeAsync(1000)   // 失败 2
    await vi.advanceTimersByTimeAsync(2000)   // 失败 3 → 停止

    expect(wizard.pollFailed.value).toBe(true)
    expect(wizard.polling.value).toBe(false)
    expect(wizard.notice.value).toContain('恢复进度')

    mock.projects.detail.mockReset()
    mock.projects.detail
      .mockResolvedValueOnce(renderingProject())
      .mockResolvedValue(makeProject())

    await wizard.resumePolling()
    expect(wizard.pollFailed.value).toBe(false)

    await vi.advanceTimersByTimeAsync(1500)
    expect(wizard.polling.value).toBe(false)
    expect(wizard.pollFailed.value).toBe(false)
  })
})
