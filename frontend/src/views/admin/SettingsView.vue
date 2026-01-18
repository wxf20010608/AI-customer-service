<template>
  <div class="settings">
    <h1>系统设置</h1>
    <el-form :model="settings" label-width="120px" style="max-width: 600px;">
      <el-form-item label="系统名称">
        <el-input v-model="settings.systemName" />
      </el-form-item>
      <el-form-item label="客服欢迎语">
        <el-input v-model="settings.welcomeMessage" type="textarea" />
      </el-form-item>
      <el-form-item label="最大对话轮数">
        <el-input-number v-model="settings.maxRounds" :min="1" :max="100" />
      </el-form-item>
      <el-form-item label="AI模型">
        <el-select v-model="settings.aiModel" style="width: 100%;">
          <el-option label="GPT-3.5" value="gpt-3.5" />
          <el-option label="GPT-4" value="gpt-4" />
          <el-option label="本地模型" value="local" />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="saveSettings">保存设置</el-button>
      </el-form-item>
    </el-form>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'

const settings = ref({
  systemName: '智能客服系统',
  welcomeMessage: '您好！我是智能客服助手，有什么可以帮助您的吗？',
  maxRounds: 10,
  aiModel: 'local'
})

onMounted(() => {
  // TODO: 从API获取系统设置
})

const saveSettings = () => {
  // TODO: 保存设置到API
  ElMessage.success('设置保存成功')
}
</script>

<style scoped>
.settings h1 {
  margin-bottom: 20px;
}
</style>

