<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Lock, UserFilled } from '@element-plus/icons-vue'

const emit = defineEmits<{ (e: 'authenticated', user: any): void }>()

const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const displayName = ref('')
const loading = ref(false)
const error = ref('')

function switchMode(next: 'login' | 'register'): void {
  mode.value = next
  error.value = ''
}

async function submit(): Promise<void> {
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请填写用户名和密码'
    return
  }
  if (mode.value === 'register' && password.value !== confirmPassword.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  loading.value = true
  try {
    const resp = await fetch(`/api/auth/${mode.value}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({
        username: username.value.trim(),
        password: password.value,
        display_name: displayName.value.trim(),
      }),
    })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      error.value = data.error || `请求失败（${resp.status}）`
      return
    }
    ElMessage.success(mode.value === 'login' ? '登录成功' : '注册成功')
    emit('authenticated', data.user)
  } catch (e) {
    error.value = `无法连接服务器：${e instanceof Error ? e.message : String(e)}`
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-wrap">
    <section class="cover">
      <div class="identity"><img src="/pci.svg" alt="" width="40">PCI Med</div>
      <div>
        <h1>PCI 术后用药管理助手</h1>
        <p>面向基层医生的用药评估与指南问答</p>
      </div>
      <svg viewBox="0 0 500 320" aria-hidden="true">
        <defs>
          <linearGradient id="silk" x2="0.8" y2="1">
            <stop stop-color="#f1ffdf"/><stop offset=".46" stop-color="#5df4d9"/><stop offset="1" stop-color="#32accc"/>
          </linearGradient>
        </defs>
        <g fill="none" stroke="url(#silk)" stroke-width="1.15">
          <path v-for="n in 56" :key="n" :transform="`rotate(${n*.72-24} 250 157) translate(${n*.76-21} ${n*.45-12}) scale(${1-n*.003})`"
            d="M250 286 C203 249 70 161 113 76 C134 34 195 16 250 80 C313 8 386 44 395 109 C405 178 294 259 250 286Z" opacity=".64"/>
        </g>
        <path d="M0 163H181L198 144L216 177L245 98L266 212L285 151L295 163H500" stroke="#d7fff5" stroke-width="2" fill="none"/>
        <circle cx="332" cy="163" r="5" fill="#fff"/>
      </svg>
      <small>01　资料录入　　 02　用药核对　　 03　评估报告</small>
    </section>
    <section class="credentials">
      <h2>{{ mode === 'login' ? '医生登录' : '注册医生账号' }}</h2>
      <p>{{ mode === 'login' ? '登录后进入用药评估工作台' : '创建账号，开始首次评估' }}</p>
      <el-form label-position="top" class="auth-form" @submit.prevent="submit">
        <el-form-item label="用户名">
          <el-input v-model="username" size="large" :placeholder="mode === 'login' ? '请输入用户名' : '3–32 位中英文、数字或下划线'" autocomplete="username">
            <template #prefix><el-icon><UserFilled /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item v-if="mode === 'register'" label="姓名 / 科室（选填）">
          <el-input v-model="displayName" size="large" placeholder="用于报告复核医生抬头，可留空" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="password" size="large" type="password" show-password :placeholder="mode === 'login' ? '请输入密码' : '至少 6 位'" :autocomplete="mode === 'login' ? 'current-password' : 'new-password'">
            <template #prefix><el-icon><Lock /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item v-if="mode === 'register'" label="确认密码">
          <el-input v-model="confirmPassword" size="large" type="password" show-password placeholder="再次输入密码" autocomplete="new-password" />
        </el-form-item>

        <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon class="auth-error" />
        <el-button type="primary" size="large" class="auth-submit" :loading="loading" native-type="submit">
          {{ mode === 'login' ? '登录' : '注册并登录' }}
        </el-button>
      </el-form>

      <p class="auth-foot">
        {{ mode === 'login' ? '还没有账号？' : '已经有账号？' }}
        <button class="auth-link" @click="switchMode(mode === 'login' ? 'register' : 'login')">
          {{ mode === 'login' ? '注册医生账号' : '返回登录' }}
        </button>
      </p>
    <a href="/portal/" style="display:block;text-align:center;margin-top:20px;color:#00796f;font-weight:600">患者登录 →</a>
    </section>
  </div>
</template>
