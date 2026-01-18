<template>
  <div class="about-container">
    <el-card class="about-card">
      <template #header>
        <div class="card-header">
          <h2>关于智能客服系统</h2>
        </div>
      </template>
      
      <div class="about-content">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="系统名称">
            智能客服系统
          </el-descriptions-item>
          <el-descriptions-item label="版本">
            v1.0.0
          </el-descriptions-item>
          <el-descriptions-item label="技术栈">
            <el-tag>Vue 3</el-tag>
            <el-tag type="success">FastAPI</el-tag>
            <el-tag type="warning">LangChain</el-tag>
            <el-tag type="danger">LangGraph</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="功能特性">
            <ul class="feature-list">
              <li>多模态交互（文本、语音、图片）</li>
              <li>智能意图识别</li>
              <li>上下文理解</li>
              <li>知识库问答</li>
              <li>订单和产品查询</li>
              <li>实时流式响应</li>
            </ul>
          </el-descriptions-item>
          <el-descriptions-item label="开源协议">
            MIT License
          </el-descriptions-item>
        </el-descriptions>
        
        <div class="actions">
          <el-button type="primary" @click="router.push('/login')">开始使用</el-button>
          <el-button @click="router.push('/help')">查看帮助</el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<style scoped>
.about-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: #f5f7fa;
  padding: 20px;
}

.about-card {
  width: 100%;
  max-width: 800px;
}

.card-header h2 {
  margin: 0;
  text-align: center;
  color: #333;
}

.about-content {
  padding: 20px 0;
}

.feature-list {
  margin: 0;
  padding-left: 20px;
}

.feature-list li {
  margin: 8px 0;
}

.el-tag {
  margin-right: 8px;
  margin-bottom: 8px;
}

.actions {
  margin-top: 24px;
  display: flex;
  gap: 12px;
  justify-content: center;
}
</style>

