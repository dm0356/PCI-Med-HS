/**
 * 多图合并逻辑测试（不依赖浏览器 / 不调用后端）
 *
 * 运行：
 *   cd frontend
 *   npm run test:merge
 *
 * 需要 Node 22.18+（内置 TypeScript type stripping）。
 */
import assert from 'node:assert/strict'
import { mergeOcrResults } from '../src/ocr.ts'

const source = (item, value, unit, flag = 'normal') => ({
  item,
  value,
  unit,
  ref_range: '',
  flag,
})

const field = (name, label, value, kind = 'number', unit = '') => ({
  field: name,
  label,
  kind,
  card: '测试',
  value,
  unit,
  sources: [source(label, String(value), unit)],
  note: '',
})

const imageA = {
  index: 0,
  name: 'a.jpg',
  result: {
    items: [{}, {}],
    fields: [
      field('potassium', '血钾', 6.5, 'number', 'mmol/L'),
      field('hb', '血红蛋白', 65, 'number', 'g/L'),
    ],
    unmatched: [{ item: '白细胞', value: '6.8', unit: '', ref_range: '', flag: 'normal', reason: '未收录' }],
    warnings: ['w1'],
  },
}

const imageB = {
  index: 1,
  name: 'b.jpg',
  result: {
    items: [{}],
    fields: [
      field('potassium', '血钾', 4.2, 'number', 'mmol/L'),
      field('hb', '血红蛋白', 65, 'number', 'g/L'),
      field('sodium', '血钠', 118, 'number', 'mmol/L'),
    ],
    unmatched: [{ item: '白细胞', value: '6.8', unit: '', ref_range: '', flag: 'normal', reason: '未收录' }],
    warnings: ['w1', 'w2'],
  },
}

const merged = mergeOcrResults([imageA, imageB])

// 1) 同字段不同值：两条都保留，且都标冲突
const potassium = merged.fields.filter((row) => row.field === 'potassium')
assert.equal(potassium.length, 2)
assert.ok(potassium.every((row) => row.conflict))
assert.deepEqual(potassium.map((row) => row.imageIndexes), [[0], [1]])

// 2) 同字段同值：合并成一条，来源覆盖两张图
const hb = merged.fields.find((row) => row.field === 'hb')
assert.ok(hb)
assert.equal(hb.conflict, false)
assert.deepEqual(hb.imageIndexes, [0, 1])

// 3) 新字段正常保留
const sodium = merged.fields.find((row) => row.field === 'sodium')
assert.ok(sodium)
assert.deepEqual(sodium.imageIndexes, [1])

// 4) warnings / unmatched 按内容去重并合并图片编号
assert.deepEqual(merged.warnings, ['图1、图2：w1', '图2：w2'])
assert.equal(merged.unmatched.length, 1)
assert.deepEqual(merged.unmatched[0].imageIndexes, [0, 1])

// 5) 识别项次数
assert.equal(merged.itemCount, 3)

console.log('merge tests passed')
