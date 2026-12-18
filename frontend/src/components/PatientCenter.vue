<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Search, Plus, ArrowLeft, Printer } from '@element-plus/icons-vue'
import AnalysisReport from './AnalysisReport.vue'
import ConciseReport from './ConciseReport.vue'
import ReportOverview from './ReportOverview.vue'

const props = defineProps<{ focusId: string; userId: number }>()
defineEmits<{ follow: [id:string, form:any], start: [] }>()
const rows = ref<any[]>([])
const query = ref('')
const active = ref<any>(null)
const visits = ref<any[]>([])
const index = ref(0)
const busy = ref(false)
const error = ref('')
const mode = ref('对比')
const current = computed(() => visits.value[index.value])
const previous = computed(() => visits.value[index.value+1])
const filtered = computed(() => rows.value.filter(x => (x.name + ' ' + x.patient).toLowerCase().includes(query.value.trim().toLowerCase())))
const metrics = [
  ['current_ldl','LDL-C','mmol/L'],['egfr','eGFR','ml/min/1.73m²'],['lvef','LVEF','%'],['hba1c','HbA1c','%'],
  ['c_current_sbp','收缩压','mmHg'],['heart_rate','心率','次/分'],['hb','血红蛋白','g/L'],['potassium','血钾','mmol/L']
]
function stamp(s:string) { return new Date(s).toLocaleString('zh-CN',{hour12:false}) }
function printPage() { window.print() }
async function read(path:string) {
  const res = await fetch('/api/patients'+path,{cache:'no-store', headers:{'X-PCI-User':String(props.userId)}})
  if (!res.ok) throw new Error(res.status===401 ? '登录已过期，请重新登录' : '读取档案失败，请重试')
  return res.json()
}
async function open(row:any) {
  busy.value=true
  error.value=''
  try {
    visits.value=await read('/'+row.patient)
    active.value=row
    index.value=0
    mode.value='对比'
    window.scrollTo(0,0)
  } catch(e:any) { error.value=e.message }
  finally { busy.value=false }
}
async function load(){
  busy.value=true
  error.value=''
  try {
    rows.value=await read('')
    const target=rows.value.find(x=>x.patient===props.focusId)
    if(target) await open(target)
  } catch(e:any){ error.value=e.message }
  finally {busy.value=false}
}
onMounted(load)

function numeric(v:any) {
  return v!==null && v!==undefined && v!=='' && Number.isFinite(Number(v)) ? Number(v) : null
}
const charts = computed(()=>metrics.map(([key,label,unit])=>{
  const values=visits.value.slice(index.value,index.value+8).reverse().map(v=>numeric(v.form[key]))
  const valid=values.filter(v=>v!==null) as number[]
  const lo=Math.min(...valid), hi=Math.max(...valid)
  const dots=values.map((v,i)=>v===null ? null : {
    x:6+i*208/Math.max(values.length-1,1), y:hi===lo?26:46-40*(v-lo)/(hi-lo), v,
    date:stamp(visits.value[index.value+values.length-1-i].created)
  })
  const now=values[values.length-1], last=values[values.length-2]
  const delta=now!=null && last!=null ? Number((now-last).toFixed(3)) : null
  return {key,label,unit,dots,now,last,delta,show:valid.length>0}
}).filter(x=>x.show))
function dose(m:any) { return m.now==null || m.now==='' ? '剂量未录' : m.now+' mg · '+(m.nowFrequency || '频次未录') }
const drugs = computed(()=>{
  const names = new Set<string>()
  const lists=[previous.value,current.value].map(v=>{
    const map=new Map<string,string[]>()
    for(const m of v?.medications || []){
      const name=m.name.trim()
      names.add(name)
      map.set(name,[...(map.get(name)||[]),dose(m)])
    }
    return map
  })
  return [...names].map(name=>{
    const [before,after]=lists.map(m=>m.get(name)?.sort().join(' / '))
    return {name,before,after,status:!previous.value?'首条记录':!before?'本次新增记录':!after?'本次未记录':before===after?'相同':'记录变化'}
  })
})
</script>
<template>
  <section class="registry" v-loading="busy">
    <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button text @click="load">重新加载</el-button></el-alert>
    <template v-if="!active">
      <header class="row"><div><h1>患者中心</h1><p>我的档案 · {{ rows.length }} 位患者，{{ rows.reduce((n,r)=>n+r.total,0) }} 次归档评估</p></div>
        <el-button type="primary" :icon="Plus" @click="$emit('start')">新建评估</el-button>
      </header>
      <div class="paper">
        <div class="row"><el-input v-model="query" :prefix-icon="Search" clearable placeholder="搜索姓名或档案编号" style="max-width:330px"/><small>按最近归档时间排序</small></div>
        <el-empty v-if="!busy && !filtered.length && !error" :description="rows.length?'未找到匹配的档案':'暂无档案。在提交核对页勾选归档，生成首份报告。'"/>
        <button class="patient" v-for="r in filtered" :key="r.patient" @click="open(r)">
          <span class="avatar">{{r.name?.slice(0,1)||'匿'}}</span>
          <div><b>{{r.name||'匿名患者'}}</b>　{{r.sex}} · {{r.age}} 岁<small>#{{r.patient.slice(0,8)}}</small></div>
          <div><small>PCI 日期</small>{{r.surgery}}</div>
          <div class="diagnosis"><small>出院诊断</small>{{r.diagnosis || '未记录'}}</div>
          <div><small>最近归档 · {{r.total}} 次</small>{{stamp(r.created)}}</div>
          <div><small>综合风险</small><span class="risk" :data-risk="r.risk_level || ({红:'red',橙:'orange',绿:'green'} as Record<string,string>)[r.risk?.[0]]">{{r.risk}}</span></div><b>查看 ›</b>
        </button>
      </div>
    </template>
    <template v-else>
      <header class="row tools">
        <div><el-button link :icon="ArrowLeft" @click="active=null;visits=[]">患者中心</el-button>
        <h1>{{active.name||'匿名患者'}} <small>#{{active.patient.slice(0,8)}} · {{active.sex}}</small></h1></div>
        <a :href="'/portal/manage#'+active.patient" target="_blank" rel="noopener" style="color:#00796f;font-weight:600;padding:9px 14px;background:#e2f6f0;border-radius:9px">患者用药与复诊</a>
        <el-button type="primary" :icon="Plus" @click="$emit('follow',active.patient,visits[0].form)">基于最近记录随访</el-button>
      </header>
      <div class="split">
        <aside class="paper tools"><b>随访时间轴</b>
          <button v-for="(v,i) in visits" :key="v.created" :aria-pressed="index===i" @click="index=i">
            第 {{visits.length-i}} 次 · {{v.report.summary.risk_label}}<small>{{stamp(v.created)}}</small>
          </button>
        </aside>
        <main>
          <div class="row tools">
            <el-radio-group v-model="mode"><el-radio-button v-for="x in ['对比','精简报告','详细报告']" :key="x" :value="x">{{x}}</el-radio-button></el-radio-group>
            <el-button v-if="mode!=='对比'" :icon="Printer" @click="printPage">打印</el-button>
          </div>
          <ReportOverview :report="current.report"/>
          <template v-if="mode==='对比'">
            <div class="paper">
              <h3>指标趋势</h3>
              <p>截至所选记录，按归档顺序展示最近 8 次。各图独立刻度，缺测处断开。</p>
              <div class="charts">
                <div v-for="m in charts" :key="m.key" class="metric">
                  <b>{{m.label}}</b> <small>{{m.unit}}</small>
                  <strong>{{m.now??'—'}}</strong>
                  <svg viewBox="0 0 220 52" role="img" :aria-label="m.label+'按归档顺序变化'">
                    <template v-for="(d,i) in m.dots" :key="i">
                      <line v-if="d && m.dots[i-1]" :x1="m.dots[i-1]?.x" :y1="m.dots[i-1]?.y" :x2="d.x" :y2="d.y" stroke="#00877a" stroke-width="2"/>
                      <circle v-if="d" :cx="d.x" :cy="d.y" r="3.5" fill="#00877a"><title>{{d.date}} · {{d.v}}</title></circle>
                    </template>
                  </svg>
                  <small>上次 {{m.last??'—'}}　变化 {{m.delta==null?'—':(m.delta>0?'+':'')+m.delta}}</small>
                </div>
              </div>
              <p v-if="!charts.length">尚未录入可绘制的指标。</p>
            </div>
            <div class="paper"><h3>用药记录对比</h3>
              <p>{{previous?'上次归档于 '+stamp(previous.created):'这是首条记录，暂无上次数据。'}} 未记录不代表停药。</p>
              <table><thead><tr><th>药物</th><th>上次</th><th>本次</th><th>记录状态</th></tr></thead>
              <tbody><tr v-for="d in drugs" :key="d.name"><td>{{d.name}}</td><td>{{d.before||'—'}}</td><td>{{d.after||'—'}}</td><td>{{d.status}}</td></tr></tbody></table>
              <p v-if="!drugs.length">暂无用药记录。</p>
            </div>
          </template>
          <div v-else class="paper result-panel" :key="current.created">
            <p>历史归档 · {{stamp(current.created)}} · #{{active.patient.slice(0,8)}}</p>
            <ConciseReport v-if="mode==='精简报告'" :report="current.report" :patient="current.form" :created="current.created" :visit-id="current.visit_id"/>
            <AnalysisReport v-else :report="current.report"/>
          </div>
        </main>
      </div>
    </template>
  </section>
</template>
<style scoped>
.registry{min-height:300px;color:var(--text);font-size:14px}
h1,h3,p{margin:6px 0}
h1{font-size:24px;overflow-wrap:anywhere}
small,p{color:var(--text-3);font-size:13px;line-height:1.7;font-weight:400}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:18px}
.paper{background:white;border:1px solid var(--border);border-radius:16px;padding:22px;margin-bottom:16px}
button.patient,aside button{font:inherit;cursor:pointer;text-align:left;width:100%;border:none;background:white;color:inherit;padding:18px 8px}
button.patient{display:grid;grid-template-columns:42px 1.25fr 1fr 1.4fr 1.4fr 1.3fr auto;align-items:center;gap:12px;border-top:1px solid var(--border);overflow-wrap:anywhere}
.risk{display:inline-block;padding:4px 9px;border-radius:10px;font-size:13px;font-weight:600;line-height:1.5;background:#edf1f5;color:#384858}
.risk[data-risk="orange"]{background:linear-gradient(115deg,#ffb44e,#ff922b);color:#482000}
.risk[data-risk="red"]{background:#bd2535;color:white}
.risk[data-risk="green"]{background:#147849;color:white}
.patient small,aside small{display:block}
.avatar{border-radius:50%;background:#ddf4ef;color:#00796f;font-weight:bold;padding:12px;text-align:center}
.split{display:grid;grid-template-columns:226px minmax(0,1fr);gap:20px;align-items:start}
aside.paper{padding:16px;max-height:72vh;overflow:auto}
aside button{border-left:3px solid var(--border);padding:14px;margin-top:10px}
aside button[aria-pressed=true],aside button:hover,.patient:hover{background:#edf9f6;color:var(--primary);border-color:var(--primary)}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:14px;margin-top:16px}
.metric{padding:14px;background:#f5f9fa;border-radius:12px}
.metric strong{font-size:24px;display:block;margin:6px 0}
.metric svg{display:block;width:100%;height:62px;margin-bottom:8px}
table{width:100%;text-align:left;border-collapse:collapse;table-layout:fixed;overflow-wrap:anywhere}
td,th{padding:12px 5px;border-bottom:1px solid var(--border)}
@media(max-width:840px){.split{display:block}aside.paper{display:flex;align-items:center;gap:8px;white-space:nowrap}aside button{margin:0}.paper{padding:14px}button.patient{grid-template-columns:42px 1fr minmax(0,auto);padding-inline:0;gap:10px}.patient .diagnosis{grid-column:2/-1}.patient .diagnosis+div{grid-column:1/3}.patient>b{display:none}table{font-size:12px}}
@media print{.tools{display:none!important}.split{display:block}.paper{border:none;padding:0}}
</style>
