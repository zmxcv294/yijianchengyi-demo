/**
 * 2026-12-03 验收发现的两个高级编辑器缺陷，原样保留为长期回归。
 *
 * 来源：docs/acceptance/2026-12-03-d522608/tests/frontend/stage-editor-audit.spec.ts
 * 被测版本 d522608 上这两条均失败；PR #9（43cec1ac）修复后通过。
 *
 * 相对原始审计用例的唯一改动：移除已废弃的 @fields-replace 监听
 * （该事件在 PR #9 中删除，Vue 对未声明的监听不报错，但留着会误导后续维护）。
 *
 * BUG-E01 撤销样式会覆盖主表单后来修改的内容
 * BUG-E02 有图片时区域图错误使用无图布局（poster 模板 body：有图 y=972、无图 y=550）
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, reactive } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { api } from '../src/api/client'
import LayoutEditor from '../src/components/LayoutEditor.vue'
import template from '../../templates/poster-modern-v1.json'

vi.mock('../src/api/client', () => ({
  api: { layout: vi.fn(), saveLayout: vi.fn() },
  errorText: (error: Error) => error.message,
}))

const wrappers: VueWrapper[] = []
beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.layout).mockResolvedValue({
    revision: 1,
    document: JSON.parse(JSON.stringify(template)),
    customized: false,
  })
})
afterEach(() => { wrappers.splice(0).forEach(wrapper => wrapper.unmount()) })

function setup(imagePresent: boolean) {
  const Harness = defineComponent({
    components: { LayoutEditor },
    setup() {
      const fields = reactive({
        title: '审计标题',
        subtitle: '',
        body: '审计正文',
        time: '原时间',
        location: '图书馆',
        organizer: '阅读社',
      })
      return {
        fields,
        imagePresent,
        task: { id: 'audit-task', templateId: template.id, revision: 1 },
        flush: async () => ({ id: 'audit-task', revision: 1 }),
      }
    },
    template: `<LayoutEditor :task="task" :fields="fields" :dirty="false" :busy="false" :image-present="imagePresent" :flush="flush" />`,
  })
  const wrapper = mount(Harness)
  wrappers.push(wrapper)
  return wrapper
}

describe('2026-12-03 验收审计回归（BUG-E01 / BUG-E02）', () => {
  it('uses the image-present body box in the editor map', async () => {
    const wrapper = setup(true)
    await flushPromises()
    const body = wrapper.findAll('.layout-map-field').find(button => button.text() === '审计正文')!
    const expected = template.fields.body.box.y / template.canvas.height * 100 + '%'
    expect(expected).toBe('67.5%')
    expect((body.element as HTMLElement).style.top).toBe(expected)
  })

  it('does not overwrite newer main-form content when undoing a style edit', async () => {
    const wrapper = setup(false)
    await flushPromises()
    const center = wrapper.findAll('.segmented-control button').find(button => button.text() === '居中')!
    await center.trigger('click')
    const vm = wrapper.vm as unknown as { fields: { time: string } }
    vm.fields.time = '后来在主表单修改的新时间'
    await flushPromises()
    await wrapper.get('button[title^="撤销"]').trigger('click')
    expect(vm.fields.time).toBe('后来在主表单修改的新时间')
  })
})
