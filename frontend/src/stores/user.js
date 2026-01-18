/**
 * 用户Store - 状态管理
 * 负责管理用户状态，调用API与后端交互
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as userApi from '@/api/user'

export const useUserStore = defineStore('user', () => {
  // ========== 状态定义 ==========
  const user = ref(null)
  const token = ref('')
  const isAuthenticated = ref(false)
  const isLoading = ref(false)

  // ========== 计算属性 ==========
  const userRole = computed(() => user.value?.role || 'customer')
  const userName = computed(() => user.value?.username || user.value?.full_name || '游客')
  const userAvatar = computed(() => {
    const avatar = user.value?.avatar
    if (!avatar || avatar === 'null' || avatar === 'undefined') {
      return '/default-avatar.png'
    }
    // 如果URL不是以http开头，确保是正确的相对路径
    if (avatar.startsWith('http') || avatar.startsWith('/')) {
      return avatar
    }
    // 如果是相对路径但缺少前导斜杠，添加它
    return `/${avatar}`
  })
  const isAdmin = computed(() => user.value?.role === 'admin')
  const isAgent = computed(() => user.value?.role === 'agent')
  const isCustomer = computed(() => user.value?.role === 'customer')

  // ========== 方法定义 ==========
  
  /**
   * 用户登录
   * @param {string} username - 用户名
   * @param {string} password - 密码
   */
  const login = async (username, password) => {
    isLoading.value = true
    
    try {
      const response = await userApi.login({ username, password })
      
      // API响应格式: { success: true, message: "登录成功", data: { user: {...}, access_token: "...", refresh_token: "..." } }
      if (response.success && response.data) {
        const { access_token, user: userData } = response.data
        
        // 保存token和用户信息
        token.value = access_token
        user.value = userData
        isAuthenticated.value = true
        
        // 保存到localStorage
        localStorage.setItem('token', access_token)
        localStorage.setItem('user', JSON.stringify(userData))
        
        return { success: true }
      } else {
        return { 
          success: false, 
          message: response.message || '登录失败' 
        }
      }
    } catch (error) {
      console.error('登录失败:', error)
      return { 
        success: false, 
        message: error.response?.data?.detail || '登录失败' 
      }
    } finally {
      isLoading.value = false
    }
  }

  /**
   * 用户注册
   * @param {Object} userData - 注册数据
   */
  const register = async (userData) => {
    isLoading.value = true
    
    try {
      const response = await userApi.register(userData)
      
      // 注册成功，但不自动登录
      return { success: true, data: response }
    } catch (error) {
      console.error('注册失败:', error)
      return { 
        success: false, 
        message: error.response?.data?.detail || '注册失败' 
      }
    } finally {
      isLoading.value = false
    }
  }

  /**
   * 用户登出
   */
  const logout = async () => {
    try {
      // 如果有token，调用后端登出接口
      if (token.value) {
        await userApi.logout()
      }
    } catch (error) {
      console.error('登出请求失败:', error)
    } finally {
      // 清空本地状态
      user.value = null
      token.value = ''
      isAuthenticated.value = false
      
      // 清空localStorage
      localStorage.removeItem('token')
      localStorage.removeItem('user')
    }
  }

  /**
   * 检查认证状态
   */
  const checkAuth = async () => {
    // 从localStorage恢复状态
    const savedToken = localStorage.getItem('token')
    const savedUser = localStorage.getItem('user')
    
    if (savedToken && savedUser) {
      try {
        token.value = savedToken
        user.value = JSON.parse(savedUser)
        isAuthenticated.value = true
        
        // 验证token是否仍然有效
        await userApi.getCurrentUser()
        
      } catch (error) {
        console.error('Token验证失败:', error)
        // Token无效，清空状态
        await logout()
      }
    }
  }

  /**
   * 更新用户资料
   * @param {Object} profileData - 更新数据
   */
  const updateProfile = async (profileData) => {
    if (!user.value) return { success: false, message: '用户未登录' }
    
    isLoading.value = true
    
    try {
      const response = await userApi.updateProfile(user.value.id, profileData)
      
      // 后端返回的是UserResponse对象，直接更新用户信息
      if (response) {
        // 更新本地用户信息，保持username不变
        user.value = { 
          ...user.value, 
          ...response,
          username: user.value.username // 确保用户名不被修改
        }
        localStorage.setItem('user', JSON.stringify(user.value))
        
        return { success: true, data: response }
      }
      
      return { success: false, message: '更新失败：响应数据为空' }
    } catch (error) {
      console.error('更新资料失败:', error)
      return { 
        success: false, 
        message: error.response?.data?.detail || error.message || '更新失败' 
      }
    } finally {
      isLoading.value = false
    }
  }

  /**
   * 修改密码
   * @param {string} oldPassword - 旧密码
   * @param {string} newPassword - 新密码
   */
  const changePassword = async (oldPassword, newPassword) => {
    isLoading.value = true
    
    try {
      await userApi.changePassword({
        old_password: oldPassword,
        new_password: newPassword
      })
      
      return { success: true }
    } catch (error) {
      console.error('修改密码失败:', error)
      return { 
        success: false, 
        message: error.response?.data?.detail || '修改密码失败' 
      }
    } finally {
      isLoading.value = false
    }
  }

  /**
   * 上传头像
   * @param {File} file - 头像文件
   */
  const uploadAvatar = async (file) => {
    if (!user.value) return { success: false, message: '用户未登录' }
    
    isLoading.value = true
    
    try {
      const formData = new FormData()
      formData.append('file', file)
      
      const response = await userApi.uploadAvatar(formData)
      
      console.log('头像上传响应:', response) // 调试日志
      
      // 后端返回格式: { success: true, url: "...", message: "..." }
      let avatarUrl = null
      if (response && response.url) {
        avatarUrl = response.url
      } else if (response && response.data && response.data.url) {
        avatarUrl = response.data.url
      }
      
      if (avatarUrl) {
        // 如果URL中没有查询参数，添加时间戳防缓存
        // 如果已经有查询参数，追加时间戳
        const separator = avatarUrl.includes('?') ? '&' : '?'
        const avatarUrlWithTimestamp = `${avatarUrl}${separator}t=${Date.now()}`
        
        // 更新用户头像 - 确保响应式更新
        // 使用响应式API确保Vue能检测到变化
        if (!user.value) {
          user.value = { avatar: avatarUrlWithTimestamp }
        } else {
          // 直接更新avatar属性，确保响应式系统能检测到
          user.value.avatar = avatarUrlWithTimestamp
        }
        
        // 同时更新localStorage
        const updatedUser = { ...user.value }
        localStorage.setItem('user', JSON.stringify(updatedUser))
        
        console.log('头像已更新到store:', avatarUrlWithTimestamp) // 调试日志
        console.log('当前user对象:', user.value) // 调试日志
        console.log('userAvatar计算属性值:', userAvatar.value) // 调试日志
        
        return { success: true, url: avatarUrlWithTimestamp }
      }
      
      return { success: false, message: '上传失败：响应数据格式错误' }
    } catch (error) {
      console.error('上传头像失败:', error)
      return { 
        success: false, 
        message: error.response?.data?.detail || error.message || '上传失败' 
      }
    } finally {
      isLoading.value = false
    }
  }

  // ========== 返回 ==========
  return {
    // 状态
    user,
    token,
    isAuthenticated,
    isLoading,
    
    // 计算属性
    userRole,
    userName,
    userAvatar,
    isAdmin,
    isAgent,
    isCustomer,
    
    // 方法
    login,
    register,
    logout,
    checkAuth,
    updateProfile,
    changePassword,
    uploadAvatar
  }
})