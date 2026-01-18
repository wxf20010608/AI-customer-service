<template>
  <div class="profile-container">
    <el-card class="profile-card">
      <template #header>
        <div class="card-header">
          <h2>个人资料</h2>
        </div>
      </template>
      
      <div class="profile-content">
        <div class="avatar-row">
          <el-avatar :size="96" :src="avatarUrl" class="avatar" @click="triggerAvatarUpload" />
          <div class="avatar-tip">点击头像更换</div>
          <input ref="avatarInput" type="file" accept="image/*" style="display:none" @change="onAvatarSelected" />
        </div>

        <el-form :model="form" :rules="rules" ref="formRef" label-width="90px" class="profile-form">
          <el-form-item label="用户名">
            <el-input v-model="username" disabled />
          </el-form-item>
          <el-form-item label="邮箱" prop="email">
            <el-input v-model="form.email" placeholder="请输入邮箱" clearable />
          </el-form-item>
          <el-form-item label="姓名">
            <el-input v-model="form.full_name" placeholder="请输入姓名" clearable />
          </el-form-item>
          <el-form-item label="手机号">
            <el-input v-model="form.phone" placeholder="请输入手机号" clearable />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="saving" @click="saveProfile">保存</el-button>
            <el-button @click="resetForm">重置</el-button>
            <el-button @click="router.push('/chat')">返回聊天</el-button>
            <el-button type="danger" @click="handleLogout">退出登录</el-button>
          </el-form-item>
        </el-form>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { ElMessage } from 'element-plus'
import * as userApi from '@/api/user'

const router = useRouter()
const userStore = useUserStore()
const formRef = ref()
const avatarInput = ref()
const saving = ref(false)
const uploadingAvatar = ref(false)

// 用户名固定，不允许修改
const username = computed(() => userStore.user?.username || '')

// 头像URL - 优先使用临时头像，否则使用store中的头像
const avatarUrl = computed(() => {
  // 如果有临时头像（刚上传但未保存），使用临时头像
  if (tempAvatar.value) {
    const separator = tempAvatar.value.includes('?') ? '&' : '?'
    return `${tempAvatar.value}${separator}t=${Date.now()}`
  }
  // 否则使用store中的头像
  return userStore.userAvatar
})

// 监听userStore.userAvatar的变化
watch(() => userStore.userAvatar, (newVal) => {
  console.log('userAvatar变化了:', newVal) // 调试日志
}, { immediate: true })

// 保存原始值，用于对比哪些字段被修改了
const originalForm = reactive({
  email: userStore.user?.email || '',
  full_name: userStore.user?.full_name || '',
  phone: userStore.user?.phone || '',
  avatar: userStore.user?.avatar || '' // 原始头像URL
})

// 临时头像URL（上传后但不保存到数据库）
const tempAvatar = ref('')

// 表单数据
const form = reactive({
  email: userStore.user?.email || '',
  full_name: userStore.user?.full_name || '',
  phone: userStore.user?.phone || ''
})

const rules = {
  email: [{ type: 'email', message: '邮箱格式不正确', trigger: 'blur' }]
}

const handleLogout = async () => {
  try {
    await userStore.logout()
    ElMessage.success('已退出登录')
    router.push('/login')
  } catch (error) {
    ElMessage.error('退出登录失败')
  }
}

const triggerAvatarUpload = () => {
  if (avatarInput.value) avatarInput.value.value = ''
  avatarInput.value?.click()
}

const onAvatarSelected = async (e) => {
  const file = e.target.files?.[0]
  if (!file) return
  
  // 验证文件类型
  if (!file.type.startsWith('image/')) {
    ElMessage.error('请选择图片文件')
    return
  }
  
  // 验证文件大小（限制为5MB）
  if (file.size > 5 * 1024 * 1024) {
    ElMessage.error('图片大小不能超过5MB')
    return
  }
  
  try {
    uploadingAvatar.value = true
    // 调用上传接口（不上传到数据库，只上传文件）
    const formData = new FormData()
    formData.append('file', file)
    const response = await userApi.uploadAvatar(formData)
    
    console.log('头像上传结果:', response) // 调试日志
    
    // 后端返回格式: { success: true, url: "...", message: "..." }
    let avatarUrl = null
    if (response && response.url) {
      avatarUrl = response.url
    } else if (response && response.data && response.data.url) {
      avatarUrl = response.data.url
    }
    
    if (avatarUrl) {
      // 保存临时头像URL（不上传到数据库，只在本地显示）
      tempAvatar.value = avatarUrl
      
      ElMessage.success('头像已上传，点击保存按钮保存到数据库')
    } else {
      ElMessage.error(response?.message || '头像上传失败')
    }
  } catch (err) {
    console.error('头像上传异常:', err)
    ElMessage.error('头像上传失败')
  } finally {
    uploadingAvatar.value = false
  }
}

// 刷新用户信息
const refreshUserInfo = async () => {
  try {
    const response = await userApi.getCurrentUser()
    console.log('获取用户信息响应:', response) // 调试日志
    
    // 后端 /auth/me 返回的是 UserResponse 对象（直接是用户对象，不是包装的）
    // 根据后端实现，response_model=UserResponse，所以直接返回用户对象
    let userData = null
    if (response && response.id) {
      // 直接是用户对象（UserResponse格式）
      userData = response
    } else if (response && response.data) {
      // 如果后端包装了，从data中获取
      userData = response.data.user || response.data
    } else if (response && response.user) {
      // 格式2: { user: {...} }
      userData = response.user
    }
    
    if (userData) {
      // 如果头像URL没有查询参数，添加时间戳确保刷新
      let avatarUrl = userData.avatar
      if (avatarUrl && !avatarUrl.includes('?')) {
        avatarUrl = `${avatarUrl}?t=${Date.now()}`
      } else if (avatarUrl) {
        // 如果已有查询参数，替换或追加时间戳
        avatarUrl = avatarUrl.split('?')[0] + `?t=${Date.now()}`
      }
      
      // 更新store中的用户信息，保持用户名不变
      userStore.user = {
        ...userStore.user,
        ...userData,
        avatar: avatarUrl || userData.avatar, // 使用带时间戳的头像URL
        username: userStore.user?.username || userData.username // 确保用户名不被修改
      }
      localStorage.setItem('user', JSON.stringify(userStore.user))
      
      console.log('用户信息已更新:', userStore.user) // 调试日志
      
      // 更新原始值和表单值
      originalForm.email = userStore.user.email || ''
      originalForm.full_name = userStore.user.full_name || ''
      originalForm.phone = userStore.user.phone || ''
      form.email = userStore.user.email || ''
      form.full_name = userStore.user.full_name || ''
      form.phone = userStore.user.phone || ''
    }
  } catch (error) {
    console.error('刷新用户信息失败:', error)
  }
}

const saveProfile = async () => {
  if (!userStore.user) {
    ElMessage.warning('请先登录')
    return
  }
  
  // 验证表单
  if (formRef.value) {
    try {
      await formRef.value.validate()
    } catch (error) {
      return
    }
  }
  
  try {
    saving.value = true
    
    // 只发送修改后的字段
    const updateData = {}
    
    if (form.email !== originalForm.email) {
      updateData.email = form.email || null
    }
    
    if (form.full_name !== originalForm.full_name) {
      updateData.full_name = form.full_name || null
    }
    
    if (form.phone !== originalForm.phone) {
      updateData.phone = form.phone || null
    }
    
    // 如果有临时头像（新上传的头像），保存到数据库
    if (tempAvatar.value) {
      updateData.avatar = tempAvatar.value
    }
    
    // 如果没有修改任何字段，提示用户
    if (Object.keys(updateData).length === 0) {
      ElMessage.info('没有需要保存的修改')
      return
    }
    
    const res = await userStore.updateProfile(updateData)
    if (res.success) {
      // 更新成功后，更新原始值
      Object.keys(updateData).forEach(key => {
        if (key !== 'avatar') {
          originalForm[key] = form[key]
        }
      })
      
      // 如果保存了头像，更新原始头像并清除临时头像
      if (updateData.avatar) {
        originalForm.avatar = updateData.avatar
        tempAvatar.value = '' // 清除临时头像
      }
      
      // 重新获取用户信息以确保同步
      await refreshUserInfo()
      ElMessage.success('资料已保存')
    } else {
      ElMessage.error(res.message || '保存失败')
    }
  } catch (error) {
    console.error('保存资料失败:', error)
    ElMessage.error('保存失败，请重试')
  } finally {
    saving.value = false
  }
}

const resetForm = () => {
  form.email = originalForm.email
  form.full_name = originalForm.full_name
  form.phone = originalForm.phone
  // 清除临时头像（恢复到原始头像）
  tempAvatar.value = ''
}
</script>

<style scoped>
.profile-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: #f5f7fa;
  padding: 20px;
}

.profile-card {
  width: 100%;
  max-width: 600px;
}

.card-header h2 {
  margin: 0;
  text-align: center;
  color: #333;
}

.profile-content {
  padding: 20px 0;
}

.avatar-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.avatar {
  cursor: pointer;
}

.avatar-tip {
  color: #909399;
  font-size: 12px;
}

.profile-form {
  max-width: 480px;
  margin: 0 auto;
}

.actions {
  margin-top: 24px;
  display: flex;
  gap: 12px;
  justify-content: center;
}
</style>

