<script setup lang="ts">
defineProps<{ report: any }>()
const items = [['critical','危急值'],['attention','关注异常'],['medication','用药问题'],['behavior','症状与依从性']]
</script>
<template>
  <div class="overview" v-if="report?.summary?.counts">
    <div :data-risk="report.summary.risk_level"><small>综合风险</small><strong>{{ report.summary.risk_label }}</strong></div>
    <div v-for="[key,label] in items" :key="key" :class="{ flagged: report.summary.counts[key] > 0 }">
      <small>{{ label }}</small><strong>{{ report.summary.counts[key] ?? '—' }} <span>项</span></strong>
    </div>
  </div>
</template>
<style scoped>
.overview{display:grid;grid-template-columns:1.35fr repeat(4,1fr);margin-bottom:20px;border:1px solid var(--border);border-radius:14px;overflow:hidden;background:white}
.overview div{padding:16px;border-right:1px solid var(--border)}
.overview div:first-child{background:#475569;color:white}
.overview div[data-risk="orange"]{background:linear-gradient(115deg,#ffb44e,#ff922b);color:#482000}
.overview div[data-risk="red"]{background:#bd2535}
.overview div[data-risk="green"]{background:#147849}
.overview strong{display:block;margin-top:7px;font-size:21px}
.flagged strong{color:#b14829}
.overview span{font-size:12px;font-weight:400}
@media(max-width:720px){.overview{grid-template-columns:1fr 1fr}.overview div:first-child{grid-column:1/-1}.overview div{padding:10px}}
@media print{.overview{display:none}}
</style>
