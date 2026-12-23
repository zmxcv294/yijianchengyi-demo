<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AccountSecurityPanel from '../components/AccountSecurityPanel.vue'
import OperationsPanel from '../components/OperationsPanel.vue'
import { ApiError, ensureSession, errorText } from '../api/client'
import { workspace } from '../api/workspace'
import type { Identity, Verification } from '../api/workspace'
const identity = ref<Identity | null>(null)
const mode = ref<'login' | 'register' | 'reset'>('login')
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const message = ref('')
const address = ref('')
const password = ref('')
const nickname = ref('')
const code = ref('')
const verification = ref<Verification | null>(null)
const importAnonymous = ref(false)
const registrationConsent = ref(false)
const logoutConfirm = ref(false)
const channels = computed(() => identity.value?.verificationChannels)
const phoneRecovery = computed(() => mode.value === 'reset' &&
  (channels.value?.sms ?? identity.value?.verificationMode === 'development'))
const addressLabel = computed(() => {
  if (mode.value === 'login') return '邮箱或已有账号的手机号'
  if (!phoneRecovery.value) return '邮箱'
  return channels.value?.email === false ? '手机号' : '邮箱或手机号'
})
const normalized = computed(() => address.value.trim().replace(/^\+86\s*(?=1[3-9]\d{9}$)/, ''))
const channel = computed(() => {
  if (phoneRecovery.value && /^1[3-9]\d{9}$/.test(normalized.value)) return 'sms'
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalized.value)) return 'email'
  return null
})
const closed = computed(() => channels.value?.email === false && !phoneRecovery.value)
const development = computed(() => identity.value?.verificationMode === 'development' && !closed.value)
const supported = computed(() => !!identity.value && !!channel.value && channels.value?.[channel.value] !== false)
const verificationHint = computed(() => {
  if (!identity.value) return '请先重新连接账号服务。'
  if (mode.value === 'register') {
    if (closed.value) return '本站暂未开通邮箱验证，注册已暂停。已有账号可直接登录。'
    return normalized.value && !channel.value ? '请输入有效的邮箱地址。' : '请使用邮箱注册，验证码将用于确认邮箱归属。'
  }
  if (closed.value) return '找回密码暂不可用，请联系管理员。'
  if (!phoneRecovery.value) return '请输入注册时使用的邮箱。'
  if (channels.value?.email === false) return '仅支持找回手机账号，请输入原账号的手机号。'
  return '请输入已有账号的邮箱或中国大陆手机号，手机号可带 +86 前缀。'
})

// The server shares a resend limit across registration and password reset for one address.
const nextSend = new Map<string, number>()
const waitSeconds = ref(0)
let timer: number | undefined
let formRevision = 0
function refreshCooldown() {
  window.clearTimeout(timer)
  const until = nextSend.get(normalized.value.toLowerCase()) || 0
  waitSeconds.value = Math.max(0, Math.ceil((until - Date.now()) / 1000))
  if (waitSeconds.value && mode.value !== 'login') timer = window.setTimeout(refreshCooldown, 1000)
}
watch(mode, () => {
  if (mode.value === 'register' && /^1[3-9]\d{9}$/.test(normalized.value)) address.value = ''
}, { flush: 'sync' })
watch([address, mode], () => {
  formRevision++
  registrationConsent.value = false
  importAnonymous.value = false
  verification.value = null
  code.value = ''
  error.value = ''
  message.value = ''
  refreshCooldown()
}, { flush: 'sync' })
onUnmounted(() => { formRevision++; window.clearTimeout(timer) })
async function load() {
  loading.value = true; error.value = ''
  try { await ensureSession(); identity.value = await workspace.me(); nickname.value = identity.value.account?.nickname || '' }
  catch (cause) { error.value = errorText(cause) }
  finally { loading.value = false }
}
async function perform(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true; error.value = ''; message.value = ''
  try { await ensureSession(); await action() }
  catch (cause) { error.value = errorText(cause) }
  finally { busy.value = false }
}
function sendCode() {
  if (mode.value === 'login' || !supported.value || waitSeconds.value) return
  const revision = formRevision
  const recipient = normalized.value
  const purpose = mode.value
  return perform(async () => {
    if (revision !== formRevision) return
    let response: Verification
    try {
      response = await workspace.verification(recipient, purpose)
    } catch (cause) {
      // A rejected provider request still counts against the server's resend limit.
      if (cause instanceof ApiError && cause.code === 'VERIFICATION_SEND_FAILED') {
        nextSend.set(recipient.toLowerCase(), Date.now() + 60_000)
        refreshCooldown()
      }
      if (revision !== formRevision) return
      throw cause
    }
    nextSend.set(recipient.toLowerCase(), Date.now() + 60_000)
    if (revision !== formRevision) return
    refreshCooldown()
    code.value = ''
    verification.value = response
    if (response.mode === 'development') return
    message.value = response.mode === 'sms'
      ? '已提交短信发送请求，请查看手机短信。'
      : '已提交邮件发送请求，请查收邮箱或检查垃圾邮件。'
  })
}
function submit() {
  return perform(async () => {
    if (mode.value === 'login') {
      await workspace.login(normalized.value, password.value, importAnonymous.value)
      message.value = '登录成功。已切换到账号工作区，原身份的离线副本不会自动恢复到此账号。'
    } else {
      if (!supported.value || !verification.value) throw new Error('请先获取验证码。')
      const payload = { address: normalized.value, password: password.value, challengeId: verification.value.challengeId, code: code.value }
      if (mode.value === 'register') {
        if (!registrationConsent.value) throw new Error('请先确认将当前匿名工作区绑定到新账号。')
        await workspace.register({ ...payload, nickname: nickname.value.trim() })
        message.value = '注册成功，当前匿名工作区已绑定到新账号。'
      } else {
        const result = await workspace.reset(payload)
        mode.value = 'login'; message.value = result.message
      }
    }
    password.value = ''; code.value = ''; verification.value = null
    await load()
  })
}
function profile() { return perform(async () => { await workspace.profile(nickname.value.trim()); message.value = '昵称已更新。'; await load() }) }
function logout() {
  return perform(async () => {
    await workspace.logout()
    logoutConfirm.value = false
    mode.value = 'login'
    importAnonymous.value = false
    message.value = '已退出并回到匿名工作区。账号作品仍保留在账号中。'
    await load()
  })
}
onMounted(load)
</script>
<template>
  <div class="page account-page"><div class="section-heading"><div><span class="eyebrow">你的创作工作区</span><h1>账号与身份</h1><p class="muted">账号作品跨登录保留，匿名作品依赖当前浏览器会话。</p></div></div>
    <div v-if="error" class="error-card" role="alert"><p>{{ error }}</p><button class="text-button" :disabled="busy" @click="load">重新连接</button></div>
    <div v-if="message" class="success-notice" role="status">{{ message }}</div>
    <div v-if="loading" class="empty-state"><span class="spinner" />正在读取身份…</div>
    <div v-else-if="identity?.account" class="account-grid"><section class="editor-panel account-panel"><span class="eyebrow">当前账号</span><h2>{{ identity.account.nickname }}</h2><dl class="export-info"><div><dt>账号</dt><dd>{{ identity.account.address }}</dd></div><div><dt>角色</dt><dd>{{ identity.account.role === 'admin' ? '管理员' : identity.account.role === 'reviewer' ? '审核员' : '普通用户' }}</dd></div></dl><form @submit.prevent="profile"><label for="nickname-edit" class="field-label">昵称</label><input id="nickname-edit" v-model="nickname" required maxlength="40" /><button class="button outline" :disabled="busy || !nickname.trim()">保存昵称</button></form><div class="inline-actions"><RouterLink class="button primary" to="/history">查看账号作品</RouterLink><button class="text-button danger-text" :disabled="busy" @click="logoutConfirm = true">退出登录</button></div></section><aside class="account-help"><h3>身份切换与草稿</h3><p>离开创作页面时，未同步文字会保留在当前身份的浏览器副本中。账号切换后，不会自动把旧身份的离线文字写入新身份。</p><p>使用前请先保存重要文字。忘记密码时，可退出后使用“找回密码”。</p></aside></div>
    <div v-else class="account-grid"><section class="editor-panel account-panel">
      <div class="tabs account-tabs">
        <button :disabled="busy" :class="{ selected: mode === 'login' }" @click="mode = 'login'">登录</button>
        <button :disabled="busy" :class="{ selected: mode === 'register' }" @click="mode = 'register'">注册</button>
        <button :disabled="busy" :class="{ selected: mode === 'reset' }" @click="mode = 'reset'">找回密码</button>
      </div>
      <div v-if="mode !== 'login' && development" class="development-notice">
        <strong>开发验证码模式</strong><p>验证码仅在本页面显示，供本地开发演示，不会实际发送。</p>
      </div>
      <form @submit.prevent="submit">
        <p v-if="mode !== 'login'" id="verification-hint" role="status">{{ verificationHint }}</p>
        <fieldset :disabled="busy || (mode !== 'login' && closed)">
          <label class="field-label" for="account-address">{{ addressLabel }}</label>
          <input id="account-address" v-model="address" required maxlength="254" minlength="5"
            :type="mode !== 'login' && !phoneRecovery ? 'email' : 'text'"
            :aria-describedby="mode !== 'login' ? 'verification-hint' : undefined"
            autocomplete="username" :placeholder="'输入' + addressLabel" />
          <template v-if="mode === 'register'">
            <label class="field-label" for="account-nickname">昵称</label>
            <input id="account-nickname" v-model="nickname" required maxlength="40" autocomplete="nickname" />
          </template>
          <label class="field-label" for="account-password">{{ mode === 'reset' ? '新密码' : '密码' }}</label>
          <input id="account-password" v-model="password" type="password" required minlength="8" maxlength="128"
            :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" placeholder="8 至 128 位" />
          <template v-if="mode !== 'login'">
            <label class="field-label" for="account-code">验证码</label>
            <div class="verification-input">
              <input id="account-code" v-model="code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6"
                required autocomplete="one-time-code" :disabled="!verification" placeholder="6 位验证码" />
              <button type="button" class="button outline" :disabled="busy || !supported || waitSeconds > 0" @click="sendCode">
                {{ waitSeconds ? waitSeconds + ' 秒后重发' : verification ? '重新获取' : '获取验证码' }}
              </button>
            </div>
            <div v-if="development && verification?.mode === 'development' && verification.developmentCode" class="development-notice" role="status">
              <strong>本地开发验证码 <span data-testid="development-code">{{ verification.developmentCode }}</span></strong>
              <p>有效 {{ Math.floor(verification.expiresIn / 60) }} 分钟。请仅在本页面使用。</p>
            </div>
          </template>
          <label v-if="mode === 'login'" class="consent-row"><input v-model="importAnonymous" type="checkbox" /><span>我同意将当前匿名工作区的 {{ identity?.anonymousTaskCount || 0 }} 份服务端作品及素材导入本账号。未勾选则在退出账号后回到原匿名作品。离线副本不自动导入。</span></label>
          <label v-if="mode === 'register'" class="consent-row"><input v-model="registrationConsent" type="checkbox" required /><span>我同意将当前匿名工作区绑定到新账号（含已保存作品和素材）。</span></label>
          <button class="button primary account-submit" :disabled="busy || (mode !== 'login' && (!supported || !verification))">
            {{ busy ? '正在处理…' : mode === 'login' ? '登录账号' : mode === 'register' ? '注册并绑定工作区' : '重置密码' }}
          </button>
        </fieldset>
      </form>
    </section>
      <aside class="account-help"><h3>先创作，也可以稍后登录</h3><p>匿名模式可使用核心排版、草稿和素材功能。登录时可自行决定是否导入当前匿名作品。</p><p>注册会将当前匿名工作区绑定到新账号，请确认这台浏览器中的作品属于你。</p><RouterLink class="text-button" to="/create">返回创作 →</RouterLink></aside></div>
    <AccountSecurityPanel v-if="identity?.account" :account="identity.account" @changed="load" />
    <OperationsPanel v-if="identity?.account?.role === 'admin'" />
    <div v-if="logoutConfirm" class="management-modal" role="dialog" aria-modal="true" aria-label="确认退出登录"><div class="management-dialog"><h2>退出当前账号？</h2><p>账号作品仍会保留。退出后会进入新的匿名会话，请先确认重要修改已保存。</p><div class="inline-actions"><button class="button primary" :disabled="busy" @click="logout">确认退出</button><button class="button outline" :disabled="busy" @click="logoutConfirm = false">取消</button></div></div></div>
  </div>
</template>

<style scoped>
#verification-hint { margin: 0; color: #465a40; font-size: 14px; line-height: 1.6; }
</style>
