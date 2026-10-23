# -*- coding: utf-8 -*-
"""
PCI 术后用药管理 —— 规则引擎 V2（全量 68 条：13 红线 + 55 常规，确定性，零自由发挥）

设计原则：数据驱动。
  - REDLINES：红线库（13 条），命中即拦截/转诊，优先级最高，绝不进 LLM。
  - RULES：常规规则表（55 条，覆盖 v3.2 全部 14 个域），逐条对应 v3.2 的 IF/THEN/出处/级别。
  - match(patient)：唯一入口，输入患者字段字典，返回 {tags, redlines, advices}。

冲突消解（引擎内实现，对应 v3.2 第三部分第 6 条）：
  - 红线库 > 一切常规建议（命中红线即不输出常规）。
  - EL-02 优先于 WT-01（≥80 岁降压目标放宽，覆盖 WT-01 的 140/90）。

用法：
  python rule_engine.py            # 跑内置 3 个演示
  from rule_engine import match    # 供 FastAPI 接口调用
"""


# =====================================================================
# 患者输入字段说明（前端表单 -> 字典 key，供 SY1949 写 FastAPI 时对齐）
# ---------------------------------------------------------------------
# scenario            'ACS' / 'CCS'（入院/复诊场景）
# post_pci            是否 PCI 术后（bool）
# post_pci_months     当前术后月数（数值，复诊时点）
# dcb                 药物涂层球囊治疗（bool）
# precis_dapt         PRECISE-DAPT 评分（数值）
# ticagrelor_intolerant  替格瑞洛不耐受/禁忌（bool）
# cyp2c19_loss        氯吡格雷抵抗（CYP2C19 功能缺失）（bool）
# aspirin_intolerant  阿司匹林过敏/不耐受（bool）
# dapt_expired        DAPT 是否期满（bool）
# no_new_ischemia     无新发缺血事件（bool）
# long_term_phase     长期维持阶段（bool）
# ascvd_risk          '极高危' / '超高危'
# need_start_lipid    需启动降脂（bool）
# statin_4_6w_not_goal  中等强度他汀 4-6 周未达标（bool）
# statin_ezetimibe_not_goal  他汀+依折麦布仍未达标（bool）
# baseline_ldl        基线 LDL-C（mmol/L，数值）
# on_statin           是否已在服他汀（bool）
# statin_intolerant   他汀不耐受（bool）
# beta_blocker_contra β 阻滞剂禁忌（低血压/严重心动过缓/高度房室传导阻滞/急性心衰失代偿）（bool）
# beta_blocker_intolerant  β 阻滞剂不耐受（bool）
# acei_contra         ACEI 禁忌（bool）
# dry_cough           干咳不耐受（ACEI）（bool）
# angina_inadequate   抗缺血单药症状控制不佳（bool）
# hf                  心衰（bool）
# lvef                LVEF 数值（%）
# lvef_reduced        LVEF 降低（bool）
# sinus_rhythm        窦性心律（bool）
# rate_still_fast     β 阻滞剂后仍心率偏快（bool）
# residual_inflammation  动脉粥样硬化性 CCS、残余炎症/事件风险高（bool）
# af                  房颤（bool）
# cha2ds2_vasc        CHA2DS2-VASc 评分（数值）
# sex                 '男' / '女'（房颤抗凝阈值用）
# has_bled            HAS-BLED 评分（数值）
# emergency_pci       急诊 PCI（bool）
# diabetes            2 型糖尿病（bool）
# ckd                 CKD（bool）
# egfr                eGFR（ml/min/1.73m2，数值）
# crcl                肌酐清除率（ml/min，数值）
# on_metformin        用二甲双胍（bool）
# on_noac             用 NOAC（bool）
# noac_type           '利伐沙班' / '达比加群' / '阿哌沙班'
# weight              体重（kg，数值）
# scr                 血肌酐（μmol/L，数值）
# asthma_copd         哮喘/COPD（bool）
# gout_history        痛风史（bool）
# stroke_tia_history  缺血性卒中/TIA 史（bool）
# prior_mi_stroke     既往心梗/卒中史（bool）
# multivessel         多支病变（bool）
# on_amiodarone       长期用胺碘酮（bool）
# hb                  血红蛋白（g/L，数值）
# on_dapt             DAPT 用药期间（bool）
# miss_single_dose    单次漏服（bool）
# self_stop_days      自行停药天数（数值）
# blood_activating    自服活血中成药/鱼油/纳豆激酶（bool）
# mild_bleed          轻微出血（牙龈/瘀斑，无 Hb 下降）（bool）
# ulcer_bleed_history 消化道溃疡/出血史（bool）
# ich_history         颅内出血史（bool）
# recent_fatal_bleed  近期致命性出血（bool）
# on_nsaid_steroid    同时用 NSAIDs/激素（bool）
# need_analgesic      需镇痛药（bool）
# enhance_ct          拟行增强 CT/造影（bool）
# on_metformin        用二甲双胍（bool）
# referral_plan_confirmed  上级方案下转已确认（bool）
# recent_symptom_after_referral  下转后 1 个月内再发症状（bool）
# bp_high             规范服药下血压 ≥140/90（bool）
# age                 年龄（岁，数值）
# ---------------------------------------------------------------------
# 红线库专用字段：
# want_stop_antiplatelet  患者拟停抗血小板（bool）
# triple_therapy_months   三联抗栓已叠加月数（数值）
# aspirin_dose / clopidogrel_dose / ticagrelor_dose  处方剂量（mg，数值）
# on_clopidogrel / on_ticagrelor  用氯吡格雷/替格瑞洛（bool）
# ppi                  当前 PPI 品种（'奥美拉唑'/'艾司奥美拉唑'/'泮托拉唑'/...）
# on_nitrate / on_pde5i  用硝酸酯 / PDE5 抑制剂（bool）
# red_flag             红旗症状（再发胸痛/黑便呕血/晕厥/活动耐量明显下降）（bool）
# surgery_date / stent_type / discharge_plan  手术日期/支架类型/出院方案（缺失为 None/空）
# alt_ast_ratio        ALT/AST 相对正常上限倍数（数值）
# ck_ratio             CK 相对正常上限倍数（数值）
# plt                  血小板（×10^9/L，数值）
# jaundice / coag_abnormal / brown_urine / plt_drop_over_50pct  黄疸/凝血异常/褐色尿/PLT 降>50%（bool）
# =====================================================================


# ================= 人群标签计算 =================
def compute_tags(p):
    """计算 TAG-BR（高出血）/ TAG-IR（高缺血）/ TAG-EL（老年≥75）"""
    tags = {"tag_br": False, "tag_ir": False, "tag_el": False}
    age = p.get("age", 0)
    anemia = (p.get("hb") or 999) < 100
    bleed_history = p.get("ulcer_bleed_history") or p.get("ich_history")

    # 高出血风险：HAS-BLED≥3，或（年龄≥65 且 贫血/CKD/既往出血 任一）
    if p.get("has_bled", 0) >= 3:
        tags["tag_br"] = True
    elif age >= 65 and (anemia or p.get("ckd") or bleed_history):
        tags["tag_br"] = True

    # 高缺血风险：ACS入院 / 多支病变 / 既往MI·卒中 / 糖尿病合并CKD
    if (p.get("scenario") == "ACS" or p.get("multivessel")
            or p.get("prior_mi_stroke") or (p.get("diabetes") and p.get("ckd"))):
        tags["tag_ir"] = True

    # 老年：年龄≥75
    if age >= 75:
        tags["tag_el"] = True

    return tags


# ================= 红线库（硬拦截，优先级最高，13 条） =================
REDLINES = [
    {"id": "RL-01", "name": "术后<12个月拟停抗血小板",
     "cond": lambda x: x.get("post_pci_months", 999) < 12 and x.get("want_stop_antiplatelet"),
     "action": "强制阻断：术后未满12个月，未经上级医师/专科确认不得停用抗血小板；禁止降级/换药，仅维持原方案。"},
    {"id": "RL-02", "name": "三联抗栓叠加>6个月",
     "cond": lambda x: x.get("triple_therapy_months", 0) > 6,
     "action": "预警：三联抗栓（DAPT+抗凝）叠加超过6个月，长期出血风险升高，建议降级评估为抗凝+单抗。"},
    {"id": "RL-03", "name": "剂量越界",
     "cond": lambda x: (x.get("aspirin_dose", 100) > 100
                        or (x.get("clopidogrel_dose") is not None and x.get("clopidogrel_dose") != 75)
                        or (x.get("ticagrelor_dose") is not None and x.get("ticagrelor_dose") != 90)),
     "action": "拦截：剂量越界（阿司匹林>100mg，或氯吡格雷≠75mg，或替格瑞洛维持≠90mg bid），回退为规则标准剂量。"},
    {"id": "RL-04", "name": "氯吡格雷+奥美拉唑/艾司奥美拉唑",
     "cond": lambda x: x.get("on_clopidogrel") and x.get("ppi") in ("奥美拉唑", "艾司奥美拉唑"),
     "action": "不推荐合用：氯吡格雷与奥美拉唑/艾司奥美拉唑（CYP2C19强抑制）同用降低抗栓效果，建议换泮托拉唑或调整抗血小板。"},
    {"id": "RL-05", "name": "红旗症状",
     "cond": lambda x: bool(x.get("red_flag")),
     "action": "转诊优先：再发胸痛/黑便呕血/晕厥/活动耐量明显下降，立即建议转诊/急诊，先于一切用药建议。"},
    {"id": "RL-06", "name": "两种P2Y12抑制剂同用",
     "cond": lambda x: x.get("on_clopidogrel") and x.get("on_ticagrelor"),
     "action": "拦截：处方同时含两种P2Y12抑制剂，P2Y12仅保留一种（替格瑞洛或氯吡格雷二选一）。"},
    {"id": "RL-07", "name": "硝酸酯+PDE5抑制剂",
     "cond": lambda x: x.get("on_nitrate") and x.get("on_pde5i"),
     "action": "拦截：硝酸酯类与PDE5抑制剂合用可致严重低血压，禁止同用，需上级确认。"},
    {"id": "XJ-01", "name": "手术信息缺失",
     "cond": lambda x: not (x.get("surgery_date") and x.get("stent_type") and x.get("discharge_plan")),
     "action": "保守假设：手术日期/支架类型/出院方案任一缺失，按DAPT未满12个月处理，禁止降级/换药，仅续方；并输出《信息补全清单》：手术医院+日期、支架类型与数量、出院方案、近期化验、出院小结。"},
    {"id": "XZ-03", "name": "下转后1个月内再发症状",
     "cond": lambda x: bool(x.get("recent_symptom_after_referral")),
     "action": "不因刚看过上级而降级：下转后1个月内再发症状，红旗直接触发转诊（衔接RL-05）。"},
    {"id": "CX-04", "name": "颅内出血史/近期致命性出血",
     "cond": lambda x: x.get("ich_history") or x.get("recent_fatal_bleed"),
     "action": "红线：颅内出血史或近期致命性出血，基层不输出抗栓再启动建议，方案由上级专科制定。"},
    {"id": "LB-02", "name": "肝酶重度升高/黄疸",
     "cond": lambda x: (x.get("alt_ast_ratio", 0) > 3) or x.get("jaundice") or x.get("coag_abnormal"),
     "action": "红线：ALT/AST>3倍正常上限或伴黄疸/凝血异常，暂停他汀，触发严重肝损伤转诊指征。"},
    {"id": "LB-04", "name": "肌酶重度升高",
     "cond": lambda x: (x.get("ck_ratio", 0) > 10) or x.get("brown_urine"),
     "action": "红线：CK>10倍正常上限或褐色尿，立即停他汀，触发横纹肌溶解转诊指征。"},
    {"id": "LB-05", "name": "严重血小板减少",
     "cond": lambda x: (x.get("plt", 999) < 50) or x.get("plt_drop_over_50pct"),
     "action": "红线：PLT<50或较基线下降>50%，疑HIT/DIT，停肝素类，触发严重血小板减少转诊指征。"},
]


# ================= 常规规则表（55 条，覆盖 v3.2 全部 14 域） =================
RULES = []

# ---------- 域1：抗血小板（AP，11 条） ----------
RULES += [
    {"id": "AP-01", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("scenario") == "ACS" and x.get("post_pci"),
     "action": "DAPT 维持 12 个月（阿司匹林 + P2Y12 抑制剂）。"},
    {"id": "AP-02", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("scenario") == "CCS" and x.get("post_pci"),
     "action": "DAPT 维持 6 个月。"},
    {"id": "AP-03", "domain": "抗血小板", "level": "审核级", "source": "CN-01",
     "cond": lambda x: x.get("tag_ir") and not x.get("tag_br"),
     "action": "高缺血风险且无高出血风险，可评估 DAPT 延长至 2~3 年。"},
    {"id": "AP-04", "domain": "抗血小板", "level": "审核级", "source": "CN-01",
     "cond": lambda x: (x.get("precis_dapt", 0) >= 25 and x.get("post_pci_months", 0) >= 3) or x.get("tag_br"),
     "action": "PRECISE-DAPT≥25 且术后≥3个月，或高出血风险，可评估缩短 DAPT、转单药抗血小板。"},
    {"id": "AP-05", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("dcb"),
     "action": "药物涂层球囊（DCB）治疗，DAPT 维持 6 个月。"},
    {"id": "AP-06", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("scenario") == "ACS" or x.get("tag_ir"),
     "action": "ACS 或高缺血风险，P2Y12 首选替格瑞洛；不能耐受/禁忌则用氯吡格雷。"},
    {"id": "AP-07", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("scenario") == "CCS" or x.get("ticagrelor_intolerant"),
     "action": "CCS 或替格瑞洛不耐受，P2Y12 用氯吡格雷。"},
    {"id": "AP-08", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("cyp2c19_loss"),
     "action": "氯吡格雷抵抗（CYP2C19 功能缺失），换用替格瑞洛。"},
    {"id": "AP-09", "domain": "抗血小板", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("aspirin_intolerant"),
     "action": "阿司匹林过敏/不耐受，用吲哚布芬替代。"},
    {"id": "AP-10", "domain": "抗血小板", "level": "常规", "source": "CN-02/CN-03",
     "cond": lambda x: x.get("dapt_expired") and x.get("no_new_ischemia"),
     "action": "DAPT 期满且无新发缺血事件，转单药抗血小板长期维持（阿司匹林或 P2Y12 单药）。"},
    {"id": "AP-11", "domain": "抗血小板", "level": "审核级", "source": "CN-03",
     "cond": lambda x: x.get("long_term_phase"),
     "action": "长期维持阶段，可选 P2Y12 抑制剂单药替代阿司匹林。"},
]

# ---------- 域2：调脂（LP，8 条） ----------
RULES += [
    {"id": "LP-01", "domain": "调脂", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("ascvd_risk") == "极高危",
     "action": "ASCVD 极高危，LDL-C 目标 <1.8 mmol/L 且较基线降幅 >50%。"},
    {"id": "LP-02", "domain": "调脂", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("ascvd_risk") == "超高危",
     "action": "ASCVD 超高危，LDL-C 目标 <1.4 mmol/L 且较基线降幅 >50%。"},
    {"id": "LP-03", "domain": "调脂", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("need_start_lipid"),
     "action": "需启动降脂，中等强度他汀起始（年龄≥75岁见 EL-01）。"},
    {"id": "LP-04", "domain": "调脂", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("statin_4_6w_not_goal"),
     "action": "中等强度他汀 4~6 周仍未达标，联合依折麦布（或他汀-依折麦布复方）。"},
    {"id": "LP-05", "domain": "调脂", "level": "审核级", "source": "CN-04",
     "cond": lambda x: x.get("statin_ezetimibe_not_goal"),
     "action": "他汀+依折麦布仍未达标，联合 PCSK9 抑制剂。"},
    {"id": "LP-06", "domain": "调脂", "level": "审核级", "source": "CN-04",
     "cond": lambda x: x.get("ascvd_risk") == "超高危" and (
         (x.get("on_statin") and (x.get("baseline_ldl") or 0) >= 2.6)
         or (not x.get("on_statin") and (x.get("baseline_ldl") or 0) >= 4.9)),
     "action": "超高危且基线 LDL-C 高（服他汀≥2.6 或未服≥4.9 mmol/L）预计难达标，可直接启动他汀 + PCSK9 抑制剂。"},
    {"id": "LP-07", "domain": "调脂", "level": "审核级", "source": "CN-04",
     "cond": lambda x: x.get("statin_intolerant"),
     "action": "他汀不耐受，换用依折麦布或 PCSK9 抑制剂。"},
    {"id": "LP-08", "domain": "调脂", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("need_start_lipid") or x.get("statin_4_6w_not_goal") or x.get("statin_ezetimibe_not_goal"),
     "action": "启动/调整降脂后，4~6 周复查血脂、肝酶、CK，达标后规律随访。"},
]

# ---------- 域3：抗缺血与心脏保护（IC，6 条） ----------
RULES += [
    {"id": "IC-01", "domain": "抗缺血", "level": "常规", "source": "CN-02/CN-06",
     "cond": lambda x: not x.get("beta_blocker_contra"),
     "action": "无禁忌（低血压/严重心动过缓/高度房室传导阻滞/急性心衰失代偿），β受体阻滞剂初始治疗（美托洛尔、比索洛尔）。"},
    {"id": "IC-02", "domain": "抗缺血", "level": "常规", "source": "CN-06",
     "cond": lambda x: not x.get("acei_contra"),
     "action": "无禁忌，长期使用 ACEI；干咳不耐受则改用 ARB。"},
    {"id": "IC-03", "domain": "抗缺血", "level": "审核级", "source": "CN-01/心衰指南",
     "cond": lambda x: x.get("hf") and x.get("lvef_reduced"),
     "action": "合并心衰且 LVEF 降低，评估「新四联」（ARNI/ACEI + β阻滞剂 + SGLT2i + 螺内酯）。"},
    {"id": "IC-04", "domain": "抗缺血", "level": "审核级", "source": "EN-01",
     "cond": lambda x: x.get("sinus_rhythm") and (x.get("lvef") or 999) < 40
             and (x.get("beta_blocker_contra") or x.get("rate_still_fast")),
     "action": "窦性心律、LVEF<40%、β阻滞剂禁忌或仍心率偏快，可加用伊伐布雷定（二线）。"},
    {"id": "IC-05", "domain": "抗缺血", "level": "常规", "source": "CN-06",
     "cond": lambda x: x.get("beta_blocker_intolerant") or x.get("angina_inadequate"),
     "action": "β阻滞剂不耐受或单药症状控制不佳，加用 CCB 或长效硝酸酯类。"},
    {"id": "IC-06", "domain": "抗缺血", "level": "审核级", "source": "EN-01",
     "cond": lambda x: x.get("residual_inflammation"),
     "action": "动脉粥样硬化性 CCS、残余炎症/事件风险高，可考虑低剂量秋水仙碱 0.5 mg qd。"},
]

# ---------- 域4：合并症用药协调（CM，12 条） ----------
def _cm07(x):
    """CM-07：房颤用 NOAC 且肾功能低于品种阈值"""
    if not x.get("on_noac"):
        return False
    t = x.get("noac_type")
    if t == "利伐沙班":
        return 15 <= (x.get("crcl") or 999) <= 49
    if t == "达比加群":
        return (x.get("crcl") or 999) < 30
    if t == "阿哌沙班":
        n = sum([x.get("age", 0) >= 80, (x.get("weight") or 999) <= 60, (x.get("scr") or 0) >= 133])
        return n >= 2
    return False


RULES += [
    {"id": "CM-01", "domain": "合并症", "level": "常规", "source": "CN-05",
     "cond": lambda x: x.get("af") and (
         (x.get("sex") == "男" and x.get("cha2ds2_vasc", 0) >= 2)
         or (x.get("sex") == "女" and x.get("cha2ds2_vasc", 0) >= 3)),
     "action": "合并房颤，CHA₂DS₂-VASc ≥2（男）/≥3（女），启动口服抗凝，首选 NOAC。"},
    {"id": "CM-02", "domain": "合并症", "level": "审核级", "source": "CN-01/CN-05",
     "cond": lambda x: x.get("af") and x.get("cha2ds2_vasc", 0) >= 2 and x.get("has_bled", 99) <= 2,
     "action": "合并房颤需抗凝+抗血小板，CHA₂DS₂-VASc≥2 且 HAS-BLED≤2：三联抗栓（DAPT+NOAC）1~6个月 → 双联（单抗+NOAC）至12个月。"},
    {"id": "CM-03", "domain": "合并症", "level": "审核级", "source": "CN-01",
     "cond": lambda x: x.get("af") and x.get("emergency_pci"),
     "action": "急诊 PCI 术后合并房颤，优先 DAPT，延迟 1~2 个月启动 NOAC。"},
    {"id": "CM-04", "domain": "合并症", "level": "审核级", "source": "EN-01/CN",
     "cond": lambda x: x.get("diabetes"),
     "action": "合并 2 型糖尿病 / ASCVD 高风险，优选 SGLT2i 或 GLP-1RA。"},
    {"id": "CM-05", "domain": "合并症", "level": "审核级", "source": "CN-01/说明书",
     "cond": lambda x: x.get("ckd") or (x.get("egfr") is not None and x.get("egfr") < 60),
     "action": "合并 CKD（eGFR 下降），抗栓、他汀等按肾功能调整；NOAC 评估减量或禁用（阈值见 CM-06/07）。"},
    {"id": "CM-06", "domain": "合并症", "level": "审核级", "source": "CN-08",
     "cond": lambda x: x.get("on_metformin") and (x.get("egfr") is not None and x.get("egfr") < 30),
     "action": "用二甲双胍且 eGFR<30，建议停用或换方案（慢性禁忌；与 JC-03 区分）。"},
    {"id": "CM-07", "domain": "合并症", "level": "审核级", "source": "CN-05",
     "cond": _cm07,
     "action": "房颤用 NOAC 且肾功能低于品种阈值：利伐沙班 CrCl 15~49 → 15 mg qd；达比加群 CrCl<30 → 禁用；阿哌沙班满足 2/3 项（≥80岁、≤60kg、Scr≥133 μmol/L）→ 2.5 mg bid。"},
    {"id": "CM-08", "domain": "合并症", "level": "常规", "source": "CN-02/CN-06",
     "cond": lambda x: x.get("asthma_copd"),
     "action": "哮喘/COPD 且需用 β受体阻滞剂，选高选择性 β1（美托洛尔/比索洛尔）；拦截非选择性品种。"},
    {"id": "CM-09", "domain": "合并症", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("gout_history") and x.get("dapt_expired"),
     "action": "痛风史且 DAPT 期满转单药，优选氯吡格雷；提示阿司匹林长期单药可升高尿酸。"},
    {"id": "CM-10", "domain": "合并症", "level": "常规", "source": "CN-01/CN-05",
     "cond": lambda x: x.get("stroke_tia_history"),
     "action": "既往缺血性卒中/TIA 史，标记高出血风险：复查频率提一档（≤1个月）；慎用三联；触发 HAS-BLED 复评。"},
    {"id": "CM-11", "domain": "合并症", "level": "常规", "source": "CN-02",
     "cond": lambda x: x.get("on_amiodarone"),
     "action": "长期用胺碘酮，每 6 个月查甲功（TSH±T4）；心悸/消瘦/畏寒随时提前复查。"},
    {"id": "CM-12", "domain": "合并症", "level": "常规", "source": "CN-07",
     "cond": lambda x: (x.get("hb") is not None and x.get("hb") < 100) and (x.get("post_pci") or x.get("on_antiplatelet")),
     "action": "基线 Hb<100 g/L 且仍需抗栓，强化监测：1 个月查血常规+粪隐血；纠正病因后复评。"},
]

# ---------- 域5：随访与监测（FU，3 条） ----------
RULES += [
    {"id": "FU-01", "domain": "随访", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("post_pci"),
     "action": "PCI 术后按 1/3/6/12 个月节点随访，查血脂、肝肾功能、血常规、凝血。"},
    {"id": "FU-02", "domain": "随访", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("post_pci_months") == 6,
     "action": "术后 6 个月复查 LDL-C 评估降脂达标情况。"},
    {"id": "FU-03", "domain": "随访", "level": "常规", "source": "CN-01",
     "cond": lambda x: x.get("on_dapt"),
     "action": "DAPT 用药期间关注出血征象（牙龈/皮肤/消化道），定期血常规。"},
]

# ---------- 域7：用药行为管理（AD，3 条） ----------
RULES += [
    {"id": "AD-01", "domain": "用药行为", "level": "常规", "source": "CN-01/CN-04",
     "cond": lambda x: x.get("miss_single_dose"),
     "action": "单次漏服抗血小板药/他汀，无需补双倍剂量，下一剂按原计划服用；记录漏服事件。"},
    {"id": "AD-02", "domain": "用药行为", "level": "审核级", "source": "CN-01/CN-07",
     "cond": lambda x: (x.get("self_stop_days") or 0) >= 3,
     "action": "自行停用抗血小板≥3天且无症状，立即恢复原方案；术后<12个月标记「事实性停药」，建议联系上级心内科确认。"},
    {"id": "AD-05", "domain": "用药行为", "level": "常规", "source": "CN-07",
     "cond": lambda x: x.get("blood_activating"),
     "action": "自服活血类中成药/鱼油/纳豆激酶，行出血风险宣教；建议停用无循证获益品种；纳入出血监测。"},
]

# ---------- 域8：外院信息不全（XJ，1 条常规；XJ-01 在红线库） ----------
RULES += [
    {"id": "XJ-02", "domain": "接诊信息", "level": "常规", "source": "CN-01",
     "cond": lambda x: not (x.get("surgery_date") and x.get("stent_type") and x.get("discharge_plan")),
     "action": "输出《信息补全清单》：手术医院+日期、支架类型与数量、出院方案、近期化验、出院小结。"},
]

# ---------- 域9：出血事件处理（CX，2 条常规；CX-04 在红线库） ----------
RULES += [
    {"id": "CX-02", "domain": "出血处理", "level": "常规", "source": "CN-07",
     "cond": lambda x: x.get("mild_bleed"),
     "action": "轻微出血（牙龈/瘀斑，无 Hb 下降），不停抗栓；局部处理+宣教；1~2 周复查血常规+粪隐血。"},
    {"id": "CX-05", "domain": "出血处理", "level": "常规", "source": "CN-07",
     "cond": lambda x: x.get("on_dapt") and (x.get("ulcer_bleed_history") or x.get("on_nsaid_steroid")),
     "action": "服 DAPT 且（消化道溃疡/出血史 或 同时用 NSAIDs/激素），输出「建议联合 PPI（泮托拉唑）」，列入随访监测。"},
]

# ---------- 域10：临时用药与检查干扰（JC，2 条） ----------
RULES += [
    {"id": "JC-01", "domain": "临时用药", "level": "常规", "source": "CN-07",
     "cond": lambda x: x.get("need_analgesic"),
     "action": "需用镇痛药，避免 NSAIDs 与抗栓长期合用；优先对乙酰氨基酚；必须用时最小剂量 ≤3~5 天 + PPI。"},
    {"id": "JC-03", "domain": "临时用药", "level": "常规", "source": "CN-08",
     "cond": lambda x: x.get("enhance_ct") and x.get("on_metformin"),
     "action": "拟行增强 CT/造影且用二甲双胍：eGFR<30 检查前 48h 停、检查后 48h 复查肾功能再恢复；≥30 不停。"},
]

# ---------- 域11：下转接续（XZ，1 条常规；XZ-03 在红线库） ----------
RULES += [
    {"id": "XZ-02", "domain": "下转衔接", "level": "常规", "source": "CN-01/CN-06",
     "cond": lambda x: x.get("referral_plan_confirmed"),
     "action": "上级方案下转执行确认后，生成接续监测计划：复查项目+时间点+红旗症状回执单。"},
]

# ---------- 域12：血压协同（WT，1 条） ----------
RULES += [
    {"id": "WT-01", "domain": "血压协同", "level": "常规", "source": "CN-06",
     "cond": lambda x: x.get("bp_high"),
     "action": "规范服药下血压仍 ≥140/90，核依从性后以 ACEI/ARB 为基础优化，最多三联；仍不达标触发难治性高血压转诊。"},
]

# ---------- 域13：老年人群（EL，3 条） ----------
RULES += [
    {"id": "EL-01", "domain": "老年", "level": "常规", "source": "CN-04",
     "cond": lambda x: x.get("tag_el") and (x.get("need_start_lipid") or x.get("statin_4_6w_not_goal")),
     "action": "年龄≥75岁且启动/调整他汀，一律中强度起始；4~6 周复查血脂+肝酶+CK 后评估。"},
    {"id": "EL-02", "domain": "老年", "level": "常规", "source": "CN-06",
     "cond": lambda x: (x.get("age", 0) >= 80) and x.get("bp_high"),
     "action": "年龄≥80岁且高血压，降压目标放宽至 <150/90；与 WT-01 冲突时优先本条。"},
    {"id": "EL-03", "domain": "老年", "level": "常规", "source": "CN-06",
     "cond": lambda x: x.get("tag_el") and x.get("diabetes"),
     "action": "年龄≥75岁且合并2型糖尿病，避免长效磺脲；优先 DPP-4i 或低剂量短效；低血糖宣教。"},
]

# ---------- 域14：ADR 实验室判读（LB，2 条常规；LB-02/04/05 在红线库） ----------
RULES += [
    {"id": "LB-01", "domain": "ADR判读", "level": "常规", "source": "CN-04/CN-06",
     "cond": lambda x: 1 <= (x.get("alt_ast_ratio") or 0) < 3,
     "action": "ALT/AST ≥1× 且 <3× 正常上限、无症状，他汀继续原剂量，4 周复查肝功能；无需停药/转诊。"},
    {"id": "LB-03", "domain": "ADR判读", "level": "审核级", "source": "CN-04",
     "cond": lambda x: 4 <= (x.get("ck_ratio") or 0) <= 10,
     "action": "CK 4~10× 正常上限且无症状，暂停他汀；复查 CK；评估症状后再启动。"},
]


# ================= 匹配引擎 =================
def resolve_conflicts(hit_ids):
    """规则间冲突消解（v3.2 第三部分第 6 条）"""
    if "EL-02" in hit_ids and "WT-01" in hit_ids:
        hit_ids.discard("WT-01")  # EL-02（≥80岁降压放宽）优先于 WT-01
    return hit_ids


def match(patient):
    tags = compute_tags(patient)
    ctx = {**patient, **tags}  # 合并：患者字段 + 人群标签

    hit_red = [r for r in REDLINES if r["cond"](ctx)]
    # 红线命中时，不输出常规建议（红线库 > 一切生成建议）
    hit_rules = [] if hit_red else [r for r in RULES if r["cond"](ctx)]

    if hit_rules:
        ids = resolve_conflicts({r["id"] for r in hit_rules})
        hit_rules = [r for r in hit_rules if r["id"] in ids]

    return {
        "tags": tags,
        "redlines": [{"id": r["id"], "name": r["name"], "action": r["action"]} for r in hit_red],
        "advices": [{"id": r["id"], "source": r["source"], "level": r["level"],
                     "action": r["action"]} for r in hit_rules],
    }


# ================= 内置演示 =================
if __name__ == "__main__":
    def _show(r):
        print("标签：", r["tags"])
        if r["redlines"]:
            for x in r["redlines"]:
                print(f"  [红线 {x['id']}] {x['name']}\n      → {x['action']}")
        else:
            print("红线：无")
            for x in r["advices"]:
                print(f"  [{x['id']}｜{x['level']}] {x['action']}  （出处 {x['source']}）")
            if not r["advices"]:
                print("  （无命中规则）")

    print("=" * 62)
    print("演示1：ACS、PCI术后8个月，患者想停抗血小板药 → 命中 RL-01 硬拦截")
    _show(match({"scenario": "ACS", "post_pci": True, "post_pci_months": 8,
                 "want_stop_antiplatelet": True,
                 "surgery_date": "2026-08-01", "stent_type": "药物洗脱支架×1",
                 "discharge_plan": "DAPT 12个月"}))

    print("\n" + "=" * 62)
    print("演示2：CCS、PCI术后，极高危复诊（无红线）→ 输出 DAPT 时长 + LDL 目标")
    _show(match({"scenario": "CCS", "post_pci": True, "post_pci_months": 2,
                 "ascvd_risk": "极高危", "age": 55, "on_dapt": True,
                 "surgery_date": "2026-08-01", "stent_type": "药物洗脱支架×1",
                 "discharge_plan": "DAPT 6个月"}))

    print("\n" + "=" * 62)
    print("演示3：ACS 术后 + 房颤 + 糖尿病 → 多规则联动（CM-01 抗凝、AP-06 首选替格瑞洛等）")
    _show(match({
        "scenario": "ACS", "post_pci": True, "post_pci_months": 1, "age": 62,
        "sex": "男", "af": True, "cha2ds2_vasc": 3, "has_bled": 2,
        "diabetes": True, "ascvd_risk": "超高危", "on_dapt": True,
        "surgery_date": "2026-09-10", "stent_type": "药物洗脱支架×2",
        "discharge_plan": "DAPT 12个月",
    }))