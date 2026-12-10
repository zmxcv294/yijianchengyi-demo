/**
 * 二阶段恢复类缺陷回归：STATIC-M01 / M02 / M03。
 *
 * 对应 2026-12-03 验收报告「五、静态审查问题与待执行的复验步骤」。
 * 这三个用例都是故障注入型：让某一次请求失败，再确认界面能恢复。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, type EffectScope } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiError } from '../src/api/client'
import type { Project, ProjectStatus } from '../src/api/projects'

const mocks = vi.hoisted(() => ({
  detail: vi.fn(),
  status: vi.fn(),
  list: vi.fn(),
  render: vi.fn(),
  tasks: vi.fn(),
}))

vi.mock('../src/api/client', async importOriginal => {
  const actual = await importOriginal<typeof import('../src/api/client')>()
  return {
    ...actual,
    ensureSession: vi.fn().mockResolvedValue({ expiresAt: '2026-12-09T00:00:00Z' }),
    api: { ...actual.api, tasks: mocks.tasks },
  }
})

vi.mock('../src/api/projects', async importOriginal => {
  const actual = await importOriginal<typeof import('../src/api/projects')>()
  return {
    ...actual,
    projects: {
      ...actual.projects,
      detail: mocks.detail,
      status: mocks.status,
      list: mocks.list,
      render: mocks.render,
    },
  }
})

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { projectId: 'proj' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  RouterLink: { name: 'RouterLink', template: '<a><slot /></a>' },
}))

import { useProject } from '../src/composables/useProject'
import ProjectPage from '../src/pages/ProjectPage.vue'
import HistoryPage from '../src/pages/HistoryPage.vue'

const scope = (): EffectScope => effectScope()
const asProject = (value: unknown) => value as Project

const fields = (title: string) => ({
  title,
  subtitle: '',
  body: '',
  time: '',
  location: '',
  organizer: '',
})

/** 一页正在生成（有 activeJob），用于驱动轮询。 */
function renderingPage(overrides: Record<string, unknown> = {}) {
  return {
    id: 'page-1',
    position: 0,
    revision: 2,
    phase: 'rendering',
    confirmedRevision: 2,
    previewAssetId: null,
    previewRevision: null,
    previewFresh: false,
    activeJob: { id: 'job-1', kind: 'render', status: 'running' },
    lastError: null,
    displayName: null,
    fields: fields('恢复测试页'),
    ...overrides,
  }
}

/** 一页已完成：无 activeJob、预览新鲜。 */
function finishedPage(overrides: Record<string, unknown> = {}) {
  return {
    ...renderingPage(),
    activeJob: null,
    phase: 'preview_ready',
    previewFresh: true,
    previewAssetId: 'asset-1',
    previewRevision: 2,
    ...overrides,
  }
}

function projectOf(pages: unknown[]): Project {
  return asProject({
    id: 'proj',
    scenario: 'poster',
    title: '恢复测试',
    revision: 3,
    createdAt: '2026-12-09T00:00:00Z',
    updatedAt: '2026-12-09T00:00:00Z',
    source: null,
    pages,
    summary: {
      total: pages.length,
      fresh: pages.filter(page => (page as { previewFresh?: boolean }).previewFresh).length,
      rendering: pages.filter(page => (page as { activeJob?: unknown }).activeJob).length,
      failed: 0,
      needsConfirmation: 0,
      exportable: false,
    },
  })
}

function statusOf(pages: unknown[]): ProjectStatus {
  return {
    id: 'proj',
    revision: 3,
    pages: pages as ProjectStatus['pages'],
    summary: {
      total: pages.length,
      fresh: pages.filter(page => (page as { previewFresh?: boolean }).previewFresh).length,
      rendering: pages.filter(page => (page as { activeJob?: unknown }).activeJob).length,
      failed: 0,
      needsConfirmation: 0,
      exportable: false,
    },
  }
}

describe('STATIC-M02 轮询失败后不再静默停更', () => {
  let active: EffectScope

  beforeEach(() => {
    vi.useFakeTimers()
    vi.resetAllMocks()
    active = scope()
  })
  afterEach(() => {
    active.stop()
    vi.useRealTimers()
  })

  it('keeps polling after a single status failure', async () => {
    mocks.detail.mockResolvedValue(projectOf([renderingPage()]))
    mocks.status
      .mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', '服务暂时不可用'))
      .mockResolvedValue(statusOf([finishedPage()]))

    const state = active.run(() => useProject())!
    await state.load('proj')
    await vi.advanceTimersByTimeAsync(1500)

    expect(state.pollFailed.value).toBe(false)
    expect(state.polling.value).toBe(false)
    expect(mocks.status.mock.calls.length).toBeGreaterThanOrEqual(2)
  })

  it('stops with an explicit error after three failures, then recovers on demand', async () => {
    mocks.detail.mockResolvedValue(projectOf([renderingPage()]))
    mocks.status.mockRejectedValue(new ApiError(503, 'SERVICE_UNAVAILABLE', '服务暂时不可用'))

    const state = active.run(() => useProject())!
    await state.load('proj')
    await vi.advanceTimersByTimeAsync(1000)
    await vi.advanceTimersByTimeAsync(2000)

    expect(state.pollFailed.value).toBe(true)
    expect(state.error.value).toContain('恢复进度')
    expect(state.polling.value).toBe(false)

    mocks.status.mockReset()
    mocks.status.mockResolvedValue(statusOf([finishedPage()]))
    await state.resumePolling()
    await vi.advanceTimersByTimeAsync(10)

    expect(state.pollFailed.value).toBe(false)
    expect(state.error.value).toBe('')
    expect(mocks.status).toHaveBeenCalled()
  })

  it('shares recovery while the detail request is pending and starts only one status loop', async () => {
    mocks.detail.mockResolvedValue(projectOf([renderingPage()]))
    mocks.status.mockRejectedValue(new ApiError(503, 'SERVICE_UNAVAILABLE', '服务暂时不可用'))
    const state = active.run(() => useProject())!
    await state.load('proj')
    await vi.advanceTimersByTimeAsync(3000)
    expect(state.pollFailed.value).toBe(true)

    let resolveDetail!: (value: Project) => void
    const pendingDetail = new Promise<Project>(resolve => { resolveDetail = resolve })
    mocks.detail.mockReset()
    mocks.detail.mockReturnValueOnce(pendingDetail).mockResolvedValue(projectOf([finishedPage()]))
    mocks.status.mockReset()
    mocks.status.mockResolvedValue(statusOf([finishedPage()]))
    try {
      const first = state.resumePolling()
      const second = state.resumePolling()
      expect(mocks.detail).toHaveBeenCalledTimes(1)
      resolveDetail(projectOf([renderingPage()]))
      await Promise.all([first, second])
      await flushPromises()
      expect(mocks.status).toHaveBeenCalledTimes(1)
      expect(state.project.value?.pages[0].previewFresh).toBe(true)
      expect(state.pollFailed.value).toBe(false)
      expect(state.polling.value).toBe(false)
    } finally {
      resolveDetail(projectOf([finishedPage()]))
    }
  })
})

describe('STATIC-M01 坏图标记随新预览失效并可单独重试', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    mocks.detail.mockResolvedValue(projectOf([finishedPage()]))
    mocks.render.mockResolvedValue({ projectId: 'proj', queued: [], skipped: [], failed: [] })
  })

  it('shows the image again after the preview changes and offers a retry entry', async () => {
    const wrapper = mount(ProjectPage)
    await flushPromises()

    expect(wrapper.find('.project-preview-stage img').exists()).toBe(true)
    await wrapper.get('.project-preview-stage img').trigger('error')
    expect(wrapper.find('.project-preview-stage img').exists()).toBe(false)
    expect(wrapper.text()).toContain('预览图片加载失败')

    // 同一预览资源：重试入口让图片重新出现，不需要刷新整个应用
    const retry = wrapper.findAll('button').find(button => button.text().includes('重新加载图片'))!
    await retry.trigger('click')
    await flushPromises()
    expect(wrapper.find('.project-preview-stage img').exists()).toBe(true)

    // 再次失败后，新预览（资源与版本变化）不应被上一次失败继续隐藏
    await wrapper.get('.project-preview-stage img').trigger('error')
    expect(wrapper.find('.project-preview-stage img').exists()).toBe(false)
    mocks.detail.mockResolvedValue(
      projectOf([finishedPage({ previewAssetId: 'asset-2', revision: 3 })]),
    )
    const render = wrapper.findAll('button').find(button => button.text().includes('生成全部页面'))!
    await render.trigger('click')
    await flushPromises()
    expect(wrapper.find('.project-preview-stage img').exists()).toBe(true)
    wrapper.unmount()
  })
})

describe('STATIC-M03 项目列表失败不再被当成空结果', () => {
  beforeEach(() => {
    vi.useRealTimers()
    vi.resetAllMocks()
    mocks.tasks.mockResolvedValue({ items: [] })
  })

  it('reports the failure, keeps old projects, and retries without reloading the app', async () => {
    mocks.list.mockRejectedValueOnce(new ApiError(500, 'INTERNAL_ERROR', '服务暂时出现问题，请稍后重试'))
    const wrapper = mount(HistoryPage, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('多页项目列表加载失败')

    mocks.list.mockResolvedValue({
      items: [{
        id: 'proj-a',
        title: '项目甲',
        scenario: 'poster',
        revision: 1,
        pageCount: 2,
        coverAssetId: null,
        createdAt: '2026-12-09T00:00:00Z',
        updatedAt: '2026-12-09T00:00:00Z',
      }],
    })
    const retry = wrapper.findAll('button').find(button => button.text().includes('重试加载项目'))!
    await retry.trigger('click')
    await flushPromises()

    expect(wrapper.text()).not.toContain('多页项目列表加载失败')
    expect(wrapper.text()).toContain('项目甲')
    wrapper.unmount()
  })

  it('preserves an existing project list when a later reload fails, then replaces it on recovery', async () => {
    const item = {
      id: 'proj-a', title: '已保存的项目甲', scenario: 'poster', revision: 1,
      pageCount: 2, coverAssetId: null, createdAt: '2026-12-09T00:00:00Z',
      updatedAt: '2026-12-09T00:00:00Z',
    }
    // 普通作品暂时失败时，用户仍能看到已成功读取的多页项目并点击重新加载。
    mocks.tasks.mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', '作品列表暂不可用'))
      .mockResolvedValue({ items: [] })
    mocks.list.mockResolvedValueOnce({ items: [item] })
      .mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', '项目服务暂不可用'))
      .mockResolvedValueOnce({ items: [{ ...item, title: '恢复后的项目甲' }] })
    const wrapper = mount(HistoryPage, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    try {
      await flushPromises()
      expect(wrapper.findAll('.project-card')).toHaveLength(1)
      expect(wrapper.text()).toContain('已保存的项目甲')
      const reload = wrapper.findAll('button').find(button => button.text() === '重新加载')!
      await reload.trigger('click')
      await flushPromises()
      expect(wrapper.text()).toContain('多页项目列表加载失败')
      expect(wrapper.text()).toContain('上一次成功读取的项目')
      expect(wrapper.findAll('.project-card')).toHaveLength(1)
      expect(wrapper.text()).toContain('已保存的项目甲')
      const retry = wrapper.findAll('button').find(button => button.text() === '重试加载项目')!
      await retry.trigger('click')
      await flushPromises()
      expect(wrapper.text()).not.toContain('多页项目列表加载失败')
      expect(wrapper.text()).not.toContain('已保存的项目甲')
      expect(wrapper.text()).toContain('恢复后的项目甲')
      expect(wrapper.findAll('.project-card')).toHaveLength(1)
      expect(mocks.list).toHaveBeenCalledTimes(3)
    } finally {
      wrapper.unmount()
    }
  })
})
