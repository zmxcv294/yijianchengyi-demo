import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import AccountPage from '../src/pages/AccountPage.vue'
import { ApiError } from '../src/api/client'
import { workspace, type Identity, type Verification } from '../src/api/workspace'

vi.mock('../src/api/workspace', () => ({
  workspace: { me: vi.fn(), verification: vi.fn(), register: vi.fn(), reset: vi.fn(), login: vi.fn() },
}))
vi.mock('../src/api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../src/api/client')>(),
  ensureSession: vi.fn().mockResolvedValue({}),
}))

let page: VueWrapper
const email = 'sample@example.com'
const mobile = '13812345678'
const input = () => page.get('#account-address')
const code = () => page.get('#account-code')
const send = () => page.get('.verification-input button')
const tab = (n: number) => page.findAll('.account-tabs button')[n].trigger('click')
const requestCode = async () => { await send().trigger('click'); await flushPromises() }
const submit = async () => { await page.get('form').trigger('submit'); await flushPromises() }
async function open(verificationChannels?: Identity['verificationChannels'], verificationMode = 'smtp') {
  vi.mocked(workspace.me).mockResolvedValue({
    account: null, verificationMode, verificationChannels, anonymousTaskCount: 0,
  })
  page = mount(AccountPage, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
}

beforeEach(() => { vi.clearAllMocks() })
afterEach(() => {
  page.unmount()
  vi.useRealTimers()
})

describe('账号验证码通道', () => {
  it('未配置时关闭注册和找回密码，不展示开发验证码，仍允许登录', async () => {
    await open({ email: false, sms: false }, 'development')
    for (const n of [1, 2]) {
      await tab(n)
      expect(page.text()).toContain(n === 1 ? '注册已暂停' : '找回密码暂不可用')
      expect(page.text()).not.toContain('开发验证码模式')
      expect(send().attributes('disabled')).toBeDefined()
      expect(page.get('.account-submit').attributes('disabled')).toBeDefined()
    }
    await tab(0)
    await input().setValue(email)
    await page.get('#account-password').setValue('example-login')
    await submit()
    expect(workspace.login).toHaveBeenCalledWith(email, 'example-login', false)
    expect(workspace.verification).not.toHaveBeenCalled()
  })

  it.each(['live', 'development'])('即使配置短信也仅允许邮箱注册，保留原手机账号登录（%s）', async mode => {
    await open({ email: true, sms: true }, mode)
    await input().setValue('+86 ' + mobile)
    await page.get('#account-password').setValue('example-login')
    await submit()
    expect(workspace.login).toHaveBeenCalledWith(mobile, 'example-login', false)
    await tab(1)
    expect((input().element as HTMLInputElement).value).toBe('')
    expect(input().attributes('type')).toBe('email')
    expect(input().attributes('placeholder')).toBe('输入邮箱')
    expect(page.text()).not.toMatch(/手机|短信/)
    for (const value of [mobile, '+86 ' + mobile]) {
      await input().setValue(value)
      expect(page.text()).toContain('请输入有效的邮箱地址')
      expect(send().attributes('disabled')).toBeDefined()
      await requestCode()
    }
    expect(workspace.verification).not.toHaveBeenCalled()
    await input().setValue(email)
    expect(send().attributes('disabled')).toBeUndefined()
  })

  it('只有短信时暂停注册，仍允许旧账号找回密码', async () => {
    await open({ email: false, sms: true }, 'live')
    await tab(1)
    expect(page.text()).toContain('注册已暂停')
    expect(page.text()).not.toMatch(/手机|短信/)
    expect(send().attributes('disabled')).toBeDefined()
    await tab(2)
    await input().setValue(mobile)
    expect(send().attributes('disabled')).toBeUndefined()
  })

  it('邮箱注册发送后用返回的 challenge 提交', async () => {
    await open({ email: true, sms: false })
    await tab(1)
    expect(page.text()).toContain('请使用邮箱注册')
    await input().setValue(mobile)
    await requestCode()
    expect(workspace.verification).not.toHaveBeenCalled()
    await input().setValue('  ' + email + ' ')
    vi.mocked(workspace.verification).mockResolvedValueOnce({
      mode: 'smtp', challengeId: 'email-id', expiresIn: 600, developmentCode: '999999',
    })
    await requestCode()
    expect(workspace.verification).toHaveBeenCalledWith(email, 'register')
    expect(page.text()).toContain('请查收邮箱')
    expect(page.text()).not.toContain('999999')
    await page.get('#account-password').setValue('example-register')
    await page.get('#account-nickname').setValue('小艺')
    await page.get('.consent-row input').setValue(true)
    await code().setValue('012345')
    await submit()
    expect(workspace.register).toHaveBeenCalledWith({
      address: email, code: '012345', challengeId: 'email-id', nickname: '小艺', password: 'example-register',
    })
  })

  it('短信找回密码支持 +86，完成后保留成功提示并返回登录', async () => {
    await open({ email: false, sms: true })
    await tab(2)
    expect(page.text()).toContain('仅支持找回手机账号')
    await input().setValue(email)
    expect(send().attributes('disabled')).toBeDefined()
    await input().setValue('+86 ' + mobile)
    vi.mocked(workspace.verification).mockResolvedValueOnce({ mode: 'sms', challengeId: 'sms-id', expiresIn: 600 })
    await requestCode()
    expect(workspace.verification).toHaveBeenCalledWith(mobile, 'reset')
    expect(page.text()).toContain('请查看手机短信')
    await page.get('#account-password').setValue('example-password')
    await code().setValue('654321')
    vi.mocked(workspace.reset).mockResolvedValueOnce({ message: '密码已重置' })
    await submit()
    expect(workspace.reset).toHaveBeenCalledWith({
      address: mobile, code: '654321', challengeId: 'sms-id', password: 'example-password',
    })
    expect(page.text()).toContain('密码已重置')
    expect(page.find('#account-code').exists()).toBe(false)
  })

  it('兼容没有通道信息的开发服务，切换地址或用途清空验证码，按地址共享冷却', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    await open(undefined, 'development')
    await tab(1)
    await input().setValue(email)
    vi.mocked(workspace.verification).mockResolvedValueOnce({
      mode: 'development', challengeId: 'local', expiresIn: 600, developmentCode: '000001',
    })
    await requestCode()
    expect(page.get('[data-testid=development-code]').text()).toBe('000001')
    expect(send().text()).toContain('60 秒后重发')
    await code().setValue('000001')
    await tab(2)
    expect(page.find('[data-testid=development-code]').exists()).toBe(false)
    expect((code().element as HTMLInputElement).value).toBe('')
    expect(send().attributes('disabled')).toBeDefined()
    await input().setValue(mobile)
    expect(send().attributes('disabled')).toBeUndefined()
    await input().setValue(email.toUpperCase())
    expect(send().attributes('disabled')).toBeDefined()
    vi.advanceTimersByTime(60_000)
    await nextTick()
    expect(send().attributes('disabled')).toBeUndefined()
    expect(page.get('.account-submit').attributes('disabled')).toBeDefined()
    expect(workspace.verification).toHaveBeenCalledTimes(1)
  })

  it('服务商拒绝请求后限制同一地址重发，不显示成功且允许更换通道', async () => {
    await open({ email: true, sms: true })
    await tab(2)
    await input().setValue(mobile)
    vi.mocked(workspace.verification).mockRejectedValueOnce(
      new ApiError(503, 'VERIFICATION_SEND_FAILED', '短信验证码发送失败，请稍后重试'),
    )
    await requestCode()
    expect(send().attributes('disabled')).toBeDefined()
    expect(page.text()).toContain('秒后重发')
    expect(page.text()).not.toContain('已提交短信')
    await input().setValue(email)
    expect(send().attributes('disabled')).toBeUndefined()
  })

  it('网络异常时不进入冷却，重试成功后清除旧错误，改地址时清除成功提示和挑战', async () => {
    await open()
    await tab(1)
    await input().setValue(email)
    vi.mocked(workspace.verification).mockRejectedValueOnce(new Error('发送失败，请稍后重试'))
      .mockResolvedValueOnce({ mode: 'smtp', challengeId: 'new', expiresIn: 600 })
    await requestCode()
    expect(page.get('[role=alert]').text()).toContain('发送失败')
    expect(send().attributes('disabled')).toBeUndefined()
    await requestCode()
    expect(page.find('[role=alert]').exists()).toBe(false)
    expect(page.text()).toContain('请查收邮箱')
    await input().setValue(mobile)
    expect(page.text()).not.toContain('请查收邮箱')
    expect(page.get('.account-submit').attributes('disabled')).toBeDefined()
  })

  it('发送中的迟到响应不会把旧地址的挑战绑定到新地址', async () => {
    await open({ email: true, sms: true })
    await tab(1)
    await input().setValue(email)
    let resolve!: (v: Verification) => void
    vi.mocked(workspace.verification).mockReturnValueOnce(new Promise(done => { resolve = done }))
    await requestCode()
    expect(page.get('.account-tabs button').attributes('disabled')).toBeDefined()
    const field = input().element as HTMLInputElement
    field.value = mobile
    field.dispatchEvent(new Event('input'))
    resolve({ mode: 'smtp', challengeId: 'late', expiresIn: 600 })
    await flushPromises()
    expect(page.text()).not.toContain('请查收邮箱')
    expect(page.get('.account-submit').attributes('disabled')).toBeDefined()
  })
})
