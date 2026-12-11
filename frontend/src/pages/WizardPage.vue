<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import { styleLabels } from '../api/types'
import { modelFallbackWarning } from '../api/modelFallback'
import type { ProjectPage } from '../api/projects'
import { useWizard } from '../composables/useWizard'

const route = useRoute()
const router = useRouter()
const wizard = useWizard((planId, projectId) => router.replace({ name: 'WizardDetail', params: { planId },
  query: projectId ? { project: projectId } : {} }))
const { plan, project, rawText, style, pageCount, outline, checkedFacts, recent, loading, busy, error,
  requestId, listError, draftNote, notice, mode, polling, pollFailed, elapsed, conflicted, inputDirty, dirty,
  confirmed, canConfirm, canExport } = wizard
const planId = computed(() => typeof route.params.planId === 'string' ? route.params.planId : '')
const queryProject = computed(() => typeof route.query.project === 'string' ? route.query.project : '')
const stage = computed(() => project.value ? 3 : plan.value?.plan ? 2 : 1)
const locked = computed(() => !!busy.value || loading.value)
const recordedMode = computed(() => plan.value?.analysisMode || mode.value)
const fallbackWarning = computed(() => modelFallbackWarning(plan.value?.analysisMode, plan.value?.plan?.warnings))
const broken = ref<string[]>([])
const pageKind = { cover: '封面', content: '正文', closing: '结尾' }
const factLabels: Record<string, string> = { time: '时间', location: '地点', person: '人物 / 主办方', amount: '金额', contact: '联系方式' }
const percent = computed(() => project.value?.summary.total ? Math.round(project.value.summary.fresh / project.value.summary.total * 100) : 0)
const previewKey = (page: ProjectPage) => `${page.id}:${page.previewAssetId}:${page.revision}`
const previewUrl = (page: ProjectPage) => page.previewFresh && page.previewAssetId && !broken.value.includes(previewKey(page))
  ? `/api/assets/${encodeURIComponent(page.previewAssetId)}/file?v=${page.revision}` : ''
const pageLabel = (page: ProjectPage) => page.displayName || page.fields.title || `第${page.position + 1}页`
const pageState = (page: ProjectPage) => page.activeJob ? '生成中' : page.previewFresh ? '已生成' :
  page.confirmedRevision !== page.revision ? '待确认' : page.phase === 'failed' ? '生成失败' : '待重新生成'

watch([planId, queryProject], ([id, projectId]) => {
  if (id && plan.value?.id === id && (!projectId || project.value?.id === projectId)) return
  broken.value = []
  void wizard.load(id || undefined, projectId || undefined)
}, { immediate: true })

function example() {
  rawText.value = '标题：校园创作交流会。\n时间：2026年12月12日14:00。\n地点：图书馆报告厅。\n主办方：学生创作社。\n正文：本次交流会分享校园图文创作的实践方法。首先介绍活动背景与创作目标。随后展示从收集资料到选择模板的制作过程。大家可以交流标题组织与信息呈现的经验。接着讨论作品修改与团队协作的方法。最后说明参与方式并邀请同学分享作品。'
}
async function reloadKeepingInput() {
  const keep = !plan.value || dirty.value
  const saved = { rawText: rawText.value, style: style.value, pageCount: pageCount.value,
    outline: outline.value.map(row => ({ ...row })) }
  await wizard.load(planId.value || undefined, queryProject.value || undefined)
  if (keep) {
    rawText.value = saved.rawText; style.value = saved.style; pageCount.value = saved.pageCount
    outline.value = saved.outline
    notice.value = '已重新载入并保留你的输入，请核对后重新规划。'
  }
}
</script>

<template>
  <div class="page wizard-page">
    <header class="wizard-heading">
      <div>
        <p class="wizard-eyebrow">多页演示 · 一次整理，逐页成稿</p>
        <h1>把整份资料，变成一套演示。</h1>
        <p class="muted">选择主题与页数，核对大纲和事实，再生成可放映的 PPTX。</p>
      </div>
      <RouterLink class="button outline compact" to="/wizard" v-if="planId">新建一套<AppIcon name="plus" :size="15" /></RouterLink>
      <RouterLink class="button outline compact" to="/create" v-else>制作单页<AppIcon name="arrow" :size="15" /></RouterLink>
    </header>

    <div class="wizard-mode" :class="{ mock: recordedMode === 'mock' }">
      <AppIcon :name="recordedMode === 'real' ? 'spark' : 'file'" :size="17" />
      <span v-if="recordedMode === 'mock'"><strong>Mock 演示</strong>：{{ plan?.analysisMode === 'mock' ? '本次规划由本地规则生成' : '使用本地规则拆分文字' }}。排版和文件导出实际执行。</span>
      <span v-else-if="plan?.analysisMode === 'real'"><strong>真实模型规划</strong>：本次规划由真实模型生成，内容仍需人工核对。</span>
      <span v-else-if="recordedMode === 'real'"><strong>真实模型已配置</strong>：将尝试真实模型规划，内容仍需人工核对。</span>
      <span v-else>正在确认服务模式…</span>
    </div>
    <p v-if="fallbackWarning" class="wizard-mode mock model-fallback-notice" role="status">{{ fallbackWarning }}</p>
    <ol class="wizard-steps" aria-label="整套创作步骤">
      <li v-for="(label, index) in ['资料与主题', '大纲与事实确认', '生成与下载']" :key="label" :class="{ current: stage === index + 1, complete: stage > index + 1 }" :aria-current="stage === index + 1 ? 'step' : undefined">
        <span>{{ stage > index + 1 ? '✓' : index + 1 }}</span>{{ label }}
      </li>
    </ol>

    <div v-if="error" class="error-card wizard-alert" role="alert">
      <AppIcon name="warning" /><div><strong>{{ error }}</strong><small v-if="requestId">请求编号：{{ requestId }}</small>
        <button v-if="pollFailed" class="text-button" :disabled="locked" @click="wizard.resumePolling()">{{ polling ? '正在恢复…' : '恢复进度' }}</button>
        <button v-else-if="project && !conflicted" class="text-button" :disabled="locked" @click="wizard.refreshProject()">刷新进度</button>
        <button v-else class="text-button" :disabled="locked" @click="reloadKeepingInput">重新载入并保留输入</button>
      </div>
    </div>
    <p v-if="notice" class="wizard-notice" role="status">{{ notice }}</p>
    <div v-if="loading" class="empty-state" aria-live="polite"><span class="spinner" /><p>正在读取创作与服务状态…</p></div>

    <template v-else>
      <details class="wizard-panel wizard-material" :open="!project">
        <summary><span>01 <strong>资料与主题</strong></span><small>{{ plan ? `计划版本 ${plan.revision}` : '新建横版演示' }}</small></summary>
        <div class="wizard-material-grid">
          <div class="wizard-input">
            <div class="wizard-label-row"><label for="wizard-material">完整创作资料</label><button type="button" class="text-button" :disabled="locked" @click="example">填入演示样例</button></div>
            <textarea id="wizard-material" v-model="rawText" :disabled="locked" maxlength="20000" rows="10" placeholder="写下标题、时间、地点、主办方和足够的正文。系统会先生成大纲，再请你核对重要事实。" />
            <div class="wizard-field-foot"><span>{{ rawText.length }} / 20000 字</span><span>{{ draftNote || '生成规划后保存到服务端；未提交内容仅暂存在本标签页。' }}</span></div>
          </div>
          <aside class="wizard-settings">
            <label for="wizard-style">演示主题</label>
            <select id="wizard-style" v-model="style" :disabled="locked">
              <option value="modern">现代简洁（推荐）</option><option value="fresh">清新</option><option value="elegant">典雅</option>
              <option value="retro">复古</option><option value="lively">活泼</option><option value="asymmetric">不对称</option>
            </select>
            <div class="wizard-theme-sample" :class="`theme-${style}`" aria-hidden="true"><span /><i /><i /><i /><em /></div>
            <p class="wizard-small">{{ styleLabels[style] }}主题 · 16:9 横版<br />版式示意，最终效果以生成预览为准。</p>
            <label for="wizard-pages">目标页数</label>
            <select id="wizard-pages" v-model.number="pageCount" :disabled="locked"><option v-for="count in 10" :key="count" :value="count">{{ count }} 页{{ count === 6 ? '（推荐）' : '' }}</option></select>
            <p class="wizard-small">资料太少或某页留空时，会先请你补充；不会编造内容凑页数。</p>
          </aside>
        </div>
        <div class="wizard-panel-foot">
          <div><p v-if="dirty" class="wizard-unsaved">有未提交修改。重新规划后，原确认失效。</p><p v-else class="wizard-small">时间、地点、姓名等事实由你确认，系统不会代为决定。</p>
            <p v-if="project" class="wizard-small">原项目保留在“我的作品”；重新规划会创建新的确认版本。</p></div>
          <button class="button primary" :disabled="locked || conflicted || !rawText.trim() || (confirmed && !dirty)" @click="wizard.generate">
            <AppIcon :name="busy === 'generate' ? 'refresh' : 'spark'" :size="18" />{{ busy === 'generate' ? '正在规划…' : confirmed && !dirty ? '资料已确认' : plan ? '保存修改并重新规划' : '生成整套大纲' }}
          </button>
        </div>
        <p v-if="busy === 'generate'" class="wizard-wait" role="status">已等待 {{ elapsed }} 秒。真实模型可能需要数分钟，请保留此页面；刷新后可重新读取服务端状态。</p>
      </details>

      <section v-if="!plan" class="wizard-recent" aria-labelledby="recent-title">
        <h2 id="recent-title">继续上次的整套创作</h2>
        <div v-if="listError" class="error-card" role="alert"><div>{{ listError }} <button class="text-button" @click="reloadKeepingInput">重新读取</button></div></div>
        <div v-else-if="recent.length" class="wizard-recent-grid">
          <RouterLink v-for="item in recent" :key="item.id" :to="`/wizard/${item.id}`" class="wizard-recent-item">
            <AppIcon name="file" /><span><strong>{{ item.plan?.title || item.rawText.slice(0, 32) }}</strong><small>{{ item.pageCount }} 页 · {{ item.status === 'confirmed' ? '已确认，可继续生成 / 恢复项目' : item.status === 'needs_input' ? '待补充资料' : '继续编辑规划' }}</small></span><AppIcon name="arrow" :size="16" />
          </RouterLink>
        </div>
        <p v-else class="wizard-small">本工作区还没有整套计划，从上方资料开始。</p>
      </section>

      <section v-if="plan?.plan && !project" class="wizard-panel" aria-labelledby="outline-title">
        <div class="wizard-section-head"><div><p class="wizard-eyebrow">02 / 核对内容</p><h2 id="outline-title">先把内容确认清楚。</h2></div><span class="wizard-chip">{{ plan.plan.pages.length }} 页 · {{ plan.analysisMode === 'real' ? '真实模型规划' : 'Mock 规则规划' }}</span></div>
        <div v-if="plan.missing.length" class="wizard-questions" role="status">
          <strong>还需要补充这些信息</strong><ul><li v-for="question in plan.questions" :key="`${question.field}:${question.question}`">{{ question.question }}</li></ul>
          <a href="#wizard-material">回到资料补充</a><span>，或修改下方大纲，再点击“保存修改并重新规划”。</span>
        </div>
        <ul v-if="plan.plan.warnings.length" class="wizard-small"><li v-for="warning in plan.plan.warnings" :key="warning">{{ warning }}</li></ul>
        <p class="wizard-small">大纲顺序即生成页序。修改标题或正文后，请重新规划并确认；封面与结尾可使用已确认的活动事实。</p>
        <p v-if="inputDirty" class="wizard-unsaved">原文、主题或页数已修改，下方为上次大纲；重新规划后更新。</p>
        <div class="wizard-outline-grid">
          <article v-for="(row, index) in outline" :key="index" class="wizard-outline-page">
            <div class="wizard-outline-head"><span>{{ String(index + 1).padStart(2, '0') }}</span><small>{{ pageKind[plan.plan.pages[index]?.kind || 'content'] }}</small></div>
            <label :for="`outline-title-${index}`">第 {{ index + 1 }} 页标题</label><input :id="`outline-title-${index}`" v-model="row.title" maxlength="80" :disabled="locked || inputDirty" />
            <label :for="`outline-body-${index}`">正文</label><textarea :id="`outline-body-${index}`" v-model="row.body" maxlength="2000" rows="4" :disabled="locked || inputDirty" />
          </article>
        </div>
        <div class="wizard-facts">
          <h3>核对原文中的关键事实</h3><p class="wizard-small">逐项勾选表示你已核对。修改资料或大纲后需重新规划和确认。</p>
          <label v-for="fact in plan.plan.facts" :key="fact.id" class="wizard-fact">
            <input v-model="checkedFacts" type="checkbox" :value="fact.id" :disabled="locked || dirty || confirmed || plan.status !== 'needs_confirmation'" />
            <span><small>{{ factLabels[fact.kind] || fact.kind }}</small><strong>{{ fact.value }}</strong></span>
          </label>
          <p v-if="!plan.plan.facts.length" class="wizard-small">没有提取到待逐项确认的事实，请仍核对全部大纲内容。</p>
          <p v-if="dirty" class="wizard-unsaved">请先保存修改并重新规划，当前版本不能确认或生成。</p>
          <div class="wizard-panel-foot">
            <p class="wizard-small">{{ confirmed ? `版本 ${plan.confirmedRevision} 已由服务端确认。` : '全部事实核对完成后才能生成页面。' }}</p>
            <button v-if="!confirmed" class="button primary" :disabled="!canConfirm || locked" @click="wizard.confirm"><AppIcon name="check" :size="18" />{{ busy === 'confirm' ? '正在确认…' : '确认本版大纲与事实' }}</button>
            <button v-else class="button primary" :disabled="locked" @click="wizard.createProject"><AppIcon name="spark" :size="18" />{{ busy === 'create-project' ? '正在创建页面…' : '生成全部页面 / 恢复项目' }}</button>
          </div>
        </div>
      </section>

      <section v-if="project" class="wizard-panel" aria-labelledby="results-title">
        <div class="wizard-section-head"><div><p class="wizard-eyebrow">03 / 预览成品</p><h2 id="results-title">{{ project.title }}</h2></div><RouterLink class="button outline compact" :to="`/projects/${project.id}`">进入多页工作区<AppIcon name="arrow" :size="15" /></RouterLink></div>
        <div class="wizard-progress" role="progressbar" :aria-valuenow="project.summary.fresh" :aria-valuemax="project.summary.total" aria-valuemin="0" aria-label="页面生成进度"><span :style="{ width: `${percent}%` }" /></div>
        <div class="wizard-results-toolbar"><p>已生成 <strong>{{ project.summary.fresh }} / {{ project.summary.total }}</strong> 页<span v-if="polling"> · 正在读取生成进度</span></p>
          <div><button class="text-button" :disabled="locked" @click="wizard.refreshProject()">刷新进度</button><button v-if="!project.summary.exportable" class="text-button" :disabled="locked || polling || dirty" @click="wizard.retry()">重试未完成页面</button></div>
        </div>
        <p v-if="project.summary.needsConfirmation" class="wizard-unsaved">有 {{ project.summary.needsConfirmation }} 页内容改动后尚未确认。请进入对应页编辑，确认后再生成。</p>
        <div class="wizard-preview-grid">
          <article v-for="page in project.pages" :key="page.id" class="wizard-preview-card">
            <div class="wizard-preview-image"><img v-if="previewUrl(page)" :src="previewUrl(page)" :alt="`${pageLabel(page)}预览`" @error="broken.push(previewKey(page))" />
              <div v-else><span v-if="page.activeJob" class="spinner" /><AppIcon v-else name="image" :size="28" /><p>{{ page.previewFresh ? '预览图片读取失败' : pageState(page) }}</p><button v-if="page.previewFresh" class="text-button" @click="broken = broken.filter(key => key !== previewKey(page))">重试加载图片</button></div>
            </div>
            <div class="wizard-preview-copy"><small>第 {{ page.position + 1 }} 页 · {{ pageState(page) }}</small><h3>{{ pageLabel(page) }}</h3><p v-if="page.lastError && !page.activeJob" class="wizard-page-error">{{ page.lastError.message }}</p>
              <div class="wizard-page-actions"><RouterLink :to="`/projects/${project.id}/pages/${page.id}`">编辑排版<AppIcon name="arrow" :size="13" /></RouterLink>
                <button v-if="!page.previewFresh && !page.activeJob && page.confirmedRevision === page.revision" class="text-button" :disabled="locked || dirty" @click="wizard.retry(page.id)">重试此页</button></div>
            </div>
          </article>
        </div>
        <div class="wizard-export"><div><h3>带走这份演示。</h3><p>图片式 PPTX 每页是一张图片，可放映；文字和图片不能在 PowerPoint/WPS 中分别编辑。修改请回网站重新生成。</p><p v-if="!project.summary.exportable" class="wizard-unsaved">全部页面都生成当前版本预览后，才能下载。</p></div>
          <div class="wizard-export-buttons"><button class="button primary" :disabled="!canExport" @click="wizard.download('pptx')"><AppIcon name="download" :size="18" />{{ busy === 'export' ? '正在下载…' : '下载 PPTX' }}</button><button class="button outline" :disabled="!canExport" @click="wizard.download('pdf')">下载 PDF</button></div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.wizard-page{max-width:1180px;margin:0 auto;padding-bottom:70px;color:var(--green,#17443b)}
.wizard-heading,.wizard-section-head,.wizard-label-row,.wizard-panel-foot,.wizard-results-toolbar{display:flex;align-items:center;justify-content:space-between;gap:20px}
.wizard-heading{margin-bottom:24px}.wizard-heading h1{font-size:clamp(26px,3vw,40px);line-height:1.3;margin:7px 0 12px;letter-spacing:-1px}.wizard-eyebrow{font-size:12px;letter-spacing:1px;color:#7c896a;margin:0 0 8px}.wizard-heading .muted{font-size:14px;line-height:1.8}
.wizard-mode{display:flex;align-items:center;gap:9px;background:#edf4ee;border:1px solid #d6e3d8;border-radius:10px;padding:12px 16px;font-size:12px;line-height:1.7;margin-bottom:22px}.wizard-mode.mock{background:#f7f4e9;border-color:#e4dcc2;color:#70633f}.wizard-mode svg{flex-shrink:0}
.wizard-steps{list-style:none;display:grid;grid-template-columns:repeat(3,1fr);padding:18px 24px;gap:16px;background:#edf1e5;border:1px solid #e0e6d7;border-radius:12px;margin:0 0 28px}.wizard-steps li{display:flex;align-items:center;gap:10px;font-size:13px;color:#8c9782}.wizard-steps li>span{border:1px solid #d3ddc9;border-radius:50%;width:30px;height:30px;display:grid;place-items:center}.wizard-steps li.current{color:#17443b;font-weight:600}.wizard-steps li.current>span,.wizard-steps li.complete>span{background:#214e40;color:white;border-color:#214e40}
.wizard-panel{border:1px solid #dfe4d8;border-radius:14px;background:#fff;margin-bottom:26px;padding:28px}.wizard-material{padding:0}.wizard-material>summary{cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:16px;padding:22px 28px;list-style:none}.wizard-material>summary::-webkit-details-marker{display:none}.wizard-material summary>span{display:flex;align-items:center;gap:15px;color:#9aa68f;font-size:13px}.wizard-material summary strong{color:#214e40;font-size:16px}.wizard-material summary small{color:#8a9682;font-size:11px}
.wizard-material-grid{display:grid;grid-template-columns:minmax(0,1fr) 250px;gap:30px;padding:0 28px 22px}.wizard-label-row{margin:0 0 12px}.wizard-label-row>label,.wizard-settings>label{font-size:13px;font-weight:600}.wizard-page textarea,.wizard-page input:not([type=checkbox]),.wizard-page select{width:100%;border:1px solid #d9e1d2;background:#fdfefa;border-radius:8px;padding:12px;color:#304b3b;font:inherit;font-size:13px;line-height:1.8;box-sizing:border-box}.wizard-page textarea{resize:vertical;min-height:100px}.wizard-page textarea:focus,.wizard-page input:focus,.wizard-page select:focus{outline:2px solid #8caa7a;outline-offset:1px}.wizard-page input:disabled,.wizard-page textarea:disabled,.wizard-page select:disabled{opacity:.65}.wizard-field-foot{font-size:10px;line-height:1.7;color:#8a9682;display:flex;justify-content:space-between;gap:18px;margin-top:8px}.wizard-field-foot>span:last-child{text-align:right;max-width:78%}.wizard-settings{padding-left:26px;border-left:1px solid #eef0e8}.wizard-settings>label{display:block;margin-bottom:9px}.wizard-settings select{padding:9px 10px}.wizard-small{font-size:12px;color:#87917e;line-height:1.8;margin:8px 0}.wizard-panel-foot{border-top:1px solid #eef0e8;padding-top:20px;margin-top:22px}.wizard-material>.wizard-panel-foot{margin:0 28px;padding-bottom:24px}.wizard-panel-foot .button{flex-shrink:0}.wizard-unsaved{font-size:12px;line-height:1.8;color:#a36532;margin:6px 0}.wizard-wait{font-size:12px;color:#6c805e;padding:0 28px 22px;margin:0}.wizard-notice{padding:13px 17px;background:#edf4ea;border:1px solid #dce7d4;border-radius:9px;font-size:13px;line-height:1.8;margin:0 0 20px}.wizard-alert{margin-bottom:18px}.wizard-alert small{display:block;margin:6px 0}.wizard-alert .text-button{display:block;margin-top:8px}
.wizard-theme-sample{aspect-ratio:16/9;margin:16px 0 5px;border-radius:7px;background:#e4eade;padding:18px;box-sizing:border-box;position:relative;overflow:hidden}.wizard-theme-sample>span{display:block;width:60%;height:9px;background:#3a5d48;margin-bottom:14px}.wizard-theme-sample>i{display:block;width:50%;height:4px;background:#9fb195;margin:7px 0}.wizard-theme-sample>i:nth-child(4){width:36%}.wizard-theme-sample>em{position:absolute;width:24%;height:40%;background:#bbcbb2;right:18px;bottom:19px}.theme-elegant{background:#f4eddf}.theme-retro{background:#e6ddc9}.theme-lively{background:#f8e6d8}.theme-asymmetric{transform:rotate(-1deg)}.theme-fresh{background:#e8f1df}
.wizard-recent{margin:28px 0}.wizard-recent h2{font-size:16px;margin-bottom:16px}.wizard-recent-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.wizard-recent-item{display:flex;align-items:center;gap:14px;background:#fff;border:1px solid #e1e6d9;border-radius:10px;padding:16px;color:inherit;text-decoration:none}.wizard-recent-item>span{flex:1;min-width:0}.wizard-recent-item strong{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px}.wizard-recent-item small{display:block;font-size:10px;color:#89937e;margin-top:7px}
.wizard-section-head{margin-bottom:20px}.wizard-section-head h2{font-size:25px;margin:3px 0 0}.wizard-chip{font-size:11px;background:#f0f4e9;border:1px solid #dfe6d6;color:#758466;padding:7px 11px;border-radius:20px}.wizard-questions{padding:17px 20px;background:#fcf4e9;border:1px solid #ead8be;border-radius:10px;font-size:13px;color:#98632c;margin-bottom:20px;line-height:1.8}.wizard-questions ul{padding-left:20px;margin:8px 0}.wizard-questions a{color:inherit;font-weight:600}
.wizard-outline-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:18px 0 28px}.wizard-outline-page{border:1px solid #e1e6db;border-radius:10px;padding:18px;background:#fcfdf9}.wizard-outline-head{display:flex;justify-content:space-between;margin-bottom:15px;color:#91a180}.wizard-outline-head>span{font-size:23px;font-weight:600}.wizard-outline-head small{font-size:11px}.wizard-outline-page>label{display:block;font-size:11px;color:#819274;margin:10px 0 6px}.wizard-outline-page textarea{background:white;font-size:12px}.wizard-facts{border-top:1px solid #e8eddf;padding-top:22px}.wizard-facts h3,.wizard-export h3{font-size:17px;margin:0 0 7px}.wizard-fact{display:flex;align-items:flex-start;gap:12px;border:1px solid #e2e8da;border-radius:8px;padding:13px 15px;margin-top:9px;cursor:pointer}.wizard-fact input{accent-color:#3a6948;margin-top:5px}.wizard-fact small{display:block;color:#869579;font-size:10px;margin-bottom:4px}.wizard-fact strong{font-size:13px;font-weight:500;overflow-wrap:anywhere}
.wizard-progress{height:7px;overflow:hidden;border-radius:8px;background:#e6ecdf}.wizard-progress>span{display:block;height:100%;background:#6c9162;transition:width .25s}.wizard-results-toolbar{margin:10px 0 20px;font-size:12px;color:#849076}.wizard-results-toolbar>div{display:flex;gap:18px}.wizard-preview-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}.wizard-preview-card{border:1px solid #dfe6d7;border-radius:10px;overflow:hidden;background:#fff}.wizard-preview-image{aspect-ratio:16/9;background:#f0f3e9;display:flex;align-items:center;justify-content:center;border-bottom:1px solid #e5eadf}.wizard-preview-image>img{width:100%;height:100%;object-fit:contain}.wizard-preview-image>div{text-align:center;color:#98a389;font-size:11px}.wizard-preview-image .spinner{display:inline-block}.wizard-preview-copy{padding:15px}.wizard-preview-copy>small{font-size:10px;color:#89977b}.wizard-preview-copy h3{font-size:14px;line-height:1.5;margin:8px 0;overflow-wrap:anywhere}.wizard-page-actions{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:14px;font-size:11px}.wizard-page-actions>a{display:flex;align-items:center;gap:5px;color:#426c43;text-decoration:none}.wizard-page-error{font-size:11px;color:#b2673b;line-height:1.6}.wizard-export{display:flex;align-items:center;justify-content:space-between;gap:28px;padding:24px;background:#f2f5ec;border:1px solid #dee6d5;border-radius:10px;margin-top:28px}.wizard-export>div:first-child{max-width:600px}.wizard-export p{font-size:12px;color:#849078;line-height:1.8;margin:8px 0 0}.wizard-export-buttons{display:flex;flex-direction:column;gap:10px;flex-shrink:0}.wizard-page .text-button{font-size:12px}.wizard-page button:disabled{cursor:not-allowed}
@media(max-width:850px){.wizard-material-grid{grid-template-columns:minmax(0,1fr) 210px;gap:20px}.wizard-settings{padding-left:18px}.wizard-preview-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.wizard-heading{align-items:flex-start}.wizard-heading>.button{font-size:11px}.wizard-heading h1{font-size:29px}}
@media(max-width:600px){.wizard-page{padding-bottom:35px}.wizard-heading{flex-direction:column;gap:10px}.wizard-heading h1{font-size:25px;letter-spacing:0}.wizard-steps{padding:14px 10px;gap:8px}.wizard-steps li{font-size:10px;gap:6px}.wizard-steps li>span{width:23px;height:23px;flex-shrink:0}.wizard-panel{padding:18px}.wizard-material{padding:0}.wizard-material>summary{padding:18px}.wizard-material-grid{grid-template-columns:1fr;padding:0 18px 18px}.wizard-settings{padding-left:0;border-left:0;border-top:1px solid #e8ecdf;padding-top:15px}.wizard-theme-sample{max-width:230px}.wizard-material>.wizard-panel-foot{margin:0 18px}.wizard-panel-foot,.wizard-export{flex-direction:column;align-items:stretch;gap:12px}.wizard-outline-grid,.wizard-preview-grid,.wizard-recent-grid{grid-template-columns:1fr}.wizard-section-head{align-items:flex-start;flex-wrap:wrap}.wizard-section-head h2{font-size:21px}.wizard-chip{font-size:10px}.wizard-field-foot{flex-direction:column;gap:4px}.wizard-field-foot>span:last-child{text-align:left;max-width:none}.wizard-results-toolbar{flex-wrap:wrap;gap:0}.wizard-export-buttons{flex-direction:row}.wizard-export-buttons>.button{flex:1;font-size:12px}.wizard-mode{font-size:11px}}
</style>
