/**
 * 聊天相关API
 * 负责与后端聊天接口交互
 */
import request from './index'

/**
 * 创建新会话
 */
export function createSession() {
  return request({
    url: '/chat/sessions/new',
    method: 'get'
  })
}

/**
 * 发送文本消息
 * @param {Object} data - 消息数据
 * @param {string} data.message - 消息内容
 * @param {string} data.session_id - 会话ID
 * @param {number} data.user_id - 用户ID（可选）
 */
export function sendMessage(data) {
  return request({
    url: '/chat/send',
    method: 'post',
    data
  })
}

/**
 * 发送文本消息（流式响应）
 * @param {Object} data - 消息数据
 * @param {string} data.message - 消息内容
 * @param {string} data.session_id - 会话ID
 * @param {number} data.user_id - 用户ID（可选）
 * @param {Function} onChunk - 接收数据块的回调函数
 */
export async function sendMessageStream(data, onChunk) {
  // 使用代理路径，与vite.config.js中的代理配置一致
  const baseURL = '/api/v1'
  const token = localStorage.getItem('token')
  
  const response = await fetch(`${baseURL}/chat/send-stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token && { 'Authorization': `Bearer ${token}` })
    },
    body: JSON.stringify(data)
  })
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`)
  }
  
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || '' // 保留最后一个不完整的行
    
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const jsonStr = line.slice(6) // 移除 'data: ' 前缀
          const chunk = JSON.parse(jsonStr)
          onChunk(chunk)
        } catch (e) {
          console.error('解析流式数据失败:', e, line)
        }
      }
    }
  }
  
  // 处理剩余的buffer
  if (buffer && buffer.startsWith('data: ')) {
    try {
      const jsonStr = buffer.slice(6)
      const chunk = JSON.parse(jsonStr)
      onChunk(chunk)
    } catch (e) {
      console.error('解析流式数据失败:', e, buffer)
    }
  }
}

/**
 * 发送文件消息
 * @param {FormData} formData - 包含文件的表单数据
 */
export function sendFileMessage(formData) {
  return request({
    url: '/chat/upload-and-chat',
    method: 'post',
    data: formData,
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  })
}

/**
 * 获取对话列表
 * @param {Object} params - 查询参数
 * @param {number} params.user_id - 用户ID（可选）
 * @param {number} params.limit - 每页数量
 * @param {number} params.offset - 偏移量
 */
export function listConversations(params = {}) {
  return request({
    url: '/chat/conversations',
    method: 'get',
    params
  })
}

/**
 * 获取对话详情
 * @param {string} sessionId - 会话ID
 */
export function getConversation(sessionId) {
  return request({
    url: `/chat/conversations/${sessionId}`,
    method: 'get'
  })
}

/**
 * 获取对话消息列表
 * @param {string} sessionId - 会话ID
 * @param {Object} params - 查询参数
 * @param {number} params.limit - 每页数量
 * @param {number} params.offset - 偏移量
 */
export function getConversationMessages(sessionId, params = {}) {
  return request({
    url: `/chat/conversations/${sessionId}/messages`,
    method: 'get',
    params
  })
}

/**
 * 删除对话
 * @param {string} sessionId - 会话ID
 */
export function deleteConversation(sessionId) {
  return request({
    url: `/chat/conversations/${sessionId}`,
    method: 'delete'
  })
}

/**
 * 关闭对话
 * @param {string} sessionId - 会话ID
 */
export function closeConversation(sessionId) {
  return request({
    url: `/chat/conversations/${sessionId}/close`,
    method: 'post'
  })
}

/**
 * 提交反馈
 * @param {string} sessionId - 会话ID
 * @param {Object} data - 反馈数据
 * @param {number} data.rating - 评分(1-5)
 * @param {string} data.comment - 评论（可选）
 */
export function submitFeedback(sessionId, data) {
  return request({
    url: `/chat/conversations/${sessionId}/feedback`,
    method: 'post',
    data
  })
}

/**
 * 获取可用意图列表（后端统一管理）
 */
export function getIntents() {
  return request({
    url: '/chat/intents',
    method: 'get'
  })
}

/**
 * 获取快捷操作列表（后端统一管理）
 */
export function getQuickActions() {
  return request({
    url: '/chat/quick-actions',
    method: 'get'
  })
}

/**
 * 撤回消息
 * @param {string} sessionId - 会话ID
 * @param {number} messageId - 消息ID
 */
export function recallMessage(sessionId, messageId) {
  return request({
    url: `/chat/messages/${messageId}/recall`,
    method: 'post',
    data: {
      session_id: sessionId
    }
  })
}

/**
 * 上传文件
 * @param {FormData} formData - 包含文件的表单数据
 */
export function uploadFile(formData) {
  return request({
    url: '/upload/file',
    method: 'post',
    data: formData,
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  })
}

/**
 * 上传音频文件
 * @param {FormData} formData - 包含音频文件的表单数据
 */
export function uploadAudio(formData) {
  return request({
    url: '/upload/audio',
    method: 'post',
    data: formData,
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  })
}

/**
 * 通过URL识别语音内容
 * @param {string} audioUrl - 音频文件URL
 */
export function recognizeAudioFromUrl(audioUrl) {
  return request({
    url: '/upload/recognize-audio',
    method: 'post',
    data: { audio_url: audioUrl }
  })
}

/**
 * 上传图片文件
 * @param {FormData} formData - 包含图片文件的表单数据
 */
export function uploadImage(formData) {
  return request({
    url: '/upload/image',
    method: 'post',
    data: formData,
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  })
}
