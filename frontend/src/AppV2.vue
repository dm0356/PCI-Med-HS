<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Document,
  RefreshLeft,
  FirstAidKit,
  Camera,
  Printer,
  Download,
} from '@element-plus/icons-vue'
import ChatView from './ChatView.vue'
import OcrDialog from './components/OcrDialog.vue'
import AnalysisReport from './components/AnalysisReport.vue'

interface CriticalValue { id: string; name: string; action: string }
interface Redline { id: string; name: string; action: string }
interface Advice { id: string; level: string; source: string; action: string }
interface AnalyzeResult {
  tags: Record<string, boolean>
  critical?: CriticalValue[]
  redlines: Redline[]
  advices: Advice[]
  disclaimer?: string
  report?: any
}

type ExamKind = 'number' | 'status' | 'bool' | 'text'
interface ExamField {
  key: string
  label: string
  kind: ExamKind
  options?: string[]
  unit?: string
  placeholder?: string
  default?: any
}
interface ExamCard { key: string; name: string; hint?: string; fields: ExamField[] }

interface ComorbField {
  key: string
  label: string
  kind: 'select' | 'number' | 'text'
  options?: string[]
  unit?: string
  placeholder?: string
}
interface ComorbItem { key: string; label: string; hint?: string; sub?: ComorbField[] }

interface Drug { key: string; name: string; std?: string; stdValue?: number }
interface MedCategory { key: string; label: string; note?: string; drugs: Drug[] }

const DIAGNOSES = [
  { label: '急性 ST 段抬高型心肌梗死', scenario: 'ACS' },
  { label: '急性非 ST 段抬高型心肌梗死', scenario: 'ACS' },
  { label: '不稳定型心绞痛', scenario: 'ACS' },
  { label: '稳定型心绞痛', scenario: 'CCS' },
  { label: '缺血性心肌病', scenario: 'CCS' },
]
const VESSELS = [
  { key: 'left_main', label: '左主干', backend: '左主干' },
  { key: 'lad', label: '左前降支', backend: '前降支' },
  { key: 'lcx', label: '回旋支', backend: '回旋支' },
  { key: 'rca', label: '右冠', backend: '右冠' },
]
const VESSEL_NUM: Record<string, number> = { 单支: 1, 双支: 2, 三支: 3 }

const COMORB: ComorbItem[] = [
  {
    key: 'hypertension', label: '高血压',
    hint: '规范服药下血压仍 ≥140/90 时请如实选择',
    sub: [
      { key: 'hypertension_grade', label: '分级', kind: 'select', options: ['1级', '2级', '3级', '单纯收缩期高血压'] },
      { key: 'bp_high', label: '规范服药下血压仍 ≥140/90', kind: 'select', options: ['否', '是'] },
    ],
  },
  { key: 'af', label: '心房颤动', hint: '用于抗凝与出血风险权衡' },
  {
    key: 'hf', label: '心力衰竭',
    sub: [{ key: 'hf_type', label: '分型', kind: 'select', options: ['HFrEF', 'HFmrEF', 'HFpEF'] }],
  },
  {
    key: 'diabetes', label: '糖尿病',
    sub: [
      { key: 'dm_fpg', label: '空腹血糖', kind: 'number', unit: 'mmol/L' },
      { key: 'dm_hba1c', label: '糖化血红蛋白', kind: 'number', unit: '%' },
    ],
  },
  {
    key: 'dyslipidemia', label: '高脂血症',
    sub: [{
      key: 'lipid_goal', label: '当前降脂方案达标情况', kind: 'select',
      options: ['达标', '未治疗', '他汀治疗未达标', '他汀+依折麦布仍未达标', '他汀不耐受'],
    }],
  },
  { key: 'copd', label: 'COPD', hint: '哮喘与 COPD 均影响 β 受体阻滞剂选择' },
  { key: 'asthma', label: '哮喘', hint: '勾选任一项归入「气道疾病」' },
  {
    key: 'liver', label: '肝功能异常',
    sub: [
      { key: 'liver_degree', label: '程度', kind: 'select', options: ['轻度', '重度'] },
      { key: 'liver_items', label: '异常项', kind: 'text', placeholder: '如 ALT / AST / 胆红素' },
    ],
  },
  {
    key: 'ckd', label: '慢性肾病', hint: '影响抗凝药与二甲双胍用量',
    sub: [
      { key: 'ckd_stage', label: '分期', kind: 'select', options: ['1期', '2期', '3a期', '3b期', '4期', '5期'] },
      { key: 'ckd_crcl', label: '肌酐清除率', kind: 'number', unit: 'ml/min' },
    ],
  },
  { key: 'prior_mi', label: '既往心肌梗死', sub: [{ key: 'prior_mi_year', label: '时间（年份）', kind: 'number', placeholder: '如 2021' }] },
  { key: 'prior_stroke', label: '既往脑梗死 / TIA', sub: [{ key: 'prior_stroke_year', label: '时间（年份）', kind: 'number', placeholder: '如 2021' }] },
  { key: 'ulcer', label: '消化道溃疡 / 出血史', hint: '影响抗血小板方案与 PPI 使用' },
  { key: 'gout', label: '痛风史' },
  { key: 'ich', label: '颅内出血史' },
]

const EXAM_CARDS: ExamCard[] = [
  {
    key: 'cbc', name: '血常规', hint: '填具体数值；异常项按本实验室参考范围判断',
    fields: [
      { key: 'hb', label: '血红蛋白', kind: 'number', unit: 'g/L', placeholder: '数值' },
      { key: 'hb_prev', label: '24 小时前血红蛋白', kind: 'number', unit: 'g/L', placeholder: '选填' },
      { key: 'hb_low', label: '血红蛋白降低', kind: 'bool', default: false },
      { key: 'plt', label: '血小板', kind: 'number', unit: '×10^9/L', placeholder: '数值' },
      { key: 'plt_status', label: '血小板状态', kind: 'status', options: ['正常', '降低'], default: '正常' },
      { key: 'plt_drop_over_50pct', label: '血小板较基线下降 >50%', kind: 'bool', default: false },
    ],
  },
  {
    key: 'urine', name: '尿常规', hint: '按本实验室参考范围判断',
    fields: [
      { key: 'urine_protein', label: '蛋白阳性', kind: 'bool', default: false },
      { key: 'brown_urine', label: '潜血 / 褐色尿', kind: 'bool', default: false },
    ],
  },
  {
    key: 'liver', name: '肝功能', hint: '按本实验室参考范围判断',
    fields: [
      { key: 'alt', label: '丙氨酸氨基转移酶（ALT）', kind: 'number', unit: 'U/L', placeholder: '数值' },
      { key: 'ast', label: '天门冬氨酸氨基转移酶（AST）', kind: 'number', unit: 'U/L', placeholder: '数值' },
      { key: 'alt_ast_status', label: '肝酶状态', kind: 'status', options: ['正常', '轻度升高', '中度升高', '重度升高'], default: '正常' },
      { key: 'jaundice', label: '皮肤巩膜黄染', kind: 'bool', default: false },
    ],
  },
  {
    key: 'renal', name: '肾功能', hint: '填具体数值',
    fields: [
      { key: 'scr', label: '血肌酐（Scr）', kind: 'number', unit: 'μmol/L', placeholder: '数值' },
      { key: 'egfr', label: '估算肾小球滤过率（eGFR）', kind: 'number', unit: 'ml/min/1.73m²', placeholder: '数值' },
      { key: 'crcl', label: '肌酐清除率（CrCl）', kind: 'number', unit: 'ml/min', placeholder: '数值' },
    ],
  },
  {
    key: 'coag', name: '凝血功能', hint: '按本实验室参考范围判断',
    fields: [{ key: 'coag_abnormal', label: '凝血功能异常', kind: 'bool', default: false }],
  },
  {
    key: 'enzyme', name: '心肌酶谱', hint: '填具体数值；按本实验室参考范围判断',
    fields: [
      { key: 'ck', label: '肌酸激酶（CK）', kind: 'number', unit: 'U/L', placeholder: '数值' },
      { key: 'ck_status', label: 'CK 状态', kind: 'status', options: ['正常', '中度升高', '重度升高'], default: '正常' },
    ],
  },
  {
    key: 'troponin', name: '肌钙蛋白', hint: '填具体数值；按本实验室参考范围判断',
    fields: [
      { key: 'troponin_value', label: '肌钙蛋白（cTnI / cTnT）', kind: 'number', unit: 'ng/mL', placeholder: '数值' },
      { key: 'troponin_elevated', label: '肌钙蛋白升高', kind: 'bool', default: false },
    ],
  },
  {
    key: 'potassium', name: '电解质', hint: '填具体数值；按本实验室参考范围判断',
    fields: [
      { key: 'potassium', label: '血钾（K⁺）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'potassium_status', label: '血钾状态', kind: 'status', options: ['正常', '高', '低'], default: '正常' },
    ],
  },
  {
    key: 'lipid', name: '血脂', hint: '分别填写基线与本次 LDL-C，用于降幅和达标评估',
    fields: [
      { key: 'ldl', label: '基线低密度脂蛋白胆固醇（LDL-C）', kind: 'number', unit: 'mmol/L', placeholder: '基线值' },
      { key: 'current_ldl', label: '本次低密度脂蛋白胆固醇（LDL-C）', kind: 'number', unit: 'mmol/L', placeholder: '本次值' },
      { key: 'tc', label: '总胆固醇（TC）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'tg', label: '甘油三酯（TG）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'hdl', label: '高密度脂蛋白胆固醇（HDL-C）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'lipid_abnormal', label: '异常项', kind: 'text', placeholder: '如 TC、TG 升高' },
    ],
  },
  {
    key: 'glucose', name: '空腹血糖和糖化', hint: '填具体数值；按本实验室参考范围判断',
    fields: [
      { key: 'fpg', label: '空腹血糖（FPG）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'fbg_status', label: '空腹血糖状态', kind: 'status', options: ['正常', '高', '低'], default: '正常' },
      { key: 'hba1c', label: '糖化血红蛋白（HbA1c）', kind: 'number', unit: '%', placeholder: '数值' },
    ],
  },
  {
    key: 'bnp', name: '心功能 · BNP', hint: '本次新增；与超声心动图 EF 互为心功能证据',
    fields: [
      { key: 'bnp', label: 'B 型利钠肽（BNP / NT-proBNP）', kind: 'number', unit: 'pg/mL', placeholder: '数值' },
      { key: 'bnp_state', label: 'BNP 状态', kind: 'status', options: ['正常', '升高'], default: '正常' },
    ],
  },
  {
    key: 'ecg', name: '十二导联心电图', hint: '窦性心律单选；心率 / QTc 填数值',
    fields: [
      { key: 'st_t', label: 'ST-T 改变', kind: 'bool', default: false },
      { key: 'arrhythmia', label: '心律失常', kind: 'bool', default: false },
      { key: 'hr_abnormal', label: '心率异常', kind: 'bool', default: false },
      { key: 'qtc_prolonged', label: 'QTc 延长', kind: 'bool', default: false },
      { key: 'sinus_rhythm', label: '窦性心律', kind: 'bool', default: false },
      { key: 'heart_rate', label: '心率', kind: 'number', unit: '次/分', placeholder: '数值' },
      { key: 'qtc', label: '校正 QT 间期（QTc）', kind: 'number', unit: 'ms', placeholder: '数值' },
      { key: 'qtc_baseline', label: '基线 QTc（既往）', kind: 'number', unit: 'ms', placeholder: '选填' },
    ],
  },
  {
    key: 'echo', name: '超声心动图', hint: 'EF 填数值；室壁瘤 / 室壁运动障碍为开关',
    fields: [
      { key: 'lvef', label: '射血分数（EF）', kind: 'number', unit: '%', placeholder: '数值' },
      { key: 'wall_aneurysm', label: '室壁瘤', kind: 'bool', default: false },
      { key: 'wall_motion', label: '室壁运动障碍', kind: 'bool', default: false },
      { key: 'echo_other', label: '其他显著异常', kind: 'text', placeholder: '选填' },
    ],
  },
  {
    key: 'critical', name: '危急值补充数值', hint: '全部选填；仅用于危急值阈值判定，已填过的值无需重复',
    fields: [
      { key: 'sodium', label: '血钠（Na⁺）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'inr', label: '国际标准化比值（INR）', kind: 'number', unit: '', placeholder: '数值' },
      { key: 'fibrinogen', label: '纤维蛋白原', kind: 'number', unit: 'g/L', placeholder: '数值' },
      { key: 'hs_ctnt', label: '高敏肌钙蛋白 T（hs-cTnT）', kind: 'number', unit: 'ng/mL', placeholder: '数值' },
      { key: 'co2cp', label: '二氧化碳结合率（CO₂CP）', kind: 'number', unit: 'mmol/L', placeholder: '数值' },
      { key: 'baseline_scr', label: '基线肌酐（48–72h 前）', kind: 'number', unit: 'μmol/L', placeholder: '数值' },
      { key: 'calcium', label: '校正钙', kind: 'number', unit: 'mmol/L', placeholder: '选填' },
    ],
  },
]

const MED_CATEGORIES: MedCategory[] = [
  {
    key: 'antiplatelet', label: '抗血小板药物', note: '出院时 vs 现在分别记录；空白表示未使用',
    drugs: [
      { key: 'aspirin', name: '阿司匹林', std: '100 mg qd', stdValue: 100 },
      { key: 'indobufen', name: '吲哚布芬', std: '100 mg bid', stdValue: 100 },
      { key: 'clopidogrel', name: '氯吡格雷', std: '75 mg qd', stdValue: 75 },
      { key: 'ticagrelor', name: '替格瑞洛', std: '90 mg bid', stdValue: 90 },
    ],
  },
  {
    key: 'anticoagulant', label: '口服抗凝药', note: '合并房颤时此项为条件必填',
    drugs: [
      { key: 'rivaroxaban', name: '利伐沙班' },
      { key: 'warfarin', name: '华法林' },
    ],
  },
  {
    key: 'beta', label: 'β 受体阻滞剂',
    drugs: [
      { key: 'metoprolol', name: '美托洛尔' },
      { key: 'bisoprolol', name: '比索洛尔' },
      { key: 'carvedilol', name: '卡维地洛' },
    ],
  },
  {
    key: 'raas', label: '肾素-血管紧张素系统抑制剂（ARNI / ACEI / ARB）',
    note: '沙库巴曲缬沙坦 / 普利类 / 沙坦类',
    drugs: [
      { key: 'sacubitril_valsartan', name: '沙库巴曲缬沙坦' },
      { key: 'perindopril', name: '培哚普利' },
      { key: 'enalapril', name: '依那普利' },
      { key: 'benazepril', name: '贝那普利' },
      { key: 'fosinopril', name: '福辛普利' },
      { key: 'valsartan', name: '缬沙坦' },
      { key: 'losartan', name: '氯沙坦' },
      { key: 'irbesartan', name: '厄贝沙坦' },
      { key: 'telmisartan', name: '替米沙坦' },
      { key: 'candesartan', name: '坎地沙坦' },
    ],
  },
  {
    key: 'lipid', label: '降脂药物',
    drugs: [
      { key: 'atorvastatin', name: '阿托伐他汀' },
      { key: 'rosuvastatin', name: '瑞舒伐他汀' },
      { key: 'ezetimibe', name: '依折麦布' },
      { key: 'fenofibrate', name: '非诺贝特' },
      { key: 'evolocumab', name: '依洛尤单抗' },
      { key: 'tafolecimab', name: '托莱西单抗' },
      { key: 'inclisiran', name: '英克司兰' },
      { key: 'lipid_other', name: '其他' },
    ],
  },
  {
    key: 'glucose', label: '降糖药物',
    drugs: [
      { key: 'metformin', name: '二甲双胍' },
      { key: 'acarbose', name: '阿卡波糖' },
      { key: 'dapagliflozin', name: '达格列净' },
      { key: 'empagliflozin', name: '恩格列净' },
      { key: 'glimepiride', name: '格列美脲' },
      { key: 'sitagliptin', name: '西格列汀' },
      { key: 'alogliptin', name: '阿格列汀' },
      { key: 'insulin_glargine', name: '甘精胰岛素' },
      { key: 'insulin_aspart', name: '门冬胰岛素' },
      { key: 'insulin_degludec', name: '德谷胰岛素' },
      { key: 'semaglutide', name: '司美格鲁肽' },
      { key: 'glucose_other', name: '其他' },
    ],
  },
  {
    key: 'diuretic', label: '利尿剂',
    drugs: [
      { key: 'furosemide', name: '呋塞米' },
      { key: 'spironolactone', name: '螺内酯' },
    ],
  },
  {
    key: 'ppi', label: '质子泵抑制剂（PPI，护胃）',
    drugs: [
      { key: 'rabeprazole', name: '雷贝拉唑' },
      { key: 'pantoprazole', name: '泮托拉唑' },
      { key: 'omeprazole', name: '奥美拉唑' },
    ],
  },
  {
    key: 'ccb', label: '钙通道阻滞剂（CCB）',
    drugs: [
      { key: 'amlodipine', name: '氨氯地平' },
      { key: 'nifedipine', name: '硝苯地平' },
      { key: 'levamlodipine', name: '左氨氯地平' },
      { key: 'felodipine', name: '非洛地平' },
      { key: 'diltiazem', name: '地尔硫䓬' },
    ],
  },
  {
    key: 'other', label: '其他药物', note: '中成药集中在尾部，便于快速定位',
    drugs: [
      { key: 'isosorbide', name: '单硝酸异山梨酯' },
      { key: 'irbesartan_hctz', name: '厄贝沙坦氢氯噻嗪' },
      { key: 'nicorandil', name: '尼可地尔' },
      { key: 'ivabradine', name: '伊伐布雷定' },
      { key: 'vericiguat', name: '维立西呱' },
      { key: 'tolvaptan', name: '托伐普坦' },
      { key: 'colchicine', name: '秋水仙碱' },
      { key: 'mosapride', name: '莫沙必利' },
      { key: 'potassium_magnesium', name: '门冬氨酸钾镁' },
      { key: 'hydrotalcite', name: '铝镁加' },
      { key: 'xuezhikang', name: '血脂康胶囊' },
      { key: 'danshen', name: '复方丹参滴丸' },
      { key: 'shensong', name: '参松养心胶囊' },
      { key: 'xinsuning', name: '心速宁胶囊' },
      { key: 'qili', name: '芪苈强心胶囊' },
      { key: 'nuodikang', name: '诺迪康颗粒' },
      { key: 'niaoduqing', name: '尿毒清颗粒' },
      { key: 'bailing', name: '百令胶囊' },
      { key: 'polyene', name: '多烯磷脂酰胆碱片' },
      { key: 'levothyroxine', name: '左甲状腺素钠' },
      { key: 'other_name', name: '其他（填药名）' },
    ],
  },
]

const DRUG_BY_KEY: Record<string, Drug> = {}
for (const cat of MED_CATEGORIES) for (const drug of cat.drugs) DRUG_BY_KEY[drug.key] = drug

const SPECIAL = [
  { key: 'aspirin_intolerant', label: '阿司匹林过敏 / 不耐受' },
  { key: 'ticagrelor_intolerant', label: '替格瑞洛不耐受 / 禁忌' },
  { key: 'cyp2c19_loss', label: '氯吡格雷抵抗（CYP2C19 功能缺失）' },
  { key: 'beta_blocker_contra', label: 'β 受体阻滞剂禁忌' },
  { key: 'beta_blocker_intolerant', label: 'β 受体阻滞剂不耐受' },
  { key: 'acei_contra', label: 'ACEI 禁忌' },
]

const SYMPTOMS = [
  { key: 'sym_chest', label: '胸痛' },
  { key: 'sym_dyspnea', label: '胸闷气短' },
  { key: 'sym_syncope', label: '晕厥' },
  { key: 'sym_exercise', label: '活动耐量下降' },
]
const BLEEDS = [
  { key: 'bleed_hematemesis', label: '呕血', severe: true },
  { key: 'bleed_melena', label: '黑便', severe: true },
  { key: 'bleed_fatal', label: '近期致命出血史', severe: true },
  { key: 'bleed_ich', label: '颅内出血史', severe: true },
  { key: 'bleed_hematuria', label: '尿血', severe: false },
  { key: 'bleed_bruise', label: '淤青', severe: false },
  { key: 'bleed_gum', label: '牙龈出血', severe: false },
]
const ADR = [
  { key: 'adr_dry_cough', label: '干咳' },
  { key: 'adr_edema', label: '踝部 / 下肢水肿' },
  { key: 'adr_bradycardia', label: '静息心动过缓' },
  { key: 'adr_rate_fast', label: '心率仍偏快' },
  { key: 'adr_angina', label: '抗缺血控制不佳' },
]
const ADHERENCE_DRUGS = [
  { key: 'antiplatelet', label: '抗血小板药' },
  { key: 'statin', label: '他汀' },
  { key: 'other', label: '其他' },
]
const STEPS = [
  { title: '基本信息', desc: '年龄、性别、手术记录、出院诊断' },
  { title: '合并症与既往史', desc: '既往病史、共病、危险因素' },
  { title: '辅助检查', desc: '按本实验室参考范围判定升高/降低' },
  { title: '用药', desc: '每类药出院时 / 现在的剂量对比' },
  { title: '症状与用药行为', desc: '红旗症状、严重出血、停药漏服' },
]

const TERM_TIPS: Record<string, string> = {
  DAPT: '双联抗血小板治疗：阿司匹林/吲哚布芬 + 氯吡格雷/替格瑞洛的联合方案',
  'hs-cTnT': '高敏肌钙蛋白 T，心肌损伤标志物',
  室壁瘤: '心室壁局部变薄并向外膨出，常见于心肌梗死后',
  ARNI: '血管紧张素受体-脑啡肽酶抑制剂',
  ACEI: '血管紧张素转换酶抑制剂',
  ARB: '血管紧张素受体拮抗剂',
  PPI: '质子泵抑制剂，用于护胃 / 预防消化道出血',
  CCB: '钙通道阻滞剂',
  QTc: '按心率校正的 QT 间期',
  eGFR: '估算肾小球滤过率',
  'LDL-C': '低密度脂蛋白胆固醇',
  HbA1c: '糖化血红蛋白',
  BNP: 'B 型利钠肽，心功能标志物',
  INR: '国际标准化比值',
}

function termTip(label: string): string {
  for (const [key, value] of Object.entries(TERM_TIPS)) {
    if (label.includes(key)) return value
  }
  return ''
}

function labelMain(label: string): string {
  return label.split('（')[0]
}

function labelAbbr(label: string): string {
  const index = label.indexOf('（')
  return index >= 0 ? label.slice(index) : ''
}

function makeForm(): Record<string, any> {
  const f: Record<string, any> = {
    age: null,
    sex: '',
    weight: null,
    emergency_pci: false,
    surgery_date: '',
    post_pci_months: null,
    diagnosis: '',
    vessels: '',
    ascvd_risk: '',
    discharge_plan: '',
    other_pmh: '',
    hb: null,
    hb_prev: null,
    hb_low: false,
    plt: null,
    plt_status: '正常',
    plt_drop_over_50pct: false,
    urine_protein: false,
    brown_urine: false,
    alt: null,
    ast: null,
    alt_ast_status: '正常',
    jaundice: false,
    scr: null,
    egfr: null,
    crcl: null,
    coag_abnormal: false,
    ck: null,
    ck_status: '正常',
    troponin_value: null,
    troponin_elevated: false,
    potassium: null,
    potassium_status: '正常',
    ldl: null,
    current_ldl: null,
    tc: null,
    tg: null,
    hdl: null,
    lipid_abnormal: '',
    fpg: null,
    fbg_status: '正常',
    hba1c: null,
    bnp: null,
    bnp_state: '正常',
    st_t: false,
    arrhythmia: false,
    hr_abnormal: false,
    qtc_prolonged: false,
    sinus_rhythm: false,
    heart_rate: null,
    qtc: null,
    qtc_baseline: null,
    lvef: null,
    wall_aneurysm: false,
    wall_motion: false,
    echo_other: '',
    sodium: null,
    inr: null,
    fibrinogen: null,
    hs_ctnt: null,
    co2cp: null,
    baseline_scr: null,
    calcium: null,
    med_used: {},
    med_sel: {},
    med_discharge: {},
    med_now: {},
    med_special: {},
    med_other_name: '',
    triple_months: null,
  }

  for (const item of COMORB) {
    f['c_' + item.key] = false
    for (const sub of item.sub ?? []) {
      f['c_' + sub.key] = sub.kind === 'number' ? null : ''
    }
  }
  for (const v of VESSELS) {
    f['vessel_' + v.key] = false
    f['iv_' + v.key] = { dcb: 0, brs: 0, des: 0 }
  }
  for (const cat of MED_CATEGORIES) {
    f.med_used[cat.key] = false
    for (const drug of cat.drugs) {
      f.med_sel[drug.key] = false
      f.med_discharge[drug.key] = null
      f.med_now[drug.key] = null
    }
  }
  for (const s of SPECIAL) f.med_special[s.key] = false
  for (const s of SYMPTOMS) f[s.key] = false
  for (const b of BLEEDS) f[b.key] = false
  for (const a of ADR) f[a.key] = false
  f.temp_meds = ''
  f.adherence_drugs = []
  f.stop_days = null
  f.enhance_ct = false
  f.surgery_name = ''
  f.surgery_date_planned = ''
  f.referral_confirmed = false
  f.recent_symptom = false
  return f
}

const form = reactive<Record<string, any>>(makeForm())
const currentStep = ref(0)
const screen = ref<'form' | 'review' | 'result'>('form')
const view = ref<'form' | 'chat'>('form')
const loading = ref(false)
const result = ref<AnalyzeResult | null>(null)
const errorMsg = ref('')
const errors = ref<string[]>([])
const ocrVisible = ref(false)
const ocrHint = ref('')

const DRAFT_KEY = 'pci-med-draft-v3'
let saveTimer: number | null = null
let restoring = false

const selectedVessels = computed(() => VESSELS.filter((v) => form['vessel_' + v.key]))
const selectedDrugs = computed(() =>
  MED_CATEGORIES.flatMap((cat) =>
    cat.drugs
      .filter((drug) => form.med_used[cat.key] && form.med_sel[drug.key])
      .map((drug) => ({ ...drug, category: cat.label, discharge: form.med_discharge[drug.key], now: form.med_now[drug.key] })),
  ),
)
const medChanges = computed(() => {
  const out: { name: string; text: string }[] = []
  for (const d of selectedDrugs.value) {
    const discharge = Number(d.discharge)
    const now = Number(d.now)
    if (discharge > 0 && (!now || now <= 0)) {
      out.push({ name: d.name, text: '出院时使用，现在未填 / 可能已停' })
    } else if (discharge > 0 && now > 0 && now < discharge) {
      out.push({ name: d.name, text: `剂量下降：${discharge} → ${now} mg` })
    }
  }
  return out
})
const hasAnticoagulant = computed(
  () => form.med_used.anticoagulant && (form.med_sel.rivaroxaban || form.med_sel.warfarin),
)
const afMissingAnticoagulant = computed(() => form.c_af && !hasAnticoagulant.value)
const ocrCurrent = computed(() => ({ ...form, baseline_ldl: form.ldl }))

function interventionTotal(key: string): number {
  const x = form['iv_' + key] ?? {}
  return (x.dcb || 0) + (x.brs || 0) + (x.des || 0)
}

function hasValue(v: any): boolean {
  return v !== null && v !== undefined && v !== '' && v !== false
}

function isExamDefault(field: ExamField): boolean {
  if (field.kind === 'bool') return !form[field.key]
  if (field.kind === 'number') return form[field.key] === null || form[field.key] === ''
  if (field.kind === 'status') return form[field.key] === field.default
  return !form[field.key]
}

function filledCount(step: number): number {
  if (step === 0) {
    let n = 0
    for (const key of ['age', 'sex', 'surgery_date', 'diagnosis', 'vessels']) if (hasValue(form[key])) n++
    for (const v of VESSELS) if (form['vessel_' + v.key]) n++
    for (const key of ['weight', 'ascvd_risk', 'discharge_plan']) if (hasValue(form[key])) n++
    return n
  }
  if (step === 1) {
    let n = 0
    for (const item of COMORB) {
      if (!form['c_' + item.key]) continue
      n++
      for (const sub of item.sub ?? []) if (hasValue(form['c_' + sub.key])) n++
    }
    if (hasValue(form.other_pmh)) n++
    return n
  }
  if (step === 2) {
    let n = 0
    for (const card of EXAM_CARDS) for (const field of card.fields) if (!isExamDefault(field)) n++
    return n
  }
  if (step === 3) {
    let n = selectedDrugs.value.length
    for (const s of SPECIAL) if (form.med_special[s.key]) n++
    return n
  }
  let n = 0
  for (const s of SYMPTOMS) if (form[s.key]) n++
  for (const b of BLEEDS) if (form[b.key]) n++
  if (form.temp_meds) n++
  if (form.adherence_drugs.length) n++
  if (form.enhance_ct) n++
  if (form.surgery_name) n++
  return n
}

const summaryGroups = computed(() => [
  { step: 0, title: '基本信息', count: filledCount(0), desc: `${form.age || '—'} 岁 · ${form.sex || '—'} · ${form.diagnosis || '未填诊断'}` },
  { step: 1, title: '合并症与既往史', count: filledCount(1), desc: COMORB.filter((i) => form['c_' + i.key]).map((i) => i.label).join('、') || '未勾选合并症' },
  { step: 2, title: '辅助检查', count: filledCount(2), desc: `已填 ${filledCount(2)} 项异常 / 数值` },
  { step: 3, title: '用药', count: filledCount(3), desc: selectedDrugs.value.map((d) => d.name).join('、') || '未选择药物' },
  { step: 4, title: '症状与用药行为', count: filledCount(4), desc: [...SYMPTOMS.filter((s) => form[s.key]).map((s) => s.label), ...BLEEDS.filter((b) => form[b.key]).map((b) => b.label)].join('、') || '未勾选症状' },
])

watch(
  () => form.surgery_date,
  (d) => {
    if (!d) {
      form.post_pci_months = null
      return
    }
    const date = new Date(d as string)
    if (Number.isNaN(date.getTime())) return
    form.post_pci_months = Math.max(0, Math.floor((Date.now() - date.getTime()) / (1000 * 60 * 60 * 24 * 30)))
  },
)

function validateStep(step: number): boolean {
  const e: string[] = []
  if (step === 0) {
    if (form.age === null || form.age === '') e.push('年龄为核心必填')
    else if (Number(form.age) < 30 || Number(form.age) > 100) e.push('年龄建议在 30–100 岁，请复核')
    if (!form.sex) e.push('性别为核心必填')
    if (!form.surgery_date) e.push('PCI 手术日期为核心必填')
    if (!form.diagnosis) e.push('出院诊断为核心必填')
    if (!form.vessels) e.push('病变支数为核心必填')
    if (!selectedVessels.value.length) e.push('请至少选择一条干预血管')
    for (const v of selectedVessels.value) {
      if (interventionTotal(v.key) <= 0) e.push(`「${v.label}」请填写干预方式（球囊 / 可吸收支架 / 药物洗脱支架，至少一项 > 0）`)
    }
  }
  if (step === 1) {
    if (form.c_hypertension && !form.c_hypertension_grade) e.push('已勾选高血压，请选择高血压分级（条件必填）')
  }
  if (step === 3) {
    if (afMissingAnticoagulant.value) e.push('已勾选心房颤动，请选择一种口服抗凝药（条件必填）')
  }
  errors.value = e
  if (e.length) {
    ElMessage.warning(e[0])
    return false
  }
  return true
}

function validateAll(): boolean {
  for (const step of [0, 1, 3]) {
    if (!validateStep(step)) {
      currentStep.value = step
      screen.value = 'form'
      return false
    }
  }
  errors.value = []
  return true
}

async function next(): Promise<void> {
  if (!validateStep(currentStep.value)) return
  if (currentStep.value < STEPS.length - 1) currentStep.value++
  else goReview()
  await nextTick()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function prev(): Promise<void> {
  if (currentStep.value > 0) currentStep.value--
  await nextTick()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function goReview(): void {
  if (!validateAll()) return
  screen.value = 'review'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function editStep(step: number): void {
  currentStep.value = step
  screen.value = 'form'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function onCategoryToggle(cat: MedCategory): void {
  if (form.med_used[cat.key]) return
  for (const drug of cat.drugs) {
    form.med_sel[drug.key] = false
    form.med_discharge[drug.key] = null
    form.med_now[drug.key] = null
  }
}

function fillStd(drug: Drug): void {
  if (!drug.stdValue) return
  form.med_now[drug.key] = drug.stdValue
}

function openOcr(card = ''): void {
  ocrHint.value = card
  ocrVisible.value = true
}

function applyOcr(payload: { patch: Record<string, any>; labels: string[] }): void {
  const patch = { ...payload.patch }
  if ('baseline_ldl' in patch) {
    form.ldl = patch.baseline_ldl
    delete patch.baseline_ldl
  }
  Object.assign(form, patch)
  const shown = payload.labels.slice(0, 6).join('、')
  const more = payload.labels.length > 6 ? ` 等 ${payload.labels.length} 项` : ''
  ElMessage.success(`已回填 ${payload.labels.length} 项：${shown}${more}`)
  ocrVisible.value = false
}

function buildPayload(): Record<string, any> {
  const p: Record<string, any> = { post_pci: true }
  const setIf = (key: string, value: any) => {
    if (value !== null && value !== undefined && value !== '') p[key] = value
  }

  setIf('age', form.age)
  setIf('sex', form.sex)
  setIf('weight', form.weight)
  if (form.emergency_pci) p.emergency_pci = true
  if (form.surgery_date) p.surgery_date = form.surgery_date
  setIf('post_pci_months', form.post_pci_months)
  if (form.diagnosis) {
    p.discharge_diagnosis = form.diagnosis
    p.scenario = DIAGNOSES.find((d) => d.label === form.diagnosis)?.scenario ?? ''
  }
  if (form.vessels) {
    p.vessel_count = VESSEL_NUM[form.vessels] ?? undefined
    if ((VESSEL_NUM[form.vessels] ?? 0) >= 2) p.multivessel = true
  }
  const vessels = selectedVessels.value.filter((v) => interventionTotal(v.key) > 0)
  if (vessels.length) {
    p.target_vessel = vessels.map((v) => v.backend)
    p.dcb = vessels.some((v) => (form['iv_' + v.key].dcb || 0) > 0)
    let dcb = 0
    let brs = 0
    let des = 0
    const stents: string[] = []
    for (const v of vessels) {
      const x = form['iv_' + v.key]
      dcb += x.dcb || 0
      brs += x.brs || 0
      des += x.des || 0
      if (x.des) stents.push(`${v.label}药物洗脱支架×${x.des}`)
      if (x.brs) stents.push(`${v.label}可吸收支架×${x.brs}`)
    }
    if (dcb) p.dcb_count = dcb
    if (brs) p.brs_count = brs
    if (des) p.des_count = des
    if (stents.length) p.stent_type = stents.join('、')
  }
  setIf('ascvd_risk', form.ascvd_risk)
  if (form.discharge_plan) p.discharge_plan = form.discharge_plan

  if (form.c_hypertension && form.c_hypertension_grade) p.hypertension_grade = form.c_hypertension_grade
  if (form.c_bp_high === '是') p.bp_high = true
  if (form.c_af) p.af = true
  if (form.c_hf) {
    p.hf = true
    if (form.c_hf_type) p.hf_type = form.c_hf_type
  }
  if (form.c_diabetes) p.diabetes = true
  if (form.c_dyslipidemia) p.dyslipidemia = true
  if (form.c_copd || form.c_asthma) p.asthma_copd = true
  if (form.c_ckd) {
    p.ckd = true
    if (form.c_ckd_stage) p.ckd_stage = form.c_ckd_stage
    if (form.c_ckd_crcl) p.crcl = Number(form.c_ckd_crcl)
  }
  if (form.c_prior_mi || form.c_prior_stroke) p.prior_mi_stroke = true
  if (form.c_prior_mi && form.c_prior_mi_year) p.prior_mi_year = form.c_prior_mi_year
  if (form.c_prior_stroke) {
    p.stroke_tia_history = true
    if (form.c_prior_stroke_year) p.prior_stroke_year = form.c_prior_stroke_year
  }
  if (form.c_ulcer) p.ulcer_bleed_history = true
  if (form.c_gout) p.gout_history = true
  if (form.c_ich) p.ich_history = true
  if (form.other_pmh) p.other_pmh = form.other_pmh

  const lipidGoal = form.c_lipid_goal
  if (form.c_dyslipidemia) {
    if (lipidGoal === '未治疗') p.need_start_lipid = true
    else if (lipidGoal === '他汀治疗未达标') p.statin_4_6w_not_goal = true
    else if (lipidGoal === '他汀+依折麦布仍未达标') p.statin_ezetimibe_not_goal = true
    else if (lipidGoal === '他汀不耐受') p.statin_intolerant = true
  }
  if (form.c_liver) p.alt_ast_status = form.c_liver_degree === '重度' ? '重度升高' : '轻度升高'

  if (form.c_dm_fpg) p.fbg_status = Number(form.c_dm_fpg) >= 6.1 ? '高' : Number(form.c_dm_fpg) < 3.9 ? '低' : '正常'
  if (form.c_dm_hba1c) p.hba1c = Number(form.c_dm_hba1c)

  p.hb_low = !!form.hb_low
  p.plt_status = form.plt_status === '降低' ? '降低' : '正常'
  if (form.plt_drop_over_50pct) p.plt_drop_over_50pct = true
  p.brown_urine = !!form.brown_urine
  p.jaundice = !!form.jaundice
  if (form.alt_ast_status !== '正常') p.alt_ast_status = form.alt_ast_status
  setIf('scr', form.scr)
  setIf('egfr', form.egfr)
  setIf('crcl', form.crcl)
  p.coag_abnormal = !!form.coag_abnormal
  p.ck_status = form.ck_status
  p.troponin_elevated = !!form.troponin_elevated
  p.potassium_status = form.potassium_status
  setIf('baseline_ldl', form.ldl)
  setIf('current_ldl', form.current_ldl)
  if (form.fbg_status !== '正常') p.fbg_status = form.fbg_status
  else if (form.fpg !== null) p.fbg_status = Number(form.fpg) >= 6.1 ? '高' : Number(form.fpg) < 3.9 ? '低' : '正常'
  setIf('hba1c', form.hba1c)
  p.sinus_rhythm = !!form.sinus_rhythm
  setIf('heart_rate', form.heart_rate)
  setIf('qtc', form.qtc)
  setIf('qtc_baseline', form.qtc_baseline)
  setIf('lvef', form.lvef)
  if (form.lvef !== null && form.lvef !== '' && Number(form.lvef) < 40) p.lvef_reduced = true
  p.wall_abnormality = !!(form.wall_aneurysm || form.wall_motion)
  setIf('bnp', form.bnp)

  setIf('hb', form.hb)
  setIf('hb_prev', form.hb_prev)
  setIf('plt', form.plt)
  setIf('alt', form.alt)
  setIf('ast', form.ast)
  setIf('ck', form.ck)
  setIf('troponin_value', form.troponin_value)
  setIf('potassium', form.potassium)
  setIf('sodium', form.sodium)
  setIf('inr', form.inr)
  setIf('fibrinogen', form.fibrinogen)
  setIf('hs_ctnt', form.hs_ctnt)
  setIf('co2cp', form.co2cp)
  setIf('baseline_scr', form.baseline_scr)
  setIf('calcium_corrected', form.calcium)
  setIf('fpg', form.fpg ?? form.c_dm_fpg)
  setIf('tc', form.tc)
  setIf('tg', form.tg)
  setIf('hdl', form.hdl)
  if (form.lipid_abnormal) p.lipid_abnormal = form.lipid_abnormal
  p.urine_protein = !!form.urine_protein
  p.st_t = !!form.st_t
  p.arrhythmia = !!form.arrhythmia
  p.hr_abnormal = !!form.hr_abnormal
  p.qtc_prolonged = !!form.qtc_prolonged
  p.wall_aneurysm = !!form.wall_aneurysm
  p.wall_motion = !!form.wall_motion
  if (form.echo_other) p.echo_other = form.echo_other
  if (form.c_bp_high === '否') p.bp_high = false

  const ap = ['aspirin', 'clopidogrel', 'ticagrelor', 'indobufen']
  const apNow: string[] = []
  const apDischarge: string[] = []
  for (const key of ap) {
    const now = form.med_now[key]
    const discharge = form.med_discharge[key]
    if (form.med_sel[key] && now > 0) {
      apNow.push(key)
      p[`on_${key}`] = true
      if (key !== 'indobufen') p[`${key}_dose`] = now
    }
    if (form.med_sel[key] && discharge > 0) apDischarge.push(key)
  }
  if (apNow.length) p.on_antiplatelet = true
  if (apNow.length >= 2) p.on_dapt = true
  if (apDischarge.length) p.discharge_meds = apDischarge.map((k) => DRUG_BY_KEY[k]?.name ?? k)

  if (form.med_used.anticoagulant) {
    if (Number(form.med_now.rivaroxaban) > 0) {
      p.on_noac = true
      p.noac_type = '利伐沙班'
    }
    if (Number(form.med_now.warfarin) > 0) p.on_warfarin = true
  }
  const nowDose = (key: string) => Number(form.med_now[key]) > 0
  const firstNow = (cat: string) => MED_CATEGORIES.find((c) => c.key === cat)?.drugs.find((d) => form.med_sel[d.key] && nowDose(d.key))
  const beta = firstNow('beta')
  if (form.med_used.beta && beta) {
    p.on_beta_blocker = true
    p.beta_blocker_type = beta.name
  }
  const raas = firstNow('raas')
  if (form.med_used.raas && raas) {
    p.on_acei_arb = true
    p.acei_arb_type = raas.key === 'sacubitril_valsartan' ? 'ARNI' : raas.key.endsWith('sartan') ? 'ARB' : 'ACEI'
  }
  const diuretic = firstNow('diuretic')
  if (form.med_used.diuretic && diuretic) {
    p.on_diuretic = true
    p.diuretic_type = diuretic.name
  }
  const ppi = firstNow('ppi')
  if (form.med_used.ppi && ppi) p.ppi = ppi.name
  const ccb = firstNow('ccb')
  if (form.med_used.ccb && ccb) {
    p.on_ccb = true
    p.ccb_type = ccb.key === 'diltiazem' ? '非二氢吡啶类' : '二氢吡啶类'
  }
  if (form.med_used.lipid && nowDose('atorvastatin')) p.on_statin = true
  if (form.med_used.lipid && nowDose('rosuvastatin')) p.on_statin = true
  if (form.med_used.glucose && nowDose('metformin')) p.on_metformin = true
  if (form.med_used.other && nowDose('isosorbide')) p.on_nitrate = true
  if (form.med_used.other && form.med_sel.other_name && nowDose('other_name')) {
    p.other_med_name = form.med_other_name
    if (form.med_other_name.includes('胺碘酮')) p.on_amiodarone = true
    if (/西地那非|他达拉非|PDE5/.test(form.med_other_name)) p.on_pde5i = true
    if (/布洛芬|激素|NSAIDs|双氯芬酸/.test(form.med_other_name)) p.on_nsaid_steroid = true
  }
  for (const s of SPECIAL) if (form.med_special[s.key]) p[s.key] = true
  setIf('triple_therapy_months', form.triple_months)

  if (SYMPTOMS.some((s) => form[s.key])) p.red_flag = true
  if (form.sym_chest) p.chest_pain = true
  if (form.bleed_bruise || form.bleed_gum) p.mild_bleed = true
  if (form.bleed_hematemesis || form.bleed_melena || form.bleed_hematuria) p.red_flag = true
  if (form.bleed_fatal) p.recent_fatal_bleed = true
  if (form.bleed_ich) p.ich_history = true
  if (form.adherence_drugs.length) {
    p.self_stop_days = form.stop_days ?? undefined
    if (form.adherence_drugs.includes('antiplatelet')) p.want_stop_antiplatelet = true
  }
  setIf('self_stop_days', form.stop_days)
  const temp = form.temp_meds || ''
  if (/鱼油|纳豆|活血|中成药/.test(temp)) p.blood_activating = true
  if (/对乙酰氨基酚|镇痛|止痛|布洛芬|双氯芬酸/.test(temp)) p.need_analgesic = true
  if (/布洛芬|双氯芬酸|激素|NSAIDs/.test(temp)) p.on_nsaid_steroid = true
  if (form.enhance_ct) p.enhance_ct = true
  if (form.surgery_name) p.planned_surgery = form.surgery_name + (form.surgery_date_planned ? `（${form.surgery_date_planned}）` : '')
  for (const a of ADR) if (form[a.key]) {
    const map: Record<string, string> = {
      adr_dry_cough: 'dry_cough', adr_edema: 'edema', adr_bradycardia: 'bradycardia',
      adr_rate_fast: 'rate_still_fast', adr_angina: 'angina_inadequate',
    }
    if (map[a.key]) p[map[a.key]] = true
  }
  if (form.referral_confirmed) p.referral_plan_confirmed = true
  if (form.recent_symptom) p.recent_symptom_after_referral = true

  const months = Number(p.post_pci_months) || 0
  const target = p.scenario === 'CCS' ? 6 : 12
  if (months >= target) p.dapt_expired = true
  if (months >= 12) p.long_term_phase = true

  const coreChecks = [
    hasValue(form.age), hasValue(form.sex), hasValue(form.surgery_date), hasValue(form.diagnosis),
    hasValue(form.vessels), selectedVessels.value.length > 0,
    selectedVessels.value.every((v) => interventionTotal(v.key) > 0),
  ]
  p.report_context = {
    core_completed: coreChecks.filter(Boolean).length,
    exam_cards: EXAM_CARDS.filter((card) => card.fields.some((field) => !isExamDefault(field))).map((card) => card.key),
    exam_fields: EXAM_CARDS.flatMap((card) => card.fields.filter((field) => !isExamDefault(field)).map((field) => field.key)),
    medications: selectedDrugs.value.map((d) => ({
      key: d.key, name: d.name, category: d.category, discharge: d.discharge, now: d.now,
    })),
    symptoms: SYMPTOMS.filter((s) => form[s.key]).map((s) => ({ key: s.key, label: s.label })),
    bleeding_events: BLEEDS.filter((b) => form[b.key]).map((b) => ({ key: b.key, label: b.label, severe: b.severe })),
    adherence_drugs: ADHERENCE_DRUGS.filter((d) => form.adherence_drugs.includes(d.key)).map((d) => d.label),
    adrs: ADR.filter((a) => form[a.key]).map((a) => ({ key: a.key, label: a.label })),
    temp_meds: form.temp_meds || '',
  }
  return p
}

async function submit(): Promise<void> {
  if (!validateAll()) return
  loading.value = true
  errorMsg.value = ''
  result.value = null
  try {
    const resp = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildPayload()),
    })
    if (!resp.ok) throw new Error('接口返回 ' + resp.status)
    result.value = (await resp.json()) as AnalyzeResult
    screen.value = 'result'
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e)
    errorMsg.value = '调用后端失败：' + msg + '。请确认 uvicorn 已在 backend 目录启动。'
    screen.value = 'result'
  } finally {
    loading.value = false
  }
}

function saveDraft(): void {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: 3, form, step: currentStep.value, savedAt: Date.now() }))
  } catch { /* ignore quota */ }
}

function resetForm(): void {
  const fresh = makeForm()
  Object.keys(form).forEach((key) => delete (form as any)[key])
  Object.assign(form, fresh)
}

function loadDraft(): void {
  const raw = localStorage.getItem(DRAFT_KEY)
  if (!raw) return
  try {
    const draft = JSON.parse(raw)
    if (draft.version !== 3 || !draft.form) return
    restoring = true
    resetForm()
    Object.assign(form, draft.form)
    currentStep.value = Math.min(4, Number(draft.step) || 0)
    restoring = false
    ElMessage.info('已为您恢复上次填写内容')
  } catch {
    restoring = false
  }
}

function clearDraft(): void {
  localStorage.removeItem(DRAFT_KEY)
}

async function saveAndExit(): Promise<void> {
  saveDraft()
  await ElMessageBox.alert('已保存到本机；下次打开会自动恢复。可以直接关闭页面。', '已保存', {
    confirmButtonText: '知道了',
  })
}

async function reset(): Promise<void> {
  try {
    await ElMessageBox.confirm('确定清空所有填写内容？此操作不可撤销。', '重新填写', {
      confirmButtonText: '清空',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  if (saveTimer !== null) {
    window.clearTimeout(saveTimer)
    saveTimer = null
  }
  restoring = true
  resetForm()
  clearDraft()
  currentStep.value = 0
  screen.value = 'form'
  result.value = null
  errors.value = []
  errorMsg.value = ''
  await nextTick()
  restoring = false
}

function printResult(): void {
  window.print()
}

function exportPdf(): void {
  ElMessage.info('在打印对话框中选择「另存为 PDF」即可导出。')
  window.print()
}

watch(form, () => {
  if (restoring) return
  if (saveTimer !== null) window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(saveDraft, 500)
}, { deep: true })

onMounted(() => {
  loadDraft()
  const step = Number(new URLSearchParams(window.location.search).get('step'))
  if (Number.isInteger(step) && step >= 1 && step <= 5) currentStep.value = step - 1
})
</script>

<template>
  <div class="page">
    <header class="brand">
      <div class="brand-icon"><el-icon :size="30"><FirstAidKit /></el-icon></div>
      <div class="brand-text">
        <h1>PCI 术后用药管理助手</h1>
        <p>基于分级诊疗指南的规则引擎 · 零自由发挥 · 每一条建议可溯源</p>
      </div>
      <span class="brand-tag">基层辅助决策</span>
    </header>

    <div class="view-tabs">
      <button :class="['view-tab', { on: view === 'form' }]" @click="view = 'form'">智能用药方案</button>
      <button :class="['view-tab', { on: view === 'chat' }]" @click="view = 'chat'">AI 用药问答</button>
    </div>

    <ChatView v-if="view === 'chat'" />

    <template v-else>
      <template v-if="screen === 'form'">
        <el-card class="panel" shadow="never">
          <el-steps :active="currentStep" finish-status="success" align-center class="steps">
            <el-step v-for="(s, i) in STEPS" :key="i" :title="s.title" :description="s.desc" />
          </el-steps>
        </el-card>

        <el-card class="panel form-panel" shadow="never">
          <div class="form-head">
            <span class="form-badge">{{ currentStep + 1 }}</span>
            <div>
              <h2>{{ STEPS[currentStep].title }}</h2>
              <p>{{ STEPS[currentStep].desc }}</p>
            </div>
            <el-button class="save-exit" size="small" text @click="saveAndExit">保存并退出</el-button>
          </div>

          <el-alert v-if="errors.length" type="error" :closable="false" show-icon class="form-alert">
            <template #title>还有 {{ errors.length }} 项需要处理</template>
            <ul class="error-list"><li v-for="(e, i) in errors" :key="i">{{ e }}</li></ul>
          </el-alert>

          <!-- ================= 第 1 步：基本信息 ================= -->
          <template v-if="currentStep === 0">
            <el-form label-width="190px" label-position="left" class="form">
              <el-form-item>
                <template #label><span class="field-label"><span class="req">*</span>年龄</span></template>
                <div class="field-wrap">
                  <el-input-number v-model="form.age" :min="30" :max="100" controls-position="right" class="ctrl" />
                  <p class="field-note">核心必填；填写范围 30–100 岁，超出请复核</p>
                </div>
              </el-form-item>

              <el-form-item>
                <template #label><span class="field-label"><span class="req">*</span>性别</span></template>
                <div class="option-group">
                  <label v-for="op in ['男', '女']" :key="op" class="opt">
                    <input v-model="form.sex" type="radio" :value="op" /><span>{{ op }}</span>
                  </label>
                </div>
              </el-form-item>

              <el-form-item>
                <template #label><span class="field-label"><span class="req">*</span>PCI 手术日期</span></template>
                <div class="field-wrap">
                  <el-date-picker v-model="form.surgery_date" type="date" value-format="YYYY-MM-DD" placeholder="选择日期" class="ctrl" />
                  <p class="field-note">填日期后自动计算术后时长，用于 DAPT 疗程判断</p>
                </div>
              </el-form-item>

              <el-form-item>
                <template #label><span class="field-label">术后时长</span></template>
                <div class="field-wrap">
                  <el-input-number v-model="form.post_pci_months" :min="0" :max="240" controls-position="right" class="ctrl" />
                  <span class="inline-unit">月</span>
                  <p class="field-note">已自动计算，可手动修正</p>
                </div>
              </el-form-item>

              <el-form-item>
                <template #label><span class="field-label"><span class="req">*</span>出院诊断</span></template>
                <div class="option-group option-block">
                  <label v-for="d in DIAGNOSES" :key="d.label" class="opt">
                    <input v-model="form.diagnosis" type="radio" :value="d.label" /><span>{{ d.label }}</span>
                  </label>
                </div>
                <p class="field-note">前三种为 ACS 场景，后两种为慢性冠脉综合征场景</p>
              </el-form-item>

              <el-form-item>
                <template #label><span class="field-label"><span class="req">*</span>病变支数</span></template>
                <div class="option-group">
                  <label v-for="op in ['单支', '双支', '三支']" :key="op" class="opt">
                    <input v-model="form.vessels" type="radio" :value="op" /><span>{{ op }}</span>
                  </label>
                </div>
                <p class="field-note">双支及以上记为多支病变</p>
              </el-form-item>

              <el-form-item>
                <template #label><span class="field-label"><span class="req">*</span>干预血管与干预方式</span></template>
                <div class="vessel-block">
                  <p class="field-note">勾选干预血管后，填写每条血管的球囊 / 支架数量；填 0 表示未使用。至少一条血管需要填写干预方式。</p>
                  <div v-for="v in VESSELS" :key="v.key" class="vessel-row">
                    <el-checkbox v-model="form['vessel_' + v.key]" class="vessel-check">{{ v.label }}</el-checkbox>
                    <div v-if="form['vessel_' + v.key]" class="vessel-inputs">
                      <span class="vessel-input-label">药物球囊（个）</span>
                      <el-input-number v-model="form['iv_' + v.key].dcb" :min="0" :max="20" controls-position="right" class="ctrl-xs" />
                      <span class="vessel-input-label">可吸收支架（枚）</span>
                      <el-input-number v-model="form['iv_' + v.key].brs" :min="0" :max="20" controls-position="right" class="ctrl-xs" />
                      <span class="vessel-input-label">药物洗脱支架（枚）</span>
                      <el-input-number v-model="form['iv_' + v.key].des" :min="0" :max="20" controls-position="right" class="ctrl-xs" />
                    </div>
                    <p v-if="v.key === 'left_main' && form.vessel_left_main" class="field-note danger-note">左主干病变纳入高缺血风险</p>
                  </div>
                </div>
              </el-form-item>
            </el-form>

            <el-collapse class="optional-collapse">
              <el-collapse-item title="补充信息（选填）" name="optional">
                <el-form label-width="190px" label-position="left" class="form">
                  <el-form-item label="体重">
                    <el-input-number v-model="form.weight" :min="0" :max="300" controls-position="right" class="ctrl" />
                    <span class="inline-unit">kg</span>
                  </el-form-item>
                  <el-form-item label="是否急诊 PCI">
                    <el-switch v-model="form.emergency_pci" active-text="是" inactive-text="否" />
                  </el-form-item>
                  <el-form-item label="ASCVD 危险分层">
                    <div class="option-group">
                      <label v-for="op in ['极高危', '超高危']" :key="op" class="opt">
                        <input v-model="form.ascvd_risk" type="radio" :value="op" /><span>{{ op }}</span>
                      </label>
                    </div>
                  </el-form-item>
                  <el-form-item label="出院抗栓方案">
                    <el-input v-model="form.discharge_plan" placeholder="如：双联抗血小板治疗（DAPT）12 个月" class="ctrl-text" />
                    <p class="field-note" title="双联抗血小板治疗：阿司匹林/吲哚布芬 + 氯吡格雷/替格瑞洛的联合方案">DAPT = 双联抗血小板治疗；鼠标悬停查看说明</p>
                  </el-form-item>
                </el-form>
              </el-collapse-item>
            </el-collapse>
          </template>

          <!-- ================= 第 2 步：合并症与既往史 ================= -->
          <template v-else-if="currentStep === 1">
            <p class="section-hint">默认均为“无”；勾选后才展开子项，避免满屏空表单。</p>
            <div class="comorb-list">
              <div v-for="item in COMORB" :key="item.key" class="comorb-item">
                <div class="comorb-head">
                  <el-switch v-model="form['c_' + item.key]" />
                  <span class="comorb-label" :title="termTip(item.label)">{{ item.label }}</span>
                  <span v-if="item.hint" class="comorb-hint">{{ item.hint }}</span>
                </div>
                <div v-if="form['c_' + item.key] && item.sub" class="comorb-sub">
                  <div v-for="sub in item.sub" :key="sub.key" class="comorb-sub-row">
                    <span class="comorb-sub-label">{{ sub.label }}</span>
                    <el-select v-if="sub.kind === 'select'" v-model="form['c_' + sub.key]" placeholder="请选择" class="ctrl-sm">
                      <el-option v-for="op in sub.options" :key="op" :label="op" :value="op" />
                    </el-select>
                    <template v-else-if="sub.kind === 'number'">
                      <el-input-number v-model="form['c_' + sub.key]" controls-position="right" class="ctrl-sm" />
                      <span v-if="sub.unit" class="inline-unit">{{ sub.unit }}</span>
                    </template>
                    <el-input v-else v-model="form['c_' + sub.key]" :placeholder="sub.placeholder || '选填'" class="ctrl-text" />
                  </div>
                </div>
              </div>
            </div>
            <el-form label-width="190px" label-position="left" class="form" style="margin-top: 16px">
              <el-form-item label="其他合并症">
                <el-input v-model="form.other_pmh" placeholder="选填" class="ctrl-text" />
              </el-form-item>
            </el-form>
          </template>

          <!-- ================= 第 3 步：辅助检查 ================= -->
          <template v-else-if="currentStep === 2">
            <div class="section-tip">
              <el-icon :size="15"><Camera /></el-icon>
              <span>请按本实验室参考范围判断升高 / 正常 / 降低。支持 JPG / PNG，一次最多 5 张，逐张识别后合并；识别失败可直接手动填写，不影响生成建议。</span>
              <el-button size="small" type="primary" plain class="ocr-any" @click="openOcr('')">拍照或上传化验单（可多张）</el-button>
            </div>
            <el-alert
              type="warning"
              :closable="false"
              show-icon
              class="multi-patient-alert"
              title="多张照片仅限同一位患者；不同患者请分开识别。"
            />
            <div class="exam-grid">
              <div
                v-for="card in EXAM_CARDS"
                :key="card.key"
                :class="['exam-card', { 'exam-card-wide': card.key === 'critical' }]"
              >
                <div class="exam-head">
                  <div class="exam-title">
                    {{ card.name }}
                    <span v-if="card.hint" class="exam-items">{{ card.hint }}</span>
                  </div>
                  <el-button size="small" text type="primary" @click="openOcr(card.name)">
                    <el-icon :size="14"><Camera /></el-icon>拍照识别
                  </el-button>
                </div>
                <div class="exam-body">
                  <div v-for="f in card.fields" :key="f.key" class="exam-field">
                    <span class="exam-label" :title="termTip(f.label)">
                      {{ labelMain(f.label) }}<span v-if="labelAbbr(f.label)" class="abbr">{{ labelAbbr(f.label) }}</span>
                    </span>
                    <el-input-number
                      v-if="f.kind === 'number'"
                      v-model="form[f.key]"
                      :min="0"
                      controls-position="right"
                      class="ctrl-sm"
                      :placeholder="f.placeholder || '数值'"
                    />
                    <div v-else-if="f.kind === 'status'" class="option-group">
                      <label v-for="op in f.options" :key="op" class="opt opt-sm">
                        <input v-model="form[f.key]" type="radio" :value="op" /><span>{{ op }}</span>
                      </label>
                    </div>
                    <el-switch v-else-if="f.kind === 'bool'" v-model="form[f.key]" />
                    <el-input v-else v-model="form[f.key]" :placeholder="f.placeholder || '选填'" class="ctrl-sm" />
                    <span v-if="f.unit" class="inline-unit">{{ f.unit }}</span>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <!-- ================= 第 4 步：用药 ================= -->
          <template v-else-if="currentStep === 3">
            <p class="section-hint">每一类药先选择“是否使用”；选择“是”后勾选具体药物，并分别填写出院时 / 现在的剂量。空白表示未使用。</p>

            <el-alert
              v-if="afMissingAnticoagulant"
              type="error"
              :closable="false"
              show-icon
              class="form-alert"
              title="已勾选心房颤动：口服抗凝药为条件必填，请至少选择利伐沙班或华法林。"
            />

            <div class="med-summary" v-if="selectedDrugs.length">
              <span class="med-summary-title">当前已选 {{ selectedDrugs.length }} 种药</span>
              <span v-for="d in selectedDrugs" :key="d.key" class="src-chip">
                {{ d.name }}<template v-if="d.discharge || d.now">（出院 {{ d.discharge ?? '—' }} / 现在 {{ d.now ?? '—' }} mg）</template>
              </span>
            </div>

            <el-alert
              v-if="medChanges.length"
              type="warning"
              :closable="false"
              show-icon
              class="med-change-alert"
              title="出院时 vs 现在：发现以下差异，请核对是否擅自停药 / 减量"
            >
              <ul class="med-change-list">
                <li v-for="c in medChanges" :key="c.name"><b>{{ c.name }}</b>：{{ c.text }}</li>
              </ul>
            </el-alert>

            <div v-for="cat in MED_CATEGORIES" :key="cat.key" class="med-cat">
              <div class="med-cat-head">
                <el-switch v-model="form.med_used[cat.key]" @change="onCategoryToggle(cat)" />
                <span class="med-name" :title="termTip(cat.label)">
                  {{ labelMain(cat.label) }}<span v-if="labelAbbr(cat.label)" class="abbr">{{ labelAbbr(cat.label) }}</span>
                </span>
                <span v-if="cat.note" class="med-desc">{{ cat.note }}</span>
              </div>
              <div v-if="form.med_used[cat.key]" class="med-body">
                <div v-for="drug in cat.drugs" :key="drug.key" class="drug-row">
                  <el-checkbox v-model="form.med_sel[drug.key]" class="drug-check">{{ drug.name }}</el-checkbox>
                  <template v-if="form.med_sel[drug.key]">
                    <div class="dose-group">
                      <span class="dose-label">出院</span>
                      <el-input-number
                        v-model="form.med_discharge[drug.key]"
                        :min="0"
                        controls-position="right"
                        class="ctrl-xs"
                        :placeholder="drug.std || 'mg'"
                      />
                      <span class="dose-label">现在</span>
                      <el-input-number
                        v-model="form.med_now[drug.key]"
                        :min="0"
                        controls-position="right"
                        class="ctrl-xs"
                        :placeholder="drug.std || 'mg'"
                      />
                      <el-button v-if="drug.stdValue" size="small" text type="primary" @click="fillStd(drug)">填标准量</el-button>
                      <span v-if="drug.std" class="field-note inline">{{ drug.std }}</span>
                    </div>
                  </template>
                </div>
                <el-input
                  v-if="cat.key === 'other' && form.med_sel.other_name"
                  v-model="form.med_other_name"
                  placeholder="其他药物名称，多个用顿号分隔（如：胺碘酮、西地那非）"
                  class="ctrl-text"
                  style="margin-top: 8px"
                />
              </div>
            </div>

            <el-collapse class="optional-collapse" style="margin-top: 16px">
              <el-collapse-item title="用药特殊情况（耐受性 / 禁忌 / 抵抗 / 抗栓强度，选填）" name="special">
                <el-form label-width="280px" label-position="left" class="form">
                  <el-form-item v-for="s in SPECIAL" :key="s.key" :label="s.label">
                    <el-switch v-model="form.med_special[s.key]" />
                  </el-form-item>
                  <el-form-item label="三联抗栓已叠加月数">
                    <el-input-number v-model="form.triple_months" :min="0" controls-position="right" class="ctrl" />
                    <span class="inline-unit">月</span>
                    <p class="field-note">DAPT + 口服抗凝同用时填写</p>
                  </el-form-item>
                </el-form>
              </el-collapse-item>
            </el-collapse>
          </template>

          <!-- ================= 第 5 步：症状与用药行为 ================= -->
          <template v-else>
            <div class="symptom-block">
              <h3 class="symptom-title">症状表现</h3>
              <p class="field-note">任一存在将按红旗症状处理，建议优先转诊</p>
              <div class="switch-grid">
                <label v-for="s in SYMPTOMS" :key="s.key" class="switch-chip" :class="{ danger: form[s.key] }">
                  <el-switch v-model="form[s.key]" />
                  <span>{{ s.label }}</span>
                </label>
              </div>
            </div>

            <div class="symptom-block">
              <h3 class="symptom-title danger-title">出血事件</h3>
              <p class="field-note">标红项（呕血、黑便、近期致命出血史、颅内出血史）为严重出血，需紧急处理</p>
              <div class="switch-grid">
                <label v-for="b in BLEEDS" :key="b.key" :class="['switch-chip', { 'severe-bleed': b.severe, danger: form[b.key] }]">
                  <el-switch v-model="form[b.key]" />
                  <span>{{ b.label }}</span>
                </label>
              </div>
            </div>

            <el-form label-width="190px" label-position="left" class="form">
              <el-form-item label="临时用药">
                <el-input
                  v-model="form.temp_meds"
                  type="textarea"
                  :rows="2"
                  placeholder="对乙酰氨基酚、镇痛药、活血中成药 / 鱼油 / 纳豆激酶等；没有留空"
                  class="ctrl-text"
                />
                <p class="field-note">影响抗血小板药联用安全</p>
              </el-form-item>

              <el-form-item label="用药依从性">
                <div class="option-group">
                  <label v-for="d in ADHERENCE_DRUGS" :key="d.key" class="opt">
                    <input v-model="form.adherence_drugs" type="checkbox" :value="d.key" /><span>{{ d.label }}</span>
                  </label>
                </div>
                <div class="inline-row">
                  <span class="inline-unit">已停 / 漏服</span>
                  <el-input-number v-model="form.stop_days" :min="0" controls-position="right" class="ctrl-xs" />
                  <span class="inline-unit">天</span>
                </div>
                <p class="field-note">含抗血小板药、他汀等；“停了多久”请填天数</p>
              </el-form-item>

              <el-form-item label="拟行增强 CT / 造影">
                <el-switch v-model="form.enhance_ct" active-text="是" inactive-text="否" />
                <p class="field-note">涉及造影剂与抗栓药暂停方案</p>
              </el-form-item>

              <el-form-item label="拟行其他手术">
                <div class="inline-row">
                  <el-input v-model="form.surgery_name" placeholder="手术名称" class="ctrl-text" />
                  <el-date-picker v-model="form.surgery_date_planned" type="date" value-format="YYYY-MM-DD" placeholder="预计日期" class="ctrl" />
                </div>
                <p class="field-note">影响抗栓药围手术期管理</p>
              </el-form-item>
            </el-form>

            <el-collapse class="optional-collapse">
              <el-collapse-item title="其他（药物相关表现 / 下转信息，选填）" name="other">
                <div class="switch-grid">
                  <label v-for="a in ADR" :key="a.key" class="switch-chip">
                    <el-switch v-model="form[a.key]" /><span>{{ a.label }}</span>
                  </label>
                </div>
                <el-form label-width="240px" label-position="left" class="form" style="margin-top: 12px">
                  <el-form-item label="上级方案下转已确认">
                    <el-switch v-model="form.referral_confirmed" />
                  </el-form-item>
                  <el-form-item label="下转后 1 个月内再发症状">
                    <el-switch v-model="form.recent_symptom" />
                  </el-form-item>
                </el-form>
              </el-collapse-item>
            </el-collapse>
          </template>

          <div class="nav">
            <el-button v-if="currentStep > 0" size="large" @click="prev">上一步</el-button>
            <el-button v-if="currentStep < STEPS.length - 1" type="primary" size="large" @click="next">下一步</el-button>
            <el-button v-else type="primary" size="large" @click="goReview">
              <el-icon class="btn-icon"><Document /></el-icon>进入核对页
            </el-button>
          </div>
          <p class="hint"><span class="req">*</span> 为核心字段；条件必填仅在对应开关打开后要求，其余按实际可获取情况补充</p>
        </el-card>
      </template>

      <!-- ================= 提交核对页 ================= -->
      <template v-else-if="screen === 'review'">
        <el-card class="panel review-panel" shadow="never">
          <div class="result-head">
            <h2>提交核对</h2>
            <span class="review-note">确认后系统将依据分级诊疗指南生成用药分析与建议</span>
          </div>
          <div class="review-grid">
            <div v-for="g in summaryGroups" :key="g.step" class="review-item">
              <div class="review-item-head">
                <span class="review-step">{{ g.step + 1 }}</span>
                <span class="review-title">{{ g.title }}</span>
                <el-button size="small" text type="primary" @click="editStep(g.step)">修改</el-button>
              </div>
              <p class="review-count">已填 {{ g.count }} 项</p>
              <p class="review-desc">{{ g.desc }}</p>
            </div>
          </div>
          <el-alert
            type="info"
            :closable="false"
            show-icon
            class="review-tip"
            title="请核对以上信息，确认无误后开始分析；如有错误请点对应分组的「修改」。"
          />
          <div class="nav">
            <el-button size="large" @click="editStep(4)">返回修改</el-button>
            <el-button type="primary" size="large" :loading="loading" @click="submit">
              <el-icon class="btn-icon"><Document /></el-icon>确认无误，开始分析
            </el-button>
          </div>
        </el-card>
      </template>

      <!-- ================= 分析结果页 ================= -->
      <template v-else>
        <el-card v-if="errorMsg" class="panel" shadow="never">
          <el-alert :title="errorMsg" type="error" show-icon :closable="false" />
          <div class="nav"><el-button type="primary" size="large" @click="screen = 'review'">返回核对页</el-button></div>
        </el-card>

        <el-card v-else-if="result" class="panel result-panel" shadow="never">
          <AnalysisReport v-if="result.report" :report="result.report" />
          <el-alert v-else title="后端未返回结构化报告，请重启后端后重新分析。" type="error" show-icon :closable="false" />

          <div class="result-actions">
            <el-button @click="printResult"><el-icon class="btn-icon"><Printer /></el-icon>打印</el-button>
            <el-button @click="exportPdf"><el-icon class="btn-icon"><Download /></el-icon>导出 PDF</el-button>
            <el-button @click="screen = 'review'">返回核对页</el-button>
            <el-button type="primary" @click="reset"><el-icon class="btn-icon"><RefreshLeft /></el-icon>重新填写</el-button>
          </div>
        </el-card>
      </template>
    </template>

    <OcrDialog v-model="ocrVisible" :card-hint="ocrHint" :current="ocrCurrent" @apply="applyOcr" />
  </div>
</template>

<style></style>


