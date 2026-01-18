/**
 * API请求统一管理
 * 负责所有与后端的交互
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

// 创建axios实例
const request = axios.create({
  baseURL: '/api/v1',  // 使用代理路径
  timeout: 120000,  // 增加到120秒，图片处理需要更长时间
  headers: {
    'Content-Type': 'application/json'
  }
})

// 请求拦截器
request.interceptors.request.use(
  config => {
    // 从localStorage获取token
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  error => {
    console.error('请求错误:', error)
    return Promise.reject(error)
  }
)

// 响应拦截器
request.interceptors.response.use(
  response => {
    return response.data
  },
  error => {
    // 对于登录和注册接口，不在拦截器中显示错误，让页面组件自己处理
    const isAuthRequest = error.config?.url?.includes('/auth/login') || 
                         error.config?.url?.includes('/auth/register')
    
    if (!isAuthRequest) {
      // 统一错误处理（非登录注册请求）
      const message = error.response?.data?.detail || error.message || '请求失败'
      
      // 根据状态码处理
      if (error.response?.status === 401) {
        // 友好提示，不强制跳转登录页
        ElMessage.warning('未登录或登录已过期，请先登录后再操作')
        // 可选择清理本地凭证，避免后续请求反复401
        localStorage.removeItem('token')
        localStorage.removeItem('user')
        // 不做强制跳转，由页面根据需要自行引导
      } else if (error.response?.status === 403) {
        ElMessage.error('没有权限访问')
      } else if (error.response?.status === 404) {
        ElMessage.error('请求的资源不存在')
      } else if (error.response?.status >= 500) {
        ElMessage.error('服务器错误，请稍后重试')
      } else {
        ElMessage.error(message)
      }
    }
    
    return Promise.reject(error)
  }
)

export default request
