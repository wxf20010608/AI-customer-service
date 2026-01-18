<template>
  <div id="app">
    <router-view />
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useChatStore } from './stores/chat'
import { useUserStore } from './stores/user'

const chatStore = useChatStore()
const userStore = useUserStore()

onMounted(() => {
  // 初始化应用（不阻塞页面渲染）
  initApp().catch(error => {
    console.error('❌ 应用初始化失败:', error)
    // 即使初始化失败，也允许页面正常渲染
  })
})

const initApp = async () => {
  try {
    console.log('🚀 开始初始化应用...')
    // 检查用户登录状态（不阻塞页面）
    try {
      await userStore.checkAuth()
      console.log('✅ 用户认证检查完成')
    } catch (authError) {
      console.warn('⚠️ 用户认证检查失败（继续加载页面）:', authError)
    }
    
    // 初始化聊天连接（不阻塞页面）
    try {
      // 只在需要时初始化连接（避免重复初始化）
      if (!chatStore.sessionId) {
        await chatStore.initializeConnection()
        console.log('✅ 聊天连接初始化完成')
      } else {
        console.log('✅ 已存在session_id，跳过初始化')
      }
    } catch (connectionError) {
      console.warn('⚠️ 聊天连接初始化失败（继续加载页面）:', connectionError)
    }
    
    console.log('🎉 智能客服系统初始化完成')
  } catch (error) {
    console.error('❌ 应用初始化失败:', error)
    // 即使出错也不抛出，允许页面正常渲染
  }
}
</script>

<style>
#app {
  font-family: 'Helvetica Neue', Helvetica, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', '微软雅黑', Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  height: 100vh;
  margin: 0;
  padding: 0;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  padding: 0;
  background-color: #f5f7fa;
}

/* 滚动条样式 */
::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 3px;
}

::-webkit-scrollbar-thumb {
  background: #c1c1c1;
  border-radius: 3px;
}

::-webkit-scrollbar-thumb:hover {
  background: #a8a8a8;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .el-container {
    flex-direction: column;
  }
  
  .el-aside {
    width: 100% !important;
    height: auto !important;
  }
}
</style>
