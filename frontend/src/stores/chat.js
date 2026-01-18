/**
 * 聊天Store - 状态管理
 * 负责管理聊天状态，调用API与后端交互
 */
import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import * as chatApi from '@/api/chat'
import { useUserStore } from './user'
import { nextTick } from 'vue'

export const useChatStore = defineStore('chat', () => {
  // ========== 状态定义 ==========
  // 从localStorage恢复聊天记录
  const savedMessages = localStorage.getItem('chat-messages')
  const savedSessionId = localStorage.getItem('chat-session-id')
  
  // 确保从localStorage加载的消息都有content字段（修复可能为null或undefined的情况）
  const loadedMessages = savedMessages ? JSON.parse(savedMessages) : []
  const normalizedLoadedMessages = Array.isArray(loadedMessages) ? loadedMessages.map(msg => ({
    ...msg,
    content: msg.content != null ? String(msg.content) : '' // 确保content不为null或undefined
  })) : []
  
  const messages = ref(normalizedLoadedMessages)
  const sessionId = ref(savedSessionId || '')
  const isConnected = ref(false)
  const isLoading = ref(false)
  const currentConversationId = ref(null)
  const conversations = ref([])  // 对话列表
  const loadingConversations = ref(false)

  // ========== 计算属性 ==========
  const connectionStatus = computed(() => {
    return isConnected.value ? '已连接' : '未连接'
  })

  const lastMessage = computed(() => {
    return messages.value[messages.value.length - 1]
  })

  // ========== 方法定义 ==========
  
  /**
   * 初始化连接 - 创建新会话
   */
  const initializeConnection = async () => {
    try {
      const response = await chatApi.createSession()
      sessionId.value = response.session_id
      isConnected.value = true
      
      // 保存session ID到localStorage
      localStorage.setItem('chat-session-id', sessionId.value)
      
      console.log('聊天连接初始化成功', sessionId.value)
    } catch (error) {
      console.error('聊天连接初始化失败:', error)
      ElMessage.error('连接失败，请刷新页面重试')
    }
  }

  /**
   * 发送文本消息（支持流式显示）
   * @param {string} content - 消息内容
   * @param {string} intent - 意图（可选）
   * @param {Function} onStreamChunk - 流式数据回调（可选）
   */
  const sendMessage = async (content, intent = null, onStreamChunk = null) => {
    // 未登录禁止发送
    const userStore = useUserStore()
    if (!userStore.isAuthenticated) {
      ElMessage.error('请先登录后再发送消息')
      return false
    }
    if (!sessionId.value) return
    
    // 如果内容为空、null或undefined，使用默认消息
    const finalContent = (content && typeof content === 'string' && content.trim()) ? content.trim() : '你好'
    
    console.log('📤 sendMessage - 原始:', content, '类型:', typeof content, '→ 最终:', finalContent)

    isLoading.value = true

    try {
      // 如果有流式回调，使用流式接口
      if (onStreamChunk) {
        // 先添加用户消息（立即显示，不等待API）
        // 确保finalContent不为空（finalContent已经在上面处理过了，这里直接使用）
        console.log('📝 准备创建用户消息(流式)，内容:', finalContent)
        
        const userMessage = {
          id: Date.now(), // 临时ID，后端会返回真实ID
          conversation_id: currentConversationId.value || 0,
          content: finalContent, // 使用已经验证过的finalContent
          message_type: 'text',
          role: 'user',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString()
        }
        
        // 验证用户消息内容
        if (!userMessage.content || typeof userMessage.content !== 'string') {
          console.error('❌ 用户消息content无效，修复中...')
          userMessage.content = String(finalContent || '你好')
        }
        
        console.log('📝 创建用户消息(流式):', {
          content: userMessage.content,
          type: typeof userMessage.content,
          length: userMessage.content?.length,
          is_empty: !userMessage.content || userMessage.content.trim() === '',
          session_id: sessionId.value,
          has_session: !!sessionId.value
        })
        
        // 立即添加用户消息，不等待任何异步操作
        const countBefore = messages.value.length
        messages.value.push(userMessage)
        const countAfter = messages.value.length
        
        console.log('✅ [流式] 用户消息已添加:', {
          消息数量变化: `${countBefore} -> ${countAfter}`,
          新消息ID: userMessage.id,
          新消息内容: userMessage.content,
          新消息角色: userMessage.role,
          所有消息ID: messages.value.map(m => m.id)
        })
        
        // 验证消息已正确添加
        const lastMsg = messages.value[messages.value.length - 1]
        if (lastMsg && (!lastMsg.content || typeof lastMsg.content !== 'string')) {
          console.error('❌ 用户消息添加后content无效，修复中...')
          lastMsg.content = String(finalContent || '你好')
        }
        
        // 强制触发视图更新
        await nextTick()
        console.log('✅ [流式] 视图更新完成，当前消息数:', messages.value.length)
        
        // 使用流式API，等收到第一个chunk再创建AI消息
        let aiMessageId = null
        let fullResponse = ''
        let finalIntent = null
        let finalConfidence = null
        let aiMessageCreated = false
        let hasReceivedContent = false
        
        try {
          await chatApi.sendMessageStream({
            message: finalContent,
            session_id: sessionId.value,
            user_id: null,
            intent
          }, (chunk) => {
            // 调试：记录chunk信息
            console.log('📥 收到流式chunk:', {
              type: chunk.type,
              content: chunk.content,
              content_type: typeof chunk.content,
              has_content: !!chunk.content,
              chunk_keys: Object.keys(chunk)
            })
            
            if (chunk.type === 'content') {
              // 确保chunk.content存在且为字符串
              const chunkContent = chunk.content || ''
              if (chunkContent && String(chunkContent).trim()) {
                hasReceivedContent = true
                fullResponse += String(chunkContent)
                
                // 收到第一个chunk时创建AI消息
                if (!aiMessageCreated) {
                  aiMessageCreated = true
                  aiMessageId = Date.now() + 1
                  const aiMessage = {
                    id: aiMessageId,
                    conversation_id: currentConversationId.value || 0,
                    content: fullResponse,
                    message_type: 'text',
                    role: 'assistant',
                    intent: null,
                    confidence: null,
                    processing_time: null,
                    metadata: {},
                    created_at: new Date().toISOString(),
                    updated_at: new Date().toISOString(),
                    isStreaming: true
                  }
                  messages.value.push(aiMessage)
                  console.log('✅ 创建AI消息(首个chunk):', {
                    content_preview: aiMessage.content.substring(0, 50),
                    length: aiMessage.content.length
                  })
                } else {
              // 更新AI消息内容
              const msgIndex = messages.value.findIndex(m => m.id === aiMessageId)
              if (msgIndex !== -1) {
                    const newContent = String(fullResponse || '').trim()
                    messages.value[msgIndex].content = newContent
                messages.value[msgIndex].updated_at = new Date().toISOString()
                    
                    // 验证content已正确设置
                    if (messages.value[msgIndex].content === undefined || messages.value[msgIndex].content === null) {
                      console.error('❌ 流式消息content设置为undefined/null，修复中...')
                      messages.value[msgIndex].content = newContent || ''
                    }
                    
                    // 再次验证
                    if (!messages.value[msgIndex].content || typeof messages.value[msgIndex].content !== 'string') {
                      console.error('❌ 流式消息content验证失败，强制设置')
                      messages.value[msgIndex].content = String(newContent || '')
                    }
                    
                    console.log('✅ 更新流式消息内容:', {
                      length: messages.value[msgIndex].content?.length || 0,
                      preview: messages.value[msgIndex].content?.substring(0, 50) || '(空)',
                      content_type: typeof messages.value[msgIndex].content,
                      is_empty: !messages.value[msgIndex].content || messages.value[msgIndex].content.trim() === ''
                    })
                  }
                }
                
              // 调用回调
              if (onStreamChunk) {
                  onStreamChunk(chunkContent, fullResponse)
                }
              } else {
                console.warn('⚠️ 流式chunk内容为空或无效:', {
                  chunk_content: chunkContent,
                  chunk_type: typeof chunkContent,
                  chunk: chunk
                })
              }
            } else if (chunk.type === 'intent') {
              finalIntent = chunk.intent
              finalConfidence = chunk.confidence
              // 使用后端返回的intent_label（后端统一管理）
              const finalIntentLabel = chunk.intent_label || null
              if (aiMessageId) {
              const msgIndex = messages.value.findIndex(m => m.id === aiMessageId)
              if (msgIndex !== -1) {
                messages.value[msgIndex].intent = finalIntent
                  messages.value[msgIndex].intent_label = finalIntentLabel  // 使用后端返回的标签
                messages.value[msgIndex].confidence = finalConfidence
                  console.log('✅ 更新流式消息意图:', { intent: finalIntent, intent_label: finalIntentLabel, confidence: finalConfidence })
                }
              }
            } else if (chunk.type === 'complete') {
              // 流式完成事件
              console.log('✅ 流式响应完成:', {
                message_id: chunk.message_id,
                processing_time: chunk.processing_time,
                user_message_id: chunk.user_message_id
              })
              
              // 更新用户消息ID（如果后端返回了）
              if (chunk.user_message_id) {
                const userMsgIndex = messages.value.findIndex(m => m.id === userMessage.id)
                if (userMsgIndex !== -1) {
                  // 保留原有content，只更新ID
                  const originalContent = messages.value[userMsgIndex].content || ''
                  messages.value[userMsgIndex].id = chunk.user_message_id
                  // 确保content不为undefined
                  if (messages.value[userMsgIndex].content == null) {
                    messages.value[userMsgIndex].content = String(originalContent || '')
                  }
                  console.log('✅ 流式响应中更新用户消息ID:', {
                    old_id: userMessage.id,
                    new_id: chunk.user_message_id,
                    content: messages.value[userMsgIndex].content,
                    content_type: typeof messages.value[userMsgIndex].content
                  })
                }
              }
              
              // 更新AI消息ID（如果后端返回了）
              if (chunk.message_id && aiMessageId) {
                const aiMsgIndex = messages.value.findIndex(m => m.id === aiMessageId)
                if (aiMsgIndex !== -1) {
                  messages.value[aiMsgIndex].id = chunk.message_id
                  console.log('✅ 流式响应中更新AI消息ID:', {
                    old_id: aiMessageId,
                    new_id: chunk.message_id
                  })
                }
              }
            } else if (chunk.type === 'error') {
              console.error('❌ 流式响应错误:', chunk.error)
            } else {
              console.warn('⚠️ 未知的chunk类型:', chunk.type, chunk)
            }
          })
          
          // 流式完成，更新消息状态
          if (aiMessageId) {
          const msgIndex = messages.value.findIndex(m => m.id === aiMessageId)
          if (msgIndex !== -1) {
            messages.value[msgIndex].isStreaming = false
              
              // 确保最终内容不为空
              const finalContent = String(fullResponse || '').trim()
              
              // 如果没有接收到任何内容，使用fallback
              if (!hasReceivedContent || !finalContent) {
                console.warn('⚠️ 流式响应未接收到内容或内容为空，使用fallback响应')
                messages.value[msgIndex].content = '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。'
              } else {
                messages.value[msgIndex].content = finalContent
              }
              
              // 最终验证：确保content不为空且为字符串
              if (!messages.value[msgIndex].content || typeof messages.value[msgIndex].content !== 'string') {
                console.error('❌ 流式完成时content验证失败，强制设置')
                messages.value[msgIndex].content = finalContent || '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。'
              }
              
              console.log('✅ 流式响应完成:', {
                message_id: aiMessageId,
                has_received_content: hasReceivedContent,
                content_length: messages.value[msgIndex].content?.length || 0,
                content_preview: messages.value[msgIndex].content?.substring(0, 50) || '(空)',
                content_type: typeof messages.value[msgIndex].content,
                content_value: messages.value[msgIndex].content ? '有值' : '空值'
              })
            } else {
              console.error('❌ 找不到AI消息，无法更新流式响应:', aiMessageId)
            }
          } else {
            // 如果没有收到任何content就结束了，创建一个错误消息
            if (!hasReceivedContent) {
              console.error('❌ 流式响应完成但未收到任何内容')
              const errorMessage = {
                id: Date.now(),
                conversation_id: currentConversationId.value || 0,
                content: '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。',
                message_type: 'text',
                role: 'assistant',
                intent: null,
                confidence: null,
                processing_time: null,
                metadata: {},
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                isStreaming: false
              }
              messages.value.push(errorMessage)
            }
          }
        } catch (streamError) {
          // 流式失败，尝试使用普通API
          console.warn('⚠️ 流式发送失败，回退到普通API:', streamError)
          
          // 更新AI消息状态（如果消息已创建）
          if (aiMessageId) {
            const msgIndex = messages.value.findIndex(m => m.id === aiMessageId)
            if (msgIndex !== -1) {
              // 不设置任何提示文字，保持为空
              messages.value[msgIndex].isStreaming = false
            }
          }
          
          try {
          const response = await chatApi.sendMessage({
            message: finalContent,
            session_id: sessionId.value,
            user_id: null,
            intent
          })
          
            // 更新用户消息ID（如果后端返回了）
            if (response.user_message_id) {
              const userMsgIndex = messages.value.findIndex(m => m.id === userMessage.id)
              if (userMsgIndex !== -1) {
                // 保留原有content，只更新ID
                const originalContent = messages.value[userMsgIndex].content || ''
                messages.value[userMsgIndex].id = response.user_message_id
                // 确保content不为undefined
                if (messages.value[userMsgIndex].content == null) {
                  messages.value[userMsgIndex].content = String(originalContent || '')
                }
                console.log('✅ 流式回退时更新用户消息ID:', {
                  old_id: userMessage.id,
                  new_id: response.user_message_id,
                  content: messages.value[userMsgIndex].content,
                  content_type: typeof messages.value[userMsgIndex].content
                })
              }
            }
            
            // 提取AI响应内容（尝试多种可能的字段名）
            const aiResponseContent = response.response || response.message || response.data?.response || response.data?.message || ''
            
            // 更新AI消息（如果消息已创建）
            if (aiMessageId) {
          const msgIndex = messages.value.findIndex(m => m.id === aiMessageId)
          if (msgIndex !== -1) {
                // 如果提取的内容为空，使用fallback
                const finalAiResponse = aiResponseContent && aiResponseContent.trim() 
                  ? aiResponseContent 
                  : '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。'
                
                messages.value[msgIndex].content = String(finalAiResponse || '')
                
                // 验证content不为空且为字符串
                if (!messages.value[msgIndex].content || typeof messages.value[msgIndex].content !== 'string') {
                  console.error('❌ 流式回退时content验证失败，强制设置')
                  messages.value[msgIndex].content = String(finalAiResponse || '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。')
                }
                
            messages.value[msgIndex].intent = response.intent
                messages.value[msgIndex].intent_label = response.intent_label  // 使用后端返回的标签（后端统一管理）
            messages.value[msgIndex].confidence = response.confidence
            messages.value[msgIndex].processing_time = response.processing_time
            messages.value[msgIndex].metadata = response.metadata
            messages.value[msgIndex].isStreaming = false
                
                // 更新AI消息ID（如果后端返回了）
                if (response.message_id) {
                  messages.value[msgIndex].id = response.message_id
                }
                
                console.log('✅ 流式回退时普通API响应成功:', {
                  content_length: messages.value[msgIndex].content?.length || 0,
                  content_preview: messages.value[msgIndex].content?.substring(0, 50) || '(空)',
                  content_type: typeof messages.value[msgIndex].content,
                  is_empty: !messages.value[msgIndex].content || messages.value[msgIndex].content.trim() === ''
                })
              }
            } else {
              // 消息还没创建，现在创建
              const aiMessage = {
                id: Date.now(),
                conversation_id: currentConversationId.value || 0,
                content: aiResponseContent && aiResponseContent.trim() 
                  ? aiResponseContent 
                  : '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。',
                message_type: 'text',
                role: 'assistant',
                intent: response.intent,
                intent_label: response.intent_label,  // 使用后端返回的标签（后端统一管理）
                confidence: response.confidence,
                processing_time: response.processing_time,
                metadata: response.metadata,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                isStreaming: false
              }
              messages.value.push(aiMessage)
              console.log('✅ 流式回退时创建AI消息:', {
                content_preview: aiMessage.content.substring(0, 50)
              })
            }
          } catch (fallbackError) {
            console.error('❌ 普通API也失败:', fallbackError)
            // 确保AI消息有内容显示
            if (aiMessageId) {
              const msgIndex = messages.value.findIndex(m => m.id === aiMessageId)
              if (msgIndex !== -1) {
                messages.value[msgIndex].content = '抱歉，消息发送失败，请稍后重试。'
                messages.value[msgIndex].isStreaming = false
              }
            } else {
              // 如果消息还没创建，创建一个错误消息
              const errorMessage = {
                id: Date.now(),
                conversation_id: currentConversationId.value || 0,
                content: '抱歉，消息发送失败，请稍后重试。',
                message_type: 'text',
                role: 'assistant',
                intent: null,
                confidence: null,
                processing_time: null,
                metadata: {},
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                isStreaming: false
              }
              messages.value.push(errorMessage)
            }
          }
        }
        
        return true
      } else {
        // 使用普通API（非流式）
        // 先添加用户消息（立即显示，不等待API）
        console.log('📝 准备创建用户消息(非流式)，内容:', finalContent)
        
        const userMessage = {
          id: Date.now(), // 临时ID，后端会返回真实ID
          conversation_id: currentConversationId.value || 0,
          content: finalContent, // 使用已经验证过的finalContent
          message_type: 'text',
          role: 'user',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString()
        }
        
        // 验证用户消息内容
        if (!userMessage.content || typeof userMessage.content !== 'string') {
          console.error('❌ 用户消息content无效，修复中...')
          userMessage.content = String(finalContent || '你好')
        }
        
        console.log('📝 创建用户消息(非流式):', {
          content: userMessage.content,
          type: typeof userMessage.content,
          length: userMessage.content?.length,
          is_empty: !userMessage.content || userMessage.content.trim() === ''
        })
        
        // 立即添加用户消息，不等待任何异步操作
        const countBefore = messages.value.length
        messages.value.push(userMessage)
        const countAfter = messages.value.length
        
        console.log('✅ [非流式] 用户消息已添加:', {
          消息数量变化: `${countBefore} -> ${countAfter}`,
          新消息ID: userMessage.id,
          新消息内容: userMessage.content,
          新消息角色: userMessage.role,
          所有消息ID: messages.value.map(m => m.id)
        })
        
        // 验证消息已正确添加
        const lastMsg = messages.value[messages.value.length - 1]
        if (lastMsg && (!lastMsg.content || typeof lastMsg.content !== 'string')) {
          console.error('❌ 用户消息content无效，修复中...')
          lastMsg.content = String(finalContent || '你好')
        }
        
        // 强制触发视图更新
        await nextTick()
        console.log('✅ [非流式] 视图更新完成，当前消息数:', messages.value.length)
        
        // 调用API获取AI回复（异步执行，不阻塞显示）
        const response = await chatApi.sendMessage({
          message: finalContent,
          session_id: sessionId.value,
          user_id: null,
          intent
        })
        
        // 更新用户消息ID（使用后端返回的真实ID）
        const userMsgIndex = messages.value.findIndex(m => m.id === userMessage.id)
        if (userMsgIndex !== -1 && response.user_message_id) {
          // 保留原有content，只更新ID
          const originalContent = messages.value[userMsgIndex].content || ''
          messages.value[userMsgIndex].id = response.user_message_id
          // 确保content不为undefined
          if (messages.value[userMsgIndex].content == null) {
            messages.value[userMsgIndex].content = String(originalContent || '')
          }
          console.log('✅ 更新用户消息ID:', {
            old_id: userMessage.id,
            new_id: response.user_message_id,
            content: messages.value[userMsgIndex].content,
            content_type: typeof messages.value[userMsgIndex].content
          })
        }

        // 调试：检查响应结构
        console.log('📥 收到非流式API响应:', {
          message_id: response.message_id,
          response: response.response,
          response_type: typeof response.response,
          response_length: response.response?.length,
          has_response: !!response.response,
          full_response: response
        })
        
        // 提取AI响应内容（尝试多种可能的字段名）
        const aiResponseContent = response.response || response.message || response.data?.response || response.data?.message || ''
        console.log('📝 提取的非流式AI响应内容:', {
          response_field: response.response,
          message_field: response.message,
          data_response: response.data?.response,
          extracted_content: aiResponseContent,
          type: typeof aiResponseContent,
          length: aiResponseContent?.length || 0
        })
        
        // 如果提取的内容为空，使用fallback
        const finalAiResponse = aiResponseContent && aiResponseContent.trim() 
          ? aiResponseContent 
          : '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。'
        
        console.log('✅ 最终AI响应内容:', {
          content: finalAiResponse,
          length: finalAiResponse.length,
          is_fallback: finalAiResponse.includes('抱歉')
        })

        // 添加AI响应到本地（在用户消息显示后）
        const aiMessage = {
          id: response.message_id,
          conversation_id: currentConversationId.value || 0,
          content: String(finalAiResponse || ''), // 确保content是字符串，不为undefined
          message_type: 'text',
          role: 'assistant',
          intent: response.intent,
          intent_label: response.intent_label,  // 使用后端返回的标签（后端统一管理）
          confidence: response.confidence,
          processing_time: response.processing_time,
          metadata: response.metadata,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString()
        }
        console.log('✅ 创建的非流式AI消息对象:', {
          id: aiMessage.id,
          content: aiMessage.content,
          content_type: typeof aiMessage.content,
          content_length: aiMessage.content?.length || 0,
          content_preview: aiMessage.content?.substring(0, 50) || '(空)'
        })
        messages.value.push(aiMessage)
        
        return true
      }

    } catch (error) {
      console.error('发送消息失败:', error)
      
      // 添加错误消息
      const errorMessage = {
        id: Date.now(),
        conversation_id: currentConversationId.value || 0,
        content: '抱歉，消息发送失败，请稍后重试。',
        message_type: 'system',
        role: 'system',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      }
      messages.value.push(errorMessage)
      
      throw error
    } finally {
      isLoading.value = false
    }
  }

  /**
   * 发送文件消息（支持单个文件或多个文件）
   * @param {File|File[]} fileOrFiles - 文件对象或文件数组
   * @param {string} message - 附加消息
   */
  const sendFileMessage = async (fileOrFiles, message = '') => {
    // 统一转换为数组
    const files = Array.isArray(fileOrFiles) ? fileOrFiles : [fileOrFiles]
    // 未登录禁止发送
    const userStore = useUserStore()
    if (!userStore.isAuthenticated) {
      ElMessage.error('请先登录后再发送消息')
      return false
    }
    if (!sessionId.value) {
      console.error('❌ 没有session_id，无法发送文件')
      return
    }
    
    // 防止重复发送
    if (isLoading.value) {
      console.warn('⚠️ 正在发送文件，请勿重复点击')
      return
    }

    isLoading.value = true

    try {
      // 确定消息内容
      const imageCount = files.filter(f => f.type.startsWith('image/')).length
      const audioCount = files.filter(f => f.type.startsWith('audio/')).length
      const fileCount = files.length
      
      let fileTypeDesc = ''
      if (imageCount > 0 && audioCount === 0 && fileCount === imageCount) {
        fileTypeDesc = imageCount > 1 ? `${imageCount}张图片` : '图片'
      } else if (audioCount > 0 && imageCount === 0 && fileCount === audioCount) {
        fileTypeDesc = audioCount > 1 ? `${audioCount}段语音` : '语音'
      } else {
        fileTypeDesc = fileCount > 1 ? `${fileCount}个文件` : '文件'
      }
      
      // 发送给后端的消息：如果用户没有输入，使用空字符串（后端会处理）
      const messageToSend = message && typeof message === 'string' && message.trim() ? message.trim() : ''
      
      console.log('📦 创建FormData')
      console.log('  文件数量:', files.length)
      files.forEach((f, idx) => {
        console.log(`  文件${idx+1}:`, f.name, f.type, f.size, 'bytes')
      })
      console.log('  session_id:', sessionId.value)
      console.log('  message:', messageToSend || '(空，仅上传文件)')
      
      // 创建FormData（支持多文件）
      const formData = new FormData()
      // 添加所有文件（使用files参数名，后端已改为接收List[UploadFile]）
      files.forEach(file => {
        formData.append('files', file)
      })
      formData.append('session_id', sessionId.value)
      // 如果用户输入了文字，发送文字；如果没有，发送空字符串（后端会生成默认提示）
      formData.append('message', messageToSend)
      // user_id不添加，后端会处理为None

      // 调用API发送到后端
      console.log('🌐 调用API: chatApi.sendFileMessage')
      console.log('  API函数:', chatApi.sendFileMessage)
      console.log('  FormData内容:')
      for (let [key, value] of formData.entries()) {
        if (value instanceof File) {
          console.log(`    ${key}: File(${value.name}, ${value.type}, ${value.size} bytes)`)
        } else {
          console.log(`    ${key}:`, value)
        }
      }
      
      // 先添加用户消息到本地（立即显示，不等待API）
      // 用户消息内容：如果用户输入了文字，使用用户的文字；如果没有，content为空（只显示文件）
      const fileNames = files.map(f => f.name).join(', ')
      // 只有当用户实际输入了文字时才设置content，否则为空字符串（前端会判断是否显示）
      const userInputText = messageToSend || ''
      const fileMessageContent = userInputText // 只上传文件不输入文字时，content为空
      
      // 确定消息类型（如果有多种类型，使用'mixed'，否则使用主要类型）
      let messageType = 'file'
      if (imageCount > 0 && audioCount === 0 && fileCount === imageCount) {
        messageType = 'image'
      } else if (audioCount > 0 && imageCount === 0 && fileCount === audioCount) {
        messageType = 'audio'
      } else if (fileCount > 1 && (imageCount > 0 || audioCount > 0)) {
        messageType = 'mixed'
      }
      
      const userMessage = {
        id: Date.now(), // 临时ID，后端会返回真实ID
        conversation_id: currentConversationId.value || 0,
        content: fileMessageContent, // 用户输入的文本内容（如果没有输入则为空字符串）
        message_type: messageType,
        role: 'user',
        file_name: files.length === 1 ? files[0].name : fileNames,
        file_size: files.reduce((sum, f) => sum + f.size, 0),
        file_url: files.length === 1 && files[0] && files[0].type && files[0].type.startsWith('image/') ? URL.createObjectURL(files[0]) : null, // 仅图片显示预览
        file_urls: files.filter(f => f && f.type && f.type.startsWith('image/')).map(f => URL.createObjectURL(f)), // 所有图片的临时URL
        all_files: files.filter(f => f && f.name).map(f => ({
          filename: f.name || '未知文件',
          type: f.type || 'application/octet-stream',
          url: f.type && f.type.startsWith('image/') ? URL.createObjectURL(f) : null
        })), // 所有文件信息
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      }
      
      // 验证用户消息内容（确保是字符串）
      if (typeof userMessage.content !== 'string') {
        console.error('❌ 文件消息content类型错误，修复中...')
        userMessage.content = userInputText || ''
      }
      
      console.log('📝 创建文件消息(用户):', {
        content: userMessage.content,
        type: typeof userMessage.content,
        length: userMessage.content?.length,
        file_name: userMessage.file_name,
        message_type: userMessage.message_type
      })
      
      // 立即添加用户消息，不等待任何异步操作
      messages.value.push(userMessage)
      
      // 验证消息已正确添加（确保content是字符串类型，即使为空也是有效的）
      const lastMsg = messages.value[messages.value.length - 1]
      if (lastMsg) {
        // 确保content是字符串类型
        if (typeof lastMsg.content !== 'string') {
          console.error('❌ 文件消息添加后content类型错误，修复中...')
          lastMsg.content = userInputText || '' // 保持为空字符串，不显示默认文本
        }
        // 清理可能存在的奇怪字符（确保content只包含用户实际输入的文字）
        if (lastMsg.content && lastMsg.content.trim()) {
          // 如果content包含文件名模式（如"上传了文件: xxx"），清空它
          if (lastMsg.content.match(/^上传了.*文件.*:/) || lastMsg.content.startsWith('上传了')) {
            console.log('⚠️ 检测到默认消息文本，清空content')
            lastMsg.content = userInputText || '' // 只保留用户实际输入的文字
          }
        }
      }
      
      // 验证消息已添加
      console.log('✅ 文件消息已立即添加到列表:', {
        messages_count: messages.value.length,
        last_message: messages.value[messages.value.length - 1],
        content: messages.value[messages.value.length - 1]?.content,
        content_type: typeof messages.value[messages.value.length - 1]?.content,
        file_count: files.length
      })
      
      // 立即触发视图更新（最小延迟，仅确保DOM渲染）
      await nextTick()
      
      // 调用API获取AI回复（注意：后端参数名可能需要调整）
      const response = await chatApi.sendFileMessage(formData)
      console.log('✅ 文件消息API响应:', {
        message_id: response.message_id,
        response: response.response,
        response_type: typeof response.response,
        response_length: response.response?.length,
        full_response: response
      })
      
      // 更新用户消息ID和文件URL（使用后端返回的真实ID和URL）
      const userMsgIndex = messages.value.findIndex(m => m.id === userMessage.id)
      if (userMsgIndex !== -1) {
        if (response.user_message_id) {
          messages.value[userMsgIndex].id = response.user_message_id
        }
        // 更新文件URL（支持多文件）
        const allFiles = response.metadata?.all_files || []
        const fileCount = response.metadata?.file_count || 1
        
        if (allFiles && allFiles.length > 0) {
          // 多文件情况：保存所有文件信息
          // 过滤掉无效的文件对象，并安全地提取URL
          const validFiles = allFiles.filter(f => f && (f.url || f.filename))
          const fileUrls = validFiles.map(f => {
            if (!f || !f.url) {
              console.warn('⚠️ 文件对象无效或缺少url:', f)
              return null
            }
            let url = f.url
            if (url && typeof url === 'string') {
              if (!url.startsWith('http') && !url.startsWith('blob:') && !url.startsWith('/uploads')) {
                url = url.startsWith('/') ? url : `/${url}`
              }
            }
            return url
          }).filter(url => url !== null && url !== undefined) // 过滤掉无效的URL
          
          // 释放所有临时 blob URL
          if (userMessage.file_url && typeof userMessage.file_url === 'string' && userMessage.file_url.startsWith('blob:')) {
            URL.revokeObjectURL(userMessage.file_url)
          }
          if (userMessage.file_urls && Array.isArray(userMessage.file_urls)) {
            userMessage.file_urls.forEach(url => {
              if (url && typeof url === 'string' && url.startsWith('blob:')) {
                URL.revokeObjectURL(url)
              }
            })
          }
          if (userMessage.all_files && Array.isArray(userMessage.all_files)) {
            userMessage.all_files.forEach(file => {
              if (file && file.url && typeof file.url === 'string' && file.url.startsWith('blob:')) {
                URL.revokeObjectURL(file.url)
              }
            })
          }
          
          // 保存所有文件的URL（用于显示）- 确保至少有一个有效URL
          if (fileUrls.length > 0) {
            messages.value[userMsgIndex].file_urls = fileUrls
            messages.value[userMsgIndex].file_url = fileUrls[0] // 主要文件的URL（兼容性）
            messages.value[userMsgIndex].all_files = validFiles.map(f => ({
              filename: f.filename || '未知文件',
              url: f.url || '',
              type: f.type || 'application/octet-stream'
            })).filter(f => f.url) // 只保留有URL的文件
          } else {
            console.error('❌ 没有有效的文件URL，无法更新消息')
            // 即使没有URL，也尝试保存文件信息（文件名等）
            messages.value[userMsgIndex].all_files = validFiles.map(f => ({
              filename: f.filename || '未知文件',
              url: '',
              type: f.type || 'application/octet-stream'
            }))
          }
          
          // 更新消息类型（如果有多种类型文件，使用mixed）- 使用validFiles而不是allFiles
          const imageCount = validFiles.filter(f => f && f.type && f.type.startsWith('image/')).length
          const audioCount = validFiles.filter(f => f && f.type && f.type.startsWith('audio/')).length
          const totalValidFiles = validFiles.length
          
          if (imageCount > 0 && totalValidFiles === imageCount) {
            messages.value[userMsgIndex].message_type = 'image'
          } else if (audioCount > 0 && totalValidFiles === audioCount) {
            messages.value[userMsgIndex].message_type = 'audio'
          } else if (totalValidFiles > 1) {
            messages.value[userMsgIndex].message_type = 'mixed'
          }
          
          console.log(`✅ 更新用户消息多文件URL，共${fileUrls.length}个有效URL，${totalValidFiles}个有效文件:`, {
            file_urls: fileUrls,
            all_files: messages.value[userMsgIndex].all_files,
            message_type: messages.value[userMsgIndex].message_type
          })
        } else {
          // 单文件情况：使用原有逻辑
          const fileUrl = response.file_url || response.metadata?.file_url
          if (fileUrl) {
            // 释放临时URL
            if (userMessage.file_url && userMessage.file_url.startsWith('blob:')) {
              URL.revokeObjectURL(userMessage.file_url)
            }
            if (userMessage.file_urls && Array.isArray(userMessage.file_urls)) {
              userMessage.file_urls.forEach(url => {
                if (url && url.startsWith('blob:')) {
                  URL.revokeObjectURL(url)
                }
              })
            }
            // 确保URL是完整的
            let finalFileUrl = fileUrl
            if (!fileUrl.startsWith('http') && !fileUrl.startsWith('blob:') && !fileUrl.startsWith('/uploads')) {
              finalFileUrl = fileUrl.startsWith('/') ? fileUrl : `/${fileUrl}`
              if (!finalFileUrl.startsWith('/uploads/')) {
                console.warn('⚠️ 文件URL格式异常:', fileUrl)
              }
            }
            
            // 对于图片消息，需要同时设置file_url和file_urls（兼容单图片和多图片显示）
            messages.value[userMsgIndex].file_url = finalFileUrl
            const fileType = response.metadata?.file_type || response.file_type || ''
            if (fileType.startsWith('image/')) {
              // 图片消息：设置file_urls数组，便于统一处理
              messages.value[userMsgIndex].file_urls = [finalFileUrl]
              messages.value[userMsgIndex].all_files = [{
                filename: response.file_name || response.metadata?.file_name || files[0]?.name || 'image',
                url: finalFileUrl,
                type: fileType
              }]
            } else {
              // 非图片文件：只设置file_url
              messages.value[userMsgIndex].file_url = finalFileUrl
              messages.value[userMsgIndex].all_files = [{
                filename: response.file_name || response.metadata?.file_name || files[0]?.name || 'file',
                url: finalFileUrl,
                type: fileType || files[0]?.type || 'application/octet-stream'
              }]
            }
            
            console.log(`✅ 更新用户消息文件URL: ${fileUrl} -> ${finalFileUrl}`, {
              file_type: fileType,
              is_image: fileType.startsWith('image/'),
              has_file_urls: !!messages.value[userMsgIndex].file_urls
            })
          } else {
            console.warn('⚠️ 响应中未找到file_url，用户消息可能无法显示文件')
            console.log('   响应对象:', response)
            console.log('   可用字段:', Object.keys(response))
          }
        }
        
        // 更新文件名（如果有）
        const fileName = response.file_name || response.metadata?.file_name
        if (fileName) {
          messages.value[userMsgIndex].file_name = fileName
        }
        
        // 确保消息类型正确（使用响应中的文件类型信息，或者原始文件的类型）
        if (!allFiles || allFiles.length === 0) {
          // 单文件情况：从原始文件或响应中获取类型
          const fileType = response.metadata?.file_type || response.file_type
          if (fileType) {
            if (fileType.startsWith('image/')) {
              messages.value[userMsgIndex].message_type = 'image'
            } else if (fileType.startsWith('audio/')) {
              messages.value[userMsgIndex].message_type = 'audio'
            }
          } else if (files.length === 1) {
            // 如果响应中没有类型信息，使用原始文件的类型
            const firstFile = files[0]
            if (firstFile && firstFile.type) {
              if (firstFile.type.startsWith('image/')) {
                messages.value[userMsgIndex].message_type = 'image'
              } else if (firstFile.type.startsWith('audio/')) {
                messages.value[userMsgIndex].message_type = 'audio'
              }
            }
          }
        }
        // 多文件情况下的消息类型已经在上面处理过了，这里不需要再处理
      }

      // 提取AI响应内容（尝试多种可能的字段名）
      const aiResponseContent = response.response || response.message || response.data?.response || response.data?.message || ''
      
      console.log('📝 提取的文件消息AI响应内容:', {
        response_field: response.response,
        response_field_type: typeof response.response,
        response_field_length: response.response?.length || 0,
        message_field: response.message,
        data_response: response.data?.response,
        extracted_content: aiResponseContent,
        extracted_type: typeof aiResponseContent,
        extracted_length: aiResponseContent?.length || 0,
        full_response: response
      })

      // 如果提取的内容为空，使用fallback
      let finalAiResponse = ''
      if (aiResponseContent && typeof aiResponseContent === 'string' && aiResponseContent.trim()) {
        finalAiResponse = aiResponseContent.trim()
      } else {
        // 根据文件类型生成更友好的fallback消息
        const fileType = response.metadata?.file_type || response.file_type || ''
        if (fileType.startsWith('image/')) {
          finalAiResponse = '我收到了您上传的图片，正在分析中...'
        } else if (fileType.startsWith('audio/')) {
          finalAiResponse = '我收到了您的语音消息，正在处理中...'
        } else if (fileType === 'application/pdf' || fileType.includes('pdf')) {
          finalAiResponse = '我收到了您上传的PDF文件，正在阅读分析...'
        } else {
          finalAiResponse = '我收到了您上传的文件，正在处理中，请稍候...'
        }
      }
      
      console.log('✅ 最终文件消息AI响应内容:', {
        content: finalAiResponse,
        length: finalAiResponse.length,
        content_preview: finalAiResponse.substring(0, 100),
        is_fallback: !aiResponseContent || !aiResponseContent.trim()
      })

      // 添加AI响应到本地（在用户消息显示后）
      const aiMessage = {
        id: response.message_id || Date.now() + 1,
        conversation_id: currentConversationId.value || 0,
        content: String(finalAiResponse), // 确保content是字符串，不为undefined
        message_type: 'text',
        role: 'assistant',
        intent: response.intent || null,
        intent_label: response.intent_label || null,  // 使用后端返回的标签（后端统一管理）
        confidence: response.confidence || null,
        processing_time: response.processing_time || null,
        metadata: response.metadata || {},
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      }
      
      // 验证AI消息内容（双重检查）
      if (!aiMessage.content || typeof aiMessage.content !== 'string' || !aiMessage.content.trim()) {
        console.error('❌ 文件消息AI响应content无效，修复中...')
        aiMessage.content = '我收到了您上传的文件，正在处理中，请稍候...'
      }
      
      console.log('✅ 创建的文件消息AI消息对象:', {
        id: aiMessage.id,
        content: aiMessage.content,
        content_type: typeof aiMessage.content,
        content_length: aiMessage.content?.length || 0,
        content_preview: aiMessage.content?.substring(0, 100) || '(空)',
        is_empty: !aiMessage.content || aiMessage.content.trim() === ''
      })
      
      // 添加AI消息到列表
      messages.value.push(aiMessage)
      
      // 验证消息已正确添加（三重检查）
      const lastAIMsg = messages.value[messages.value.length - 1]
      if (lastAIMsg) {
        if (!lastAIMsg.content || typeof lastAIMsg.content !== 'string' || !lastAIMsg.content.trim()) {
          console.error('❌ 文件消息AI响应添加后content无效，修复中...')
          lastAIMsg.content = '我收到了您上传的文件，正在处理中，请稍候...'
        }
        console.log('✅ 验证AI消息已正确添加到列表:', {
          id: lastAIMsg.id,
          content_length: lastAIMsg.content?.length || 0,
          content_preview: lastAIMsg.content?.substring(0, 50)
        })
      }

    } catch (error) {
      console.error('❌ 发送文件消息失败:', error)
      console.error('   错误详情:', {
        message: error.message,
        stack: error.stack,
        response: error.response?.data,
        status: error.response?.status
      })
      
      // 尝试移除临时添加的用户消息（如果存在）
      const userMsgIndex = messages.value.findIndex(m => m.id === userMessage?.id)
      if (userMsgIndex !== -1) {
        // 释放临时blob URL
        if (userMessage.file_url && typeof userMessage.file_url === 'string' && userMessage.file_url.startsWith('blob:')) {
          URL.revokeObjectURL(userMessage.file_url)
        }
        if (userMessage.file_urls && Array.isArray(userMessage.file_urls)) {
          userMessage.file_urls.forEach(url => {
            if (url && typeof url === 'string' && url.startsWith('blob:')) {
              URL.revokeObjectURL(url)
            }
          })
        }
        if (userMessage.all_files && Array.isArray(userMessage.all_files)) {
          userMessage.all_files.forEach(file => {
            if (file && file.url && typeof file.url === 'string' && file.url.startsWith('blob:')) {
              URL.revokeObjectURL(file.url)
            }
          })
        }
        messages.value.splice(userMsgIndex, 1)
        console.log('✅ 已移除失败的用户消息')
      }
      
      // 添加错误消息
      const errorMessage = {
        id: Date.now(),
        conversation_id: currentConversationId.value || 0,
        content: `抱歉，文件上传失败：${error.message || '未知错误'}，请稍后重试。`,
        message_type: 'system',
        role: 'system',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      }
      messages.value.push(errorMessage)
      
      throw error
    } finally {
      isLoading.value = false
    }
  }

  /**
   * 加载对话历史
   * @param {string} sid - 会话ID
   */
  const loadConversationHistory = async (sid) => {
    try {
      const response = await chatApi.getConversationMessages(sid)
      // 确保所有消息都有content字段（修复可能为null或undefined的情况）
      messages.value = Array.isArray(response) ? response.map(msg => ({
        ...msg,
        content: msg.content != null ? String(msg.content) : '' // 确保content不为null或undefined
      })) : []
    } catch (error) {
      console.error('加载对话历史失败:', error)
    }
  }

  /**
   * 开始新对话
   */
  const startNewChat = async () => {
    try {
      // 清空当前消息
      messages.value = []
      currentConversationId.value = null
      
      // 清除localStorage中的聊天记录
      localStorage.removeItem('chat-messages')
      localStorage.removeItem('chat-session-id')
      
      // 创建新的会话ID
      const response = await chatApi.createSession()
      sessionId.value = response.session_id
      
      // 保存新的session ID
      localStorage.setItem('chat-session-id', sessionId.value)
      
      console.log('开始新对话:', sessionId.value)
    } catch (error) {
      console.error('创建新对话失败:', error)
      ElMessage.error('创建新对话失败')
    }
  }

  /**
   * 关闭对话
   */
  const closeConversation = async () => {
    if (!sessionId.value) return

    try {
      await chatApi.closeConversation(sessionId.value)
      console.log('对话已关闭')
    } catch (error) {
      console.error('关闭对话失败:', error)
    }
  }

  /**
   * 提交反馈
   * @param {number} rating - 评分(1-5)
   * @param {string} comment - 评论
   */
  const submitFeedback = async (rating, comment) => {
    if (!sessionId.value) return

    try {
      await chatApi.submitFeedback(sessionId.value, { rating, comment })
      ElMessage.success('反馈提交成功')
    } catch (error) {
      console.error('提交反馈失败:', error)
      ElMessage.error('反馈提交失败')
    }
  }

  /**
   * 清空消息
   */
  const clearMessages = () => {
    messages.value = []
  }

  /**
   * 断开连接
   */
  const disconnect = () => {
    isConnected.value = false
    sessionId.value = ''
    currentConversationId.value = null
  }
  
  /**
   * 保存聊天记录到localStorage
   */
  const saveMessages = () => {
    localStorage.setItem('chat-messages', JSON.stringify(messages.value))
    localStorage.setItem('chat-session-id', sessionId.value)
  }

  // ========== 监听消息变化，自动保存 ==========
  watch(messages, () => {
    saveMessages()
  }, { deep: true })
  
  watch(sessionId, () => {
    if (sessionId.value) {
      localStorage.setItem('chat-session-id', sessionId.value)
    }
  })

  /**
   * 获取对话列表
   */
  const loadConversations = async () => {
    loadingConversations.value = true
    try {
      const response = await chatApi.listConversations()
      conversations.value = response || []
      console.log('对话列表加载成功:', conversations.value.length, '条')
      
      // 调试：打印每个对话的详细信息
      console.log('📋 对话列表详情:')
      conversations.value.forEach((conv, index) => {
        console.log(`  ${index + 1}. session_id=${conv.session_id}`)
        console.log(`     title="${conv.title}"`)
        console.log(`     intent="${conv.intent}" (类型: ${typeof conv.intent})`)
        console.log(`     intent_label="${conv.intent_label}"`)
        console.log(`     message_count=${conv.message_count}`)
      })
    } catch (error) {
      console.error('获取对话列表失败:', error)
      ElMessage.error('获取对话列表失败')
    } finally {
      loadingConversations.value = false
    }
  }

  /**
   * 加载指定对话的消息
   * @param {string} targetSessionId - 会话ID
   */
  const loadConversation = async (targetSessionId) => {
    try {
      console.log('开始加载对话:', targetSessionId)
      
      // 获取对话消息
      const messagesResponse = await chatApi.getConversationMessages(targetSessionId, {
        limit: 100,
        offset: 0
      })
      
      console.log('收到消息响应:', messagesResponse)
      
      // 更新session_id和消息列表
      sessionId.value = targetSessionId
      
      // 确保所有消息都有content字段（修复可能为null或undefined的情况）
      const normalizedMessages = Array.isArray(messagesResponse) ? messagesResponse.map(msg => ({
        ...msg,
        content: msg.content != null ? String(msg.content) : '' // 确保content不为null或undefined
      })) : []
      
      messages.value = normalizedMessages
      
      // 保存到localStorage
      localStorage.setItem('chat-session-id', sessionId.value)
      localStorage.setItem('chat-messages', JSON.stringify(messages.value))
      
      console.log('对话加载成功:', targetSessionId, messages.value.length, '条消息')
      
      // 重新加载对话列表以更新标题等信息
      await loadConversations()
      
      return true
    } catch (error) {
      console.error('加载对话失败:', error)
      console.error('错误详情:', error.response?.data || error.message)
      ElMessage.error(error.response?.data?.detail || error.message || '加载对话失败')
      throw error // 重新抛出错误，让调用者知道失败
    }
  }

  /**
   * 创建新对话
   */
  const createNewConversation = async () => {
    try {
      // 创建新的session
      const response = await chatApi.createSession()
      sessionId.value = response.session_id
      messages.value = []
      
      // 保存到localStorage
      localStorage.setItem('chat-session-id', sessionId.value)
      localStorage.setItem('chat-messages', JSON.stringify(messages.value))
      
      // 重新加载对话列表
      await loadConversations()
      
      console.log('新对话创建成功:', sessionId.value)
    } catch (error) {
      console.error('创建新对话失败:', error)
      ElMessage.error('创建新对话失败')
    }
  }

  // 删除对话
  const deleteConversation = async (targetSessionId) => {
    try {
      await chatApi.deleteConversation(targetSessionId)
      // 如果删除的是当前对话，清空消息
      if (targetSessionId === sessionId.value) {
        sessionId.value = ''
        messages.value = []
        localStorage.removeItem('chat-session-id')
        localStorage.removeItem('chat-messages')
      }
      // 重新加载对话列表
      await loadConversations()
      ElMessage.success('对话已删除')
      return true
    } catch (error) {
      console.error('删除对话失败:', error)
      ElMessage.error(error.response?.data?.detail || '删除对话失败')
      return false
    }
  }

  // ========== 返回 ==========
  return {
    // 状态
    messages,
    sessionId,
    isConnected,
    isLoading,
    currentConversationId,
    conversations,
    loadingConversations,
    
    // 计算属性
    connectionStatus,
    lastMessage,
    
    // 方法
    initializeConnection,
    sendMessage,
    sendFileMessage,
    loadConversationHistory,
    startNewChat,
    closeConversation,
    submitFeedback,
    clearMessages,
    disconnect,
    saveMessages,
    loadConversations,
    loadConversation,
    createNewConversation,
    deleteConversation
  }
})