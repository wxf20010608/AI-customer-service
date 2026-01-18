<template>
  <div class="help-container">
    <el-card class="help-card">
      <template #header>
        <div class="card-header">
          <h2>帮助中心</h2>
        </div>
      </template>
      
      <div class="help-content">
        <el-collapse v-model="activeNames" accordion>
          <el-collapse-item title="如何开始使用？" name="1">
            <ol>
              <li>注册账号或使用测试账号登录</li>
              <li>进入聊天界面</li>
              <li>输入您的问题或需求</li>
              <li>智能客服会智能识别您的意图并提供帮助</li>
            </ol>
          </el-collapse-item>
          
          <el-collapse-item title="支持哪些交互方式？" name="2">
            <ul>
              <li><strong>文本输入</strong>：直接在输入框中输入问题</li>
              <li><strong>语音输入</strong>：点击语音按钮进行语音对话</li>
              <li><strong>图片上传</strong>：上传图片进行图像识别</li>
            </ul>
          </el-collapse-item>
          
          <el-collapse-item title="智能客服能做什么？" name="3">
            <ul>
              <li>回答常见问题</li>
              <li>查询订单状态</li>
              <li>推荐产品信息</li>
              <li>处理售后问题</li>
              <li>提供使用指导</li>
            </ul>
          </el-collapse-item>
          
          <el-collapse-item title="如何获得更好的回答？" name="4">
            <ol>
              <li>清晰描述您的问题</li>
              <li>提供必要的上下文信息</li>
              <li>使用准确的关键词</li>
              <li>如需查询订单，提供订单号</li>
            </ol>
          </el-collapse-item>
          
          <el-collapse-item title="遇到问题怎么办？" name="5">
            <p>如果智能客服无法解决您的问题，您可以：</p>
            <ul>
              <li>尝试换一种方式描述问题</li>
              <li>联系人工客服</li>
              <li>发送邮件至：support@example.com</li>
              <li>查看常见问题文档</li>
            </ul>
          </el-collapse-item>
        </el-collapse>
        
        <div class="actions">
          <el-button 
            type="primary" 
            @click="handleStartChat"
            :loading="isNavigating"
          >
            开始使用
          </el-button>
          <el-button @click="router.push('/about')">关于系统</el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

const router = useRouter()
const activeNames = ref(['1'])
const isNavigating = ref(false)

const handleStartChat = async () => {
  try {
    isNavigating.value = true
    console.log('🚀 开始跳转到聊天页面...')
    
    // 先尝试导航，如果失败会抛出错误
    await router.push('/chat')
    console.log('✅ 成功跳转到聊天页面')
  } catch (error) {
    console.error('❌ 跳转到聊天页面失败:', error)
    ElMessage.error('页面跳转失败，请刷新页面重试')
  } finally {
    // 延迟一下，确保导航完成
    setTimeout(() => {
      isNavigating.value = false
    }, 500)
  }
}
</script>

<style scoped>
.help-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: #f5f7fa;
  padding: 20px;
}

.help-card {
  width: 100%;
  max-width: 900px;
}

.card-header h2 {
  margin: 0;
  text-align: center;
  color: #333;
}

.help-content {
  padding: 20px 0;
}

.el-collapse {
  border: none;
}

ol, ul {
  padding-left: 24px;
}

li {
  margin: 8px 0;
  line-height: 1.6;
}

.actions {
  margin-top: 32px;
  display: flex;
  gap: 12px;
  justify-content: center;
}
</style>

