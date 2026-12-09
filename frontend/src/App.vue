<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { useServiceStore } from './stores/service'
import AppIcon from './components/AppIcon.vue'
const service = useServiceStore()
const route = useRoute()
const moreMenu = ref<HTMLDetailsElement | null>(null)
function closeMore() { if (moreMenu.value) moreMenu.value.open = false }
onMounted(() => { void service.connect() })
</script>
<template>
  <div class="app-shell">
    <header class="site-header">
      <RouterLink to="/" class="brand" aria-label="一键成艺首页"><span class="brand-mark"><AppIcon name="spark" :size="23" /></span><span>一键成艺<small>文字与版式，恰好相遇</small></span></RouterLink>
      <nav aria-label="主要导航"><RouterLink to="/" exact-active-class="active">首页</RouterLink><RouterLink to="/create" active-class="active">单页创作</RouterLink><RouterLink to="/wizard" active-class="active" :class="{ active: route.name === 'WizardDetail' }">多页演示</RouterLink><RouterLink to="/history" active-class="active">我的作品</RouterLink><RouterLink to="/community" active-class="active">模板社区</RouterLink></nav>
      <details ref="moreMenu" class="header-more" @keydown.esc="closeMore">
        <summary>更多<span aria-hidden="true">⌄</span></summary>
        <div class="header-more-links" role="navigation" aria-label="更多功能">
          <RouterLink to="/materials" active-class="active" @click="closeMore">素材库</RouterLink>
          <RouterLink to="/templates-workbench" active-class="active" @click="closeMore">模板工作台</RouterLink>
          <RouterLink to="/notifications" active-class="active" @click="closeMore">消息</RouterLink>
          <RouterLink to="/account" active-class="active" @click="closeMore">账号</RouterLink>
        </div>
      </details>
      <div class="header-status"><span :class="['status-dot', { offline: !service.health || service.error }]" /><span>{{ service.error ? '服务连接异常' : service.health ? (service.health.mode === 'mock' ? 'Mock 演示模式' : '真实模型已配置') : '正在连接服务' }}</span></div>
    </header>
    <div v-if="service.error" class="connection-banner" role="alert"><AppIcon name="warning" />{{ service.error }}<button class="text-button" @click="service.connect">重新连接</button></div>
    <main><RouterView /></main>
    <footer class="site-footer"><span>一键成艺 · G15 拼好队</span><span>用清晰的内容，完成一份好设计。</span><span>{{ service.health?.mode === 'real' ? '真实模型已配置 · 结果模式以作品记录为准' : '文字 Mock 演示 · 排版与导出由服务端执行' }}</span></footer>
  </div>
</template>
<style scoped>
.site-header nav { flex: 1; justify-content: center; gap: clamp(16px, 2.3vw, 32px); }
.header-more { position: relative; color: #788276; font-size: 14px; white-space: nowrap; }
.header-more summary { display: flex; align-items: center; gap: 8px; padding: 12px 0; cursor: pointer; list-style: none; }
.header-more summary::-webkit-details-marker { display: none; }
.header-more[open] summary { color: var(--green); }
.header-more-links { position: absolute; z-index: 30; top: calc(100% + 10px); right: 0; min-width: 164px; display: grid; padding: 7px; border: 1px solid var(--line); border-radius: 10px; background: #fff; box-shadow: 0 12px 32px #173f3120; }
.header-more-links a { padding: 11px 13px; border-radius: 6px; }
.header-more-links a:hover, .header-more-links a.active { color: var(--green); background: #f0f4eb; }
@media (max-width: 1100px) { .site-header .header-status { display: none; } }
@media (max-width: 900px) { .site-header nav { flex: 0 0 100%; justify-content: flex-start; } .header-more { margin-left: auto; } }
</style>
