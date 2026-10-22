# -*- coding: utf-8 -*-
"""
PCI 术后用药管理助手 —— 端到端问答（RAG 检索 + DeepSeek 生成）
运行前先装依赖：pip install openai
"""
import sys
from pathlib import Path

from FlagEmbedding import BGEM3FlagModel
import chromadb

BASE = Path(__file__).parent


# ---------- 1. 读 .env ----------
def load_env():
    env = {}
    p = BASE / ".env"
    if not p.exists():
        return env
    with open(p, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env()
API_KEY = ENV.get("DEEPSEEK_API_KEY", "")
if not API_KEY:
    print("❌ 没读到 DEEPSEEK_API_KEY，请检查 backend/.env 是否填好，格式：DEEPSEEK_API_KEY=sk-xxx")
    sys.exit(1)


# ---------- 2. 加载向量模型 ----------
MODEL_DIR = BASE / "models" / "bge-m3"
print("加载向量模型 bge-m3 ...（约几十秒，稍等）")
model = BGEM3FlagModel(str(MODEL_DIR), use_fp16=False, devices="cpu")


# ---------- 3. 加载向量库 ----------
DB_DIR = BASE / "vector_db"
client = chromadb.PersistentClient(path=str(DB_DIR))
collection = client.get_collection("pci_med_guidelines")
print(f"向量库就绪，共 {collection.count()} 条知识块")


# ---------- 4. 检索 ----------
K = 4  # 每次召回 4 个片段


def retrieve(question):
    emb = model.encode([question], batch_size=1, max_length=512)["dense_vecs"]
    res = collection.query(query_embeddings=emb.tolist(), n_results=K)
    docs = res["documents"][0]
    metas = res["metadatas"][0]
    return docs, metas


# ---------- 5. 调 DeepSeek ----------
from openai import OpenAI

llm = OpenAI(api_key=API_KEY, base_url="https://api.deepseek.com")
MODEL = "deepseek-v4-pro"

SYSTEM_PROMPT = """你是「PCI 术后长期用药管理助手」，服务于基层医院复诊场景，辅助医生给出冠心病 PCI 术后患者的用药建议。

你必须严格遵守：
1. 只依据下面提供的【指南片段】作答，不要编造指南里没有的内容；知识不足就明说"指南片段中未覆盖"。
2. 遇到这些红线情况：疑似急性心梗、活动性大出血/黑便、急性心衰、严重过敏、晕厥、血压异常危象等，必须第一句就提示"建议立即转诊/急诊"，不要给常规用药建议。
3. 回答结构清晰：先给结论，再给依据，并标注每条依据来自哪个【片段编号】。
4. 提到具体药物时，同时给出关键监测项（如 INR、肌酶、血压、心率、出血征象等）。
5. 语言给医生看，专业、简洁，不要客套废话。"""


def build_prompt(question, docs, metas):
    parts = []
    for i, (d, m) in enumerate(zip(docs, metas), 1):
        src = m.get("source_file", "未知来源")
        parts.append(f"[片段{i}｜来源:{src}]\n{d}")
    context = "\n\n".join(parts)
    prompt = f"【指南片段】\n{context}\n\n【医生提问】\n{question}\n\n请给出用药建议并标注来源。"
    return prompt


def ask(question):
    docs, metas = retrieve(question)
    prompt = build_prompt(question, docs, metas)
    try:
        resp = llm.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            stream=False,
        )
        answer = resp.choices[0].message.content
    except Exception as e:
        answer = f"调用 DeepSeek 出错：{e}"
    return answer, metas


# ---------- 6. 交互 ----------
print("\n===== PCI 术后用药管理助手（输入 exit 退出）=====")
while True:
    q = input("\n请输入患者情况或用药问题：\n> ").strip()
    if not q:
        continue
    if q.lower() in ("exit", "quit", "退出"):
        break
    print("\n正在检索并生成...")
    answer, metas = ask(q)
    print("\n" + "=" * 50)
    print(answer)
    print("-" * 50)
    print("溯源（本次召回的指南）：")
    seen = set()
    for m in metas:
        src = m.get("source_file", "未知来源")
        if src not in seen:
            seen.add(src)
            print(f"  · {src}")
    print("=" * 50)