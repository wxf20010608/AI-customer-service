<template>
  <div class="chat-container">
    <!-- 对话列表侧边栏 -->
    <el-drawer
      v-model="showConversationList"
      :title="'历史对话'"
      direction="ltr"
      size="300px"
      :with-header="true"
    >
      <div class="conversation-list-container">
        <el-button 
          type="primary" 
          :icon="Plus" 
          @click="handleCreateNewConversation"
          style="width: 100%; margin-bottom: 16px;"
        >
          新建对话
        </el-button>
        
        <el-divider />
        
        <!-- 搜索和过滤 -->
        <div class="conversation-search">
          <el-input
            v-model="conversationSearchKeyword"
            placeholder="搜索对话..."
            clearable
            @input="handleConversationSearch"
          >
            <template #prefix>
              <el-icon><Search /></el-icon>
            </template>
          </el-input>
          
          <div class="filter-row">
            <el-select 
              v-model="conversationFilterIntent" 
              placeholder="业务类型"
              clearable
              size="small"
              style="width: 48%;"
              @change="handleConversationSearch"
            >
              <el-option label="全部业务" value="" />
              <el-option label="售前咨询" value="pre_sales" />
              <el-option label="售后支持" value="after_sales" />
              <el-option label="订单查询" value="order_query" />
              <el-option label="产品推荐" value="product_recommend" />
              <el-option label="问题解决" value="problem_solve" />
              <el-option label="投诉建议" value="complaint" />
              <el-option label="一般对话" value="chat" />
            </el-select>
            
            <el-date-picker
              v-model="conversationFilterDate"
              type="date"
              placeholder="选择日期"
              clearable
              size="small"
              style="width: 48%;"
              format="YYYY-MM-DD"
              value-format="YYYY-MM-DD"
              @change="handleConversationSearch"
            />
          </div>
        </div>
        
        <div v-loading="chatStore.loadingConversations" class="conversation-list">
          <!-- 搜索结果统计 -->
          <div v-if="conversationSearchKeyword || conversationFilterIntent || conversationFilterDate" class="search-result-info">
            找到 {{ filteredConversations.length }} 个对话
          </div>
          
          <!-- 无结果提示 -->
          <div v-if="filteredConversations.length === 0" class="no-conversations">
            <el-icon size="48" color="#c0c4cc"><Document /></el-icon>
            <p>{{ (conversationSearchKeyword || conversationFilterIntent || conversationFilterDate) ? '未找到匹配的对话' : '暂无对话记录' }}</p>
          </div>
          
          <div 
            v-for="conv in filteredConversations" 
            :key="conv.session_id"
            class="conversation-item"
            :class="{ active: conv.session_id === chatStore.sessionId }"
          >
            <div class="conversation-content" @click="handleSelectConversation(conv.session_id)">
              <div class="conversation-title">
                <!-- 显示标题（包含用户名和业务名字） -->
                <span>{{ conv.title || '新对话' }}</span>
              </div>
              <div class="conversation-meta">
                <el-tag 
                  v-if="conv.intent" 
                  size="small" 
                  :type="getIntentTagType(conv.intent)"
                  :title="`实际intent值: ${conv.intent}`"
                >
                  {{ getIntentLabel(conv.intent, conv.intent_label) }}
                </el-tag>
                <span class="message-count">{{ conv.message_count || 0 }} 条</span>
                <span class="time">
                  {{ formatFullTime(conv.updated_at || conv.created_at) }}
                </span>
              </div>
            </div>
            <el-button
              type="danger"
              circle
              size="small"
              class="delete-btn"
              @click.stop="handleDeleteConversation(conv.session_id)"
              title="删除对话"
            >
              <el-icon><Delete /></el-icon>
            </el-button>
          </div>
          
          <el-empty 
            v-if="!chatStore.loadingConversations && chatStore.conversations.length === 0"
            description="暂无对话记录"
            :image-size="100"
          />
        </div>
      </div>
    </el-drawer>

    <!-- 聊天头部 -->
    <div class="chat-header">
      <div class="header-left">
        <el-avatar :size="40" :src="aiAvatar" />
        <div class="header-info">
          <h3>智能客服系统</h3>
          <span class="status">{{ connectionStatus }}</span>
        </div>
      </div>
      <div class="header-right">
        <!-- 用户信息 -->
        <div v-if="userStore.isAuthenticated" class="user-info">
          <el-avatar :size="32" :src="userStore.userAvatar">
            {{ userStore.userName.charAt(0) }}
          </el-avatar>
          <span class="username">{{ userStore.userName }}</span>
          <el-dropdown @command="handleUserCommand">
            <el-button type="text" class="user-dropdown">
              <el-icon><ArrowDown /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">个人资料</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
        
        <!-- 未登录时显示登录按钮 -->
        <div v-else class="auth-buttons">
          <el-button type="primary" @click="goToLogin">登录</el-button>
          <el-button @click="goToRegister">注册</el-button>
        </div>
        
        <el-button 
          type="success" 
          :icon="Document" 
          circle 
          @click="showConversationList = true"
          title="历史对话"
        />
        <el-button 
          type="primary" 
          :icon="RefreshRight" 
          circle 
          @click="refreshPage"
          title="刷新页面"
        />
        <el-button 
          type="warning" 
          :icon="Promotion" 
          circle 
          @click="startNewChat"
          title="开始新对话"
        />
        <el-button 
          type="info" 
          :icon="Setting" 
          circle 
          @click="showSettings = true"
          title="设置"
        />
      </div>
    </div>

    <!-- 聊天消息区域 -->
    <div class="chat-messages" ref="messagesContainer">
      <div v-if="messages.length === 0" class="welcome-message">
        <el-empty description="开始与智能客服对话吧！">
          <div class="quick-actions">
            <el-button 
              v-for="action in quickActions" 
              :key="action.text"
              type="primary" 
              plain 
              @click="sendQuickMessage(action)"
            >
              {{ action.text }}
            </el-button>
          </div>
        </el-empty>
      </div>

      <div 
        v-for="message in messages" 
        :key="message.id"
        class="message-item"
        :class="{ 'user-message': message.role === 'user', 'assistant-message': message.role === 'assistant' }"
      >
        <div class="message-avatar">
          <el-avatar 
            :size="32" 
            :src="message.role === 'user' ? userStore.userAvatar : aiAvatar"
          >
            <template v-if="message.role === 'user'">
              {{ userStore.userName?.charAt(0) || '用' }}
            </template>
          </el-avatar>
        </div>
        
        <div class="message-content" @contextmenu.prevent="openContextMenu($event, message)">
          <div class="message-header">
            <span class="sender-name">{{ message.role === 'user' ? userStore.userName : 'AI客服' }}</span>
          </div>
          
          <div class="message-body">
            <!-- 已撤回的消息标记 -->
            <div v-if="message.is_recalled" class="recalled-message">
              <el-icon><Warning /></el-icon>
              <span>该消息已被撤回</span>
            </div>
            
            <!-- 正常消息内容（未撤回时才显示） -->
            <template v-if="!message.is_recalled">
              <!-- 文本消息（默认类型，当message_type为text、null或undefined时显示） -->
              <div v-if="!message.message_type || message.message_type === 'text'" class="text-message">
                <!-- 流式输出中的消息显示打字机效果 -->
                <div v-if="message.isStreaming && message.content && message.content.trim()" class="streaming-message">
                  <span class="streaming-content" v-html="formatMessage(message.content)"></span>
                  <span class="streaming-cursor">|</span>
                </div>
                <!-- 显示消息内容（排除空字符串、null和undefined） -->
                <!-- 如果有文件但没有文字内容，则不显示文字区域（文件会在下面单独显示） -->
                <div v-if="message.content && typeof message.content === 'string' && message.content.trim()" v-html="formatMessage(message.content)"></div>
                <!-- 如果没有内容且没有文件，显示提示（不应该出现） -->
                <div v-else-if="!message.file_url && !message.file_urls && (!message.all_files || message.all_files.length === 0)" class="empty-message" style="color: #999; font-style: italic; display: none;">
                  <!-- 空消息，不显示 -->
                </div>
              </div>
              
              <!-- 图片消息（支持多图片） -->
              <div v-else-if="message.message_type === 'image'" class="image-message">
                <!-- 多图片显示 -->
                <div v-if="message.file_urls && message.file_urls.length > 1" class="multiple-images">
                  <div 
                    v-for="(url, index) in message.file_urls" 
                    :key="index"
                    class="image-item"
                  >
                    <el-image 
                      :src="getFileUrl(url)" 
                      :preview-src-list="message.file_urls.map(u => getFileUrl(u))"
                      :initial-index="index"
                      fit="cover"
                      style="max-width: 150px; max-height: 150px; margin: 5px; cursor: pointer; border-radius: 8px;"
                      loading="lazy"
                      :preview-teleported="true"
                    />
                  </div>
                </div>
                <!-- 单图片显示 -->
                <el-image 
                  v-else-if="(message.file_urls && message.file_urls.length === 1) || message.file_url"
                  :src="getFileUrl((message.file_urls && message.file_urls[0]) || message.file_url)" 
                  :preview-src-list="[getFileUrl((message.file_urls && message.file_urls[0]) || message.file_url)]"
                  fit="cover"
                  style="max-width: 300px; max-height: 300px; cursor: pointer; border-radius: 8px;"
                  loading="lazy"
                  :preview-teleported="true"
                >
                  <template #error>
                    <div class="image-error">
                      <el-icon><Picture /></el-icon>
                      <span>图片加载失败</span>
                    </div>
                  </template>
                </el-image>
                <div v-else class="image-placeholder">
                  <el-icon><Picture /></el-icon>
                  <span>图片加载中...</span>
                </div>
                <!-- 只显示用户实际输入的文本内容，不显示自动生成的默认消息 -->
                <p v-if="message.content && message.content.trim() && !message.content.startsWith('上传了') && !message.content.match(/^上传了.*图片.*:/) && message.content !== '[语音消息]'">
                  {{ message.content }}
                </p>
              </div>
              
              <!-- 音频消息 -->
              <div v-else-if="message.message_type === 'audio'" class="audio-message">
                <audio v-if="message.file_url" controls :src="getFileUrl(message.file_url)">
                  您的浏览器不支持音频播放
                </audio>
                <div v-else class="audio-placeholder">
                  <el-icon><VideoPlay /></el-icon>
                  <span>音频文件不可用</span>
                </div>
                <p v-if="message.content && message.content.trim() && message.content !== '[语音消息]'">{{ message.content }}</p>
              </div>
              
              <!-- 文件消息（支持多文件） -->
              <div v-else-if="message.message_type === 'file' || message.message_type === 'mixed'" class="file-message">
                <!-- 多文件显示 -->
                <div v-if="message.all_files && message.all_files.length > 1" class="multiple-files">
                  <a
                    v-for="(file, index) in message.all_files.filter(f => f && f.url)"
                    :key="index"
                    class="file-card"
                    :href="getFileUrl(file.url)"
                    target="_blank"
                    rel="noopener"
                  >
                    <div class="file-icon">
                      <el-icon><Document /></el-icon>
                    </div>
                    <div class="file-info">
                      <span class="file-name">{{ file.filename || '未知文件' }}</span>
                      <span class="file-meta">{{ file.type || 'application/octet-stream' }}</span>
                    </div>
                    <div class="file-action">
                      <el-icon><Download /></el-icon>
                    </div>
                  </a>
                </div>
                <!-- 单文件显示 -->
                <a
                  v-else-if="getMessageFileUrl(message)"
                  class="file-card"
                  :href="getMessageFileUrl(message)"
                  target="_blank"
                  rel="noopener"
                >
                  <div class="file-icon">
                    <el-icon><Document /></el-icon>
                  </div>
                  <div class="file-info">
                    <span class="file-name">{{ getMessageFileName(message) }}</span>
                    <span class="file-meta">{{ getFileMeta(message) }}</span>
                  </div>
                  <div class="file-action">
                    <el-icon><Download /></el-icon>
                  </div>
                </a>
                <div v-else class="file-placeholder">
                  <el-icon><DocumentRemove /></el-icon>
                  <span>文件地址暂不可用</span>
                </div>
                <!-- 只显示用户实际输入的文本内容，不显示自动生成的默认消息 -->
                <p v-if="message.content && message.content.trim() && !message.content.startsWith('上传了') && !message.content.match(/^上传了.*文件.*:/) && message.content !== '[语音消息]'">
                  {{ message.content }}
                </p>
              </div>
            </template>
          </div>

          <div class="message-footer">
            <span class="message-time">{{ formatFullTime(message.created_at) }}</span>
          </div>
          
          <!-- 消息元信息 -->
          <div v-if="message.role === 'assistant' && message.intent" class="message-meta">
            <el-tag size="small" type="info">{{ getIntentLabel(message.intent, message.intent_label) }}</el-tag>
          </div>
        </div>
      </div>

      <!-- 右键菜单 -->
      <div 
        v-if="contextMenu.show" 
        class="context-menu" 
        :style="contextMenu.style"
        @click.stop
        @mouseleave="closeContextMenu"
      >
        <ul>
          <li 
            v-if="contextMenu.message && contextMenu.message.role === 'user' && canRecallMessage(contextMenu.message)"
            @click="recallMessage(contextMenu.message)"
            class="recall-item"
          >
            撤回消息
          </li>
          <li 
            v-if="contextMenu.message && contextMenu.message.role === 'user' && !canRecallMessage(contextMenu.message)"
            class="recall-item disabled"
            title="消息发送超过2分钟，无法撤回"
          >
            撤回消息（已超时）
          </li>
        </ul>
      </div>

      <!-- 点击空白处关闭右键菜单 -->
      <div v-if="contextMenu.show" class="context-menu-overlay" @click="closeContextMenu"></div>

      <!-- AI正在回复指示器 -->
      <div v-if="isTyping || isSending" class="typing-indicator">
        <div class="message-avatar">
          <el-avatar :size="32" :src="aiAvatar" />
        </div>
        <div class="message-content">
          <div class="message-header">
            <span class="sender-name">AI客服</span>
            <span class="message-time typing-time">正在思考中...</span>
          </div>
          <div class="message-body">
            <div class="typing-dots">
              <span></span>
              <span></span>
              <span></span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 输入区域 -->
    <div class="chat-input">
      <!-- 文件上传预览 -->
      <div v-if="uploadPreview && uploadPreview.length > 0" class="upload-preview">
        <div v-for="(preview, index) in uploadPreview" :key="index" class="preview-item">
          <img v-if="preview?.type?.startsWith('image/')" :src="preview.url" alt="预览" />
          <div v-else class="file-preview">
            <el-icon><Document /></el-icon>
            <span>{{ preview?.name || '文件' }}</span>
          </div>
          <el-button 
            type="danger" 
            :icon="Close" 
            circle 
            size="small" 
            @click.stop.prevent="removeUpload(index)"
            class="remove-btn"
            title="删除文件"
          />
        </div>
      </div>

      <!-- 输入框 -->
      <div class="input-container">
        <div class="input-actions">
          <!-- 文件上传 -->
          <el-upload
            ref="uploadRef"
            :show-file-list="false"
            :before-upload="handleFileUpload"
            :on-change="handleFileChange"
            accept="image/*,audio/*,.pdf,.txt"
            multiple
          >
            <el-button :icon="Plus" circle title="上传文件（可多选）" />
          </el-upload>
          
          <!-- 语音录制 -->
          <el-button 
            :icon="Microphone" 
            circle 
            :type="isRecording ? 'danger' : 'default'"
            @click="toggleRecording"
            :title="isRecording ? '点击停止录音' : '点击开始录音'"
          />
        </div>

        <!-- 录音状态指示器 -->
        <div v-if="isRecording" class="recording-indicator">
          <el-icon class="recording-icon"><Microphone /></el-icon>
          <div class="recording-info">
            <span>录音中... {{ recordingDuration }}s</span>
            <div v-if="recognizedText" class="recognized-text">
              识别中：{{ recognizedText }}
            </div>
          </div>
          <div class="recording-controls">
            <el-button size="small" type="primary" @click="stopRecording">完成</el-button>
            <el-button size="small" type="danger" @click="cancelRecording">取消</el-button>
          </div>
        </div>

        <el-input
          v-model="inputMessage"
          type="textarea"
          :rows="2"
          placeholder="输入消息..."
          @keydown.enter.exact="handleEnterKey"
          @keydown.enter.shift.exact="handleShiftEnter"
          :disabled="isSending || isRecording"
          resize="none"
        />

        <el-button 
          type="primary" 
          :icon="Promotion" 
          @click="sendMessage"
          :disabled="((!inputMessage || !inputMessage.trim()) && (!uploadPreview || (Array.isArray(uploadPreview) && uploadPreview.length === 0))) || isSending"
        >
          发送
        </el-button>
      </div>
    </div>

    <!-- 设置对话框 -->
    <el-dialog v-model="showSettings" title="设置" width="400px">
      <el-form label-width="80px">
        <el-form-item label="主题">
          <el-switch v-model="isDarkMode" @change="toggleTheme" />
          <span style="margin-left: 10px;">{{ isDarkMode ? '深色' : '浅色' }}</span>
        </el-form-item>
        <el-form-item label="字体大小">
          <el-slider v-model="fontSize" :min="12" :max="20" @change="updateFontSize" />
        </el-form-item>
        <el-form-item label="自动滚动">
          <el-switch v-model="autoScroll" />
        </el-form-item>
      </el-form>
    </el-dialog>

    <!-- 录音选择对话框 -->
    <el-dialog v-model="showRecordingOptions" title="录音完成 - 请选择发送方式" width="500px" :close-on-click-modal="false">
      <div class="recording-options">
        <!-- 识别的文字 -->
        <div v-if="recognizedText.trim()" class="recognized-section">
          <h4>🔤 识别的文字：</h4>
          <div class="recognized-content">{{ recognizedText }}</div>
          <p class="tip">✅ 文字已自动填入输入框，您可以编辑后发送文字消息</p>
        </div>
        
        <div v-else class="no-text-section">
          <p class="no-text-tip">⚠️ 未识别到文字内容，您可以直接发送语音消息或尝试语音转文字</p>
        </div>
        
        <!-- 录音预览 -->
        <div class="audio-section">
          <h4>🎵 录音预览：</h4>
          <audio 
            v-if="recordedAudioUrl" 
            :src="recordedAudioUrl"
            controls 
            controlsList="nodownload"
            style="width: 100%; outline: none;"
            @error="handleAudioError"
            @loadedmetadata="handleAudioLoaded"
          >
            您的浏览器不支持音频播放
          </audio>
          <p v-if="!recordedAudioUrl" class="tip" style="color: #e6a23c;">⚠️ 录音预览加载中...</p>
          <p v-else class="tip">🎤 您可以播放预览录音内容（点击播放按钮）</p>
        </div>
        
        <!-- 操作按钮 -->
        <div class="action-buttons">
          <el-button @click="closeRecordingOptions">❌ 取消</el-button>
          <el-button 
            v-if="!recognizedText.trim() && !isTranscribing"
            type="info" 
            @click="transcribeAudio"
            :icon="Document"
            :loading="isTranscribing"
          >
            🔤 语音转文字
          </el-button>
          <el-button 
            v-if="recognizedText.trim()" 
            type="primary" 
            @click="sendTextMessage"
            :icon="Promotion"
          >
            📝 发送文字
          </el-button>
          <el-button 
            type="success" 
            @click="sendVoiceMessage"
            :icon="Microphone"
            :disabled="isTranscribing"
          >
            🎤 发送语音
          </el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch, reactive } from 'vue'
import { 
  RefreshRight, 
  Setting, 
  Plus, 
  Microphone, 
  Promotion, 
  Close, 
  Document,
  DocumentRemove,
  Download,
  ArrowDown,
  Delete,
  Warning,
  Search
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRouter } from 'vue-router'
import { useChatStore } from '../stores/chat'
import { useUserStore } from '../stores/user'
import { formatDistanceToNow } from 'date-fns'
import { zhCN } from 'date-fns/locale'
import { marked } from 'marked'
import * as chatAPI from '../api/chat'

const router = useRouter()
const chatStore = useChatStore()
const userStore = useUserStore()
const aiAvatar = '/ai客服-copy.png'

// 响应式数据
const inputMessage = ref('')
const messagesContainer = ref(null)
const uploadRef = ref()
const uploadPreview = ref([])  // 改为数组支持多个文件
const isRecording = ref(false)
const recordingDuration = ref(0)
const isSending = ref(false)
const isTyping = ref(false)
const showSettings = ref(false)
const showConversationList = ref(false)
const isDarkMode = ref(false)
const fontSize = ref(14)
const autoScroll = ref(true)

// 对话列表搜索和过滤
const conversationSearchKeyword = ref('')
const conversationFilterIntent = ref('')
const conversationFilterDate = ref('')

// 右键菜单状态
const contextMenu = reactive({
  show: false,
  style: { top: '0px', left: '0px' },
  message: null
})

// 计算属性
const messages = computed(() => chatStore.messages)
const connectionStatus = computed(() => chatStore.connectionStatus)

// 过滤后的对话列表
const filteredConversations = computed(() => {
  let result = chatStore.conversations || []
  
  // 调试：打印所有对话的intent值
  console.log('🔍 对话过滤 - 原始数据:', result.map(conv => ({
    session_id: conv.session_id,
    title: conv.title,
    intent: conv.intent,
    intent_type: typeof conv.intent
  })))
  
  // 按关键词搜索（标题）
  if (conversationSearchKeyword.value && conversationSearchKeyword.value.trim()) {
    const keyword = conversationSearchKeyword.value.trim().toLowerCase()
    result = result.filter(conv => {
      const title = (conv.title || '').toLowerCase()
      return title.includes(keyword)
    })
    console.log('🔍 按标题搜索后:', result.length, '个对话')
  }
  
  // 按业务类型过滤
  if (conversationFilterIntent.value) {
    console.log('🔍 过滤业务类型:', conversationFilterIntent.value)
    result = result.filter(conv => {
      const match = conv.intent === conversationFilterIntent.value
      console.log('  对话:', conv.session_id, 'intent:', conv.intent, '匹配:', match)
      return match
    })
    console.log('🔍 按业务类型过滤后:', result.length, '个对话')
  }
  
  // 按日期过滤
  if (conversationFilterDate.value) {
    result = result.filter(conv => {
      const convDate = parseTime(conv.updated_at || conv.created_at)
      if (!convDate) return false
      
      const filterDate = new Date(conversationFilterDate.value)
      // 比较年月日，忽略时分秒
      const match = convDate.getFullYear() === filterDate.getFullYear() &&
             convDate.getMonth() === filterDate.getMonth() &&
             convDate.getDate() === filterDate.getDate()
      return match
    })
    console.log('🔍 按日期过滤后:', result.length, '个对话')
  }
  
  console.log('🔍 最终过滤结果:', result.length, '个对话')
  return result
})

// 快捷操作和意图标签由后端统一管理，前端只负责展示
const quickActions = ref([])
const intentLabels = ref({})

// 从后端加载快捷操作和意图标签
const loadQuickActions = async () => {
  try {
    const response = await chatAPI.getQuickActions()
    quickActions.value = response.quick_actions || []
  } catch (error) {
    console.error('加载快捷操作失败:', error)
  }
}

// 从后端加载意图标签映射
const loadIntentLabels = async () => {
  try {
    const response = await chatAPI.getIntents()
    if (response.intents && Array.isArray(response.intents)) {
      // 构建意图标签映射
      const labels = {}
      response.intents.forEach(intent => {
        labels[intent.name] = intent.display
      })
      intentLabels.value = labels
    }
  } catch (error) {
    console.error('加载意图标签失败:', error)
  }
}

// 生命周期
// 浏览器后退处理函数
let handlePopState = null

onMounted(async () => {
  try {
    console.log('🚀 ChatView开始初始化...')
    
    // 首先加载设置（同步操作，不会失败）
    loadSettings()
    
    // 滚动到底部（如果已经有消息）
    nextTick(() => {
      scrollToBottom()
    })
    
    // 从后端加载快捷操作和意图标签（不阻塞页面渲染）
    try {
      await loadQuickActions()
      console.log('✅ 快捷操作加载完成')
    } catch (error) {
      console.warn('⚠️ 快捷操作加载失败（继续加载页面）:', error)
    }
    
    try {
      await loadIntentLabels()
      console.log('✅ 意图标签加载完成')
    } catch (error) {
      console.warn('⚠️ 意图标签加载失败（继续加载页面）:', error)
    }
    
    // 检查用户认证状态（不阻塞页面）
    try {
      await userStore.checkAuth()
      console.log('✅ 用户认证检查完成')
    } catch (error) {
      console.warn('⚠️ 用户认证检查失败（继续加载页面）:', error)
    }
    
    // 如果没有session_id，初始化连接（不阻塞页面）
    if (!chatStore.sessionId) {
      try {
        await chatStore.initializeConnection()
        console.log('✅ 聊天连接初始化完成')
      } catch (error) {
        console.warn('⚠️ 聊天连接初始化失败（继续加载页面）:', error)
        // 即使初始化失败，也尝试继续
      }
    } else {
      console.log('✅ 已存在session_id，跳过连接初始化')
    }
    
    // 加载对话列表（不阻塞页面）
    try {
      await chatStore.loadConversations()
      console.log('✅ 对话列表加载完成')
    } catch (error) {
      console.warn('⚠️ 对话列表加载失败（继续加载页面）:', error)
    }
    
    // 添加浏览器后退处理
    // 推送一个新的历史状态，这样后退时可以拦截
    window.history.pushState({ page: 'chat' }, '', window.location.href)
    
    // 监听popstate事件（浏览器后退/前进）
    handlePopState = (event) => {
      console.log('🔙 检测到浏览器后退')
      // 后退时跳转到首页
      router.push('/')
    }
    
    window.addEventListener('popstate', handlePopState)
    
    console.log('✅ ChatView初始化完成, session_id:', chatStore.sessionId)
    console.log('✅ 聊天记录已恢复:', chatStore.messages.length, '条消息')
  } catch (error) {
    console.error('❌ ChatView初始化出错:', error)
    // 即使出错也允许页面显示，避免完全空白
    ElMessage.error('页面初始化遇到问题，但您可以继续使用')
  }
})

// 组件卸载时移除监听和保存设置
onUnmounted(() => {
  if (handlePopState) {
    window.removeEventListener('popstate', handlePopState)
    console.log('🧹 已清理浏览器后退监听器')
  }
  saveSettings()
})

// 监听消息变化，自动滚动
watch(messages, () => {
  if (autoScroll.value) {
    nextTick(() => scrollToBottom())
  }
}, { deep: true })

// 方法
const currentIntent = ref(null)
const sendMessage = async (messageData = null) => {
  // 防止重复提交
  if (isSending.value) {
    console.log('⚠️ 正在发送中，请勿重复点击')
    return
  }
  
  // 如果传入了消息数据（如语音消息），使用传入的数据
  if (messageData) {
    isSending.value = true
    isTyping.value = true
    
    try {
      // 发送到后端
      const response = await chatAPI.sendMessage({
        message: messageData.message,
        session_id: chatStore.sessionId,
        user_id: null,
        message_type: messageData.message_type,
        file_url: messageData.file_url,
        file_name: messageData.file_name
      })
      
      // 先添加用户消息到本地（立即显示）
      const userMessage = {
        id: Date.now(), // 临时ID，后端会返回真实ID
        conversation_id: chatStore.currentConversationId || 0,
        content: String(messageData.message || ''), // 确保content是字符串
        message_type: messageData.message_type || 'text',
        role: 'user',
        file_url: messageData.file_url,
        file_name: messageData.file_name,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      }
      chatStore.messages.push(userMessage)
      
      // 立即触发视图更新（使用requestAnimationFrame确保立即渲染）
      await nextTick()
      await new Promise(resolve => requestAnimationFrame(resolve))
      await new Promise(resolve => requestAnimationFrame(resolve))
      // 不等待额外延迟，立即发送API请求
      
      // 更新用户消息ID（使用后端返回的真实ID）
      const userMsgIndex = chatStore.messages.findIndex(m => m.id === userMessage.id)
      if (userMsgIndex !== -1 && response.user_message_id) {
        chatStore.messages[userMsgIndex].id = response.user_message_id
      }
      
      // 调试：检查响应结构
      console.log('📥 ChatView收到API响应:', {
        message_id: response.message_id,
        response: response.response,
        response_type: typeof response.response,
        response_length: response.response?.length,
        full_response: response
      })
      
      // 提取AI响应内容（尝试多种可能的字段名）
      const aiResponseContent = response.response || response.message || response.data?.response || response.data?.message || ''
      console.log('📝 ChatView提取的AI响应内容:', {
        extracted_content: aiResponseContent,
        type: typeof aiResponseContent,
        length: aiResponseContent?.length || 0
      })
      
      // 如果提取的内容为空，使用fallback
      const finalAiResponse = aiResponseContent && aiResponseContent.trim() 
        ? aiResponseContent 
        : '抱歉，我暂时无法生成回复，请稍后再试或联系人工客服。'
      
      // 添加AI响应（在用户消息显示后）
      const aiMessage = {
        id: response.message_id,
        conversation_id: chatStore.currentConversationId || 0,
        content: String(finalAiResponse || ''), // 确保content是字符串，不为undefined
        message_type: 'text',
        role: 'assistant',
        intent: response.intent,
        confidence: response.confidence,
        processing_time: response.processing_time,
        metadata: response.metadata,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      }
      console.log('✅ ChatView创建的AI消息:', {
        content: aiMessage.content,
        content_length: aiMessage.content?.length || 0
      })
      chatStore.messages.push(aiMessage)
      
    } catch (error) {
      ElMessage.error('发送消息失败')
      console.error('发送消息失败:', error)
    } finally {
      isSending.value = false
      isTyping.value = false
    }
    return
  }
  
  console.log('=== 开始发送消息 ===')
  console.log('输入消息:', inputMessage.value)
  console.log('上传预览:', uploadPreview.value)
  
  // 如果没有文件也没有文本内容，不发送（但允许store处理空文本消息）
  const hasFiles = Array.isArray(uploadPreview.value) ? uploadPreview.value.length > 0 : uploadPreview.value !== null
  if (!hasFiles && !inputMessage.value) {
    console.log('没有内容可发送，返回')
    ElMessage.warning('请输入消息或选择文件')
    return
  }
  
  isSending.value = true
  isTyping.value = true
  
  // 先保存输入内容和文件（保留原始内容，让store处理空字符串）
  const messageContent = inputMessage.value ? inputMessage.value.trim() : ''
  const filesToUpload = Array.isArray(uploadPreview.value) ? uploadPreview.value.map(p => p.file) : (uploadPreview.value ? [uploadPreview.value.file] : [])
  
  console.log('准备发送 - 消息内容:', messageContent, '文件数量:', filesToUpload.length)
  
  // 先清除输入框，但保留文件预览直到发送成功
  inputMessage.value = ''
  
  try {
    if (filesToUpload.length > 0) {
      // 发送文件消息（支持多文件）
      console.log('📤 发送文件消息，文件数量:', filesToUpload.length)
      filesToUpload.forEach((f, idx) => {
        console.log(`  文件${idx+1}:`, f.name, f.type)
      })
      console.log('  附加消息:', messageContent || '(空，将使用默认消息)')
      
      // 传入文件数组，让sendFileMessage处理
      await chatStore.sendFileMessage(filesToUpload, messageContent || undefined)
      console.log('✅ 文件消息发送成功')
      
      // 发送成功后才清除文件预览
      removeUpload()  // 删除所有文件
    } else {
      // 发送文本消息（使用普通API，不采用流式）
      console.log('📤 发送文本消息:', messageContent || '(空，将使用默认值)')
      await chatStore.sendMessage(messageContent || '', currentIntent.value)
      console.log('✅ 文本消息发送成功')
      currentIntent.value = null
      // 完成后滚动到底部
      nextTick(() => {
        scrollToBottom()
      })
    }
  } catch (error) {
    console.error('❌ 发送消息失败:', error)
    console.error('   错误详情:', {
      message: error.message,
      stack: error.stack,
      response: error.response?.data,
      status: error.response?.status
    })
    
    let errorMessage = '发送消息失败'
    if (error.message && error.message.includes('Cannot read properties of undefined')) {
      errorMessage = '文件上传失败：文件信息处理错误，请重试'
      console.error('❌ 检测到文件URL访问错误，可能是文件信息格式不正确')
    } else if (error.response?.status === 422) {
      errorMessage = '消息格式错误，请检查输入'
    } else if (error.response?.data?.detail) {
      errorMessage += ': ' + error.response.data.detail
    } else if (error.message) {
      // 截取错误消息的前100个字符，避免显示过长
      const msg = error.message.length > 100 ? error.message.substring(0, 100) + '...' : error.message
      errorMessage += ': ' + msg
    }
    
    ElMessage.error(errorMessage)
    
    // 发送失败时恢复输入内容
    inputMessage.value = messageContent
    // 文件预览保持不变，让用户可以重试
  } finally {
    // 确保一定会解除loading状态
    console.log('🔄 清理发送状态')
    isSending.value = false
    isTyping.value = false
  }
}

const sendQuickMessage = (action) => {
  currentIntent.value = action.intent || null
  inputMessage.value = action.text
  sendMessage()
}

const handleEnterKey = (event) => {
  event.preventDefault()
  sendMessage()
}

const handleShiftEnter = (event) => {
  // Shift+Enter 换行，不发送消息
  const textarea = event.target
  if (!textarea || textarea.tagName !== 'TEXTAREA') {
    return
  }
  const start = textarea.selectionStart
  const end = textarea.selectionEnd
  inputMessage.value = inputMessage.value.substring(0, start) + '\n' + inputMessage.value.substring(end)
  
  nextTick(() => {
    textarea.selectionStart = textarea.selectionEnd = start + 1
  })
}

// 右键菜单
const openContextMenu = (e, message) => {
  contextMenu.show = true
  contextMenu.style = { top: e.clientY + 'px', left: e.clientX + 'px' }
  contextMenu.message = message
}
const closeContextMenu = () => {
  contextMenu.show = false
  contextMenu.message = null
}

// 检查消息是否可以在2分钟内撤回
const canRecallMessage = (msg) => {
  if (!msg || msg.role !== 'user') {
    console.log('消息不可撤回: 消息不存在或不是用户消息')
    return false
  }
  
  // 检查消息ID是否是时间戳（旧消息）
  const isTimestampId = typeof msg.id === 'number' && msg.id > 1000000000000
  if (isTimestampId) {
    console.log('消息不可撤回: 是时间戳ID（旧消息）')
    return false
  }
  
  // 检查消息发送时间是否在2分钟内
  if (!msg.created_at) {
    console.log('消息不可撤回: 没有创建时间')
    return false
  }
  
  try {
    const messageTime = new Date(msg.created_at)
    const now = new Date()
    
    // 检查时间是否有效
    if (isNaN(messageTime.getTime())) {
      console.error('消息时间无效:', msg.created_at)
      return false
    }
    
    const timeDiff = (now - messageTime) / 1000 // 秒数
    
    // 只允许撤回2分钟（120秒）内的消息，允许1秒的误差
    const canRecall = timeDiff <= 121 // 121秒，稍微宽松一点避免边界问题
    console.log(`消息撤回检查: 消息时间=${messageTime.toISOString()}, 当前时间=${now.toISOString()}, 时间差=${timeDiff.toFixed(2)}秒, 可撤回=${canRecall}`)
    
    return canRecall
  } catch (error) {
    console.error('检查消息撤回时间失败:', error, msg)
    return false
  }
}
const deleteMessage = (msg) => {
  if (!msg) return
  const idx = chatStore.messages.findIndex(m => m.id === msg.id)
  if (idx !== -1) {
    chatStore.messages.splice(idx, 1)
  }
  closeContextMenu()
}
const recallMessage = async (msg) => {
  if (!msg) return
  
  // 仅允许撤回用户自己的消息
  if (msg.role !== 'user') {
    ElMessage.warning('仅可撤回自己发送的消息')
    closeContextMenu()
    return
  }
  
  // 检查是否可以撤回（2分钟内）
  if (!canRecallMessage(msg)) {
    // 计算时间差
    let timeInfo = '超过2分钟'
    if (msg.created_at) {
      try {
        const messageTime = new Date(msg.created_at)
        const now = new Date()
        const timeDiffMinutes = Math.floor((now - messageTime) / 1000 / 60)
        timeInfo = `已过去${timeDiffMinutes}分钟`
      } catch (e) {
        // 忽略时间计算错误
      }
    }
    ElMessage.warning(`消息${timeInfo}，无法撤回（仅可撤回2分钟内的消息）`)
    closeContextMenu()
    return
  }
  
  // 确认撤回
  try {
    await ElMessageBox.confirm(
      '确定要撤回这条消息吗？撤回后消息内容将填充到输入框，可以重新编辑发送。',
      '撤回消息',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
  } catch {
    closeContextMenu()
    return
  }
  
  try {
    // 检查消息ID是否是时间戳（旧消息）
    const isTimestampId = typeof msg.id === 'number' && msg.id > 1000000000000
    
    if (isTimestampId) {
      ElMessage.warning('该消息无法撤回，可能是历史消息。请刷新页面后重试。')
      closeContextMenu()
      return
    }
    
    // 保存消息内容（用于填充到输入框）
    const messageContent = msg.content || ''
    const messageType = msg.message_type || 'text'
    
    // 调用后端API撤回消息
    await chatAPI.recallMessage(chatStore.sessionId, msg.id)
    
    // 标记消息为已撤回并删除内容，但保留消息框架显示撤回标记
    const idx = chatStore.messages.findIndex(m => m.id === msg.id)
    if (idx !== -1) {
      // 标记为已撤回
      chatStore.messages[idx].is_recalled = true
      // 删除消息内容（设为null，避免显示"消息内容为空"）
      chatStore.messages[idx].content = null
      // 删除文件相关的内容
      chatStore.messages[idx].file_url = null
      chatStore.messages[idx].file_name = null
      // 保持消息的基本结构（id, role, created_at等）以便显示撤回标记
    }
    
    // 将消息内容填充到输入框，允许重新编辑发送
    if (messageContent) {
      inputMessage.value = messageContent
      // 聚焦到输入框
      await nextTick()
      const textarea = document.querySelector('.chat-input textarea')
      if (textarea) {
        textarea.focus()
        // 移动光标到末尾
        textarea.setSelectionRange(textarea.value.length, textarea.value.length)
      }
      ElMessage.success('消息已撤回，内容已填充到输入框，可以重新编辑发送')
    } else {
      ElMessage.success('消息已撤回')
    }
  } catch (error) {
    console.error('撤回消息失败:', error)
    
    // 根据错误类型给出友好提示
    let errorMessage = '撤回消息失败'
    if (error.response?.status === 404) {
      errorMessage = '消息不存在，可能是历史消息或已被删除'
    } else if (error.response?.status === 403) {
      errorMessage = error.response.data?.detail || '无法撤回此消息'
    } else if (error.response?.data?.detail) {
      errorMessage = error.response.data.detail
    } else if (error.message) {
      errorMessage = error.message
    }
    
    ElMessage.error(errorMessage)
  } finally {
    closeContextMenu()
  }
}
const editMessage = (msg) => {
  if (!msg || msg.role !== 'user') return
  inputMessage.value = msg.content || ''
  closeContextMenu()
}

const handleFileUpload = (file) => {
  // 阻止自动上传，由 handleFileChange 处理
  return false
}

const handleFileChange = (file, fileList) => {
  try {
    console.log('=== 处理文件变更 ===')
    console.log('当前文件:', file.name, file.type, file.size)
    console.log('文件列表长度:', fileList.length)
    
    // 初始化数组
    if (!Array.isArray(uploadPreview.value)) {
      uploadPreview.value = []
    }
    
    // 处理所有文件
    uploadPreview.value = fileList.map(f => {
      const fileObj = f.raw || f
      
      // 验证文件大小（10MB）
      if (fileObj.size > 10 * 1024 * 1024) {
        ElMessage.error(`文件 ${f.name} 大小超过10MB`)
        return null
      }
      
      // 验证文件类型
      const fileType = fileObj.type || ''
      const allowedTypes = ['image/', 'audio/', 'application/pdf', 'text/']
      if (!allowedTypes.some(type => fileType.startsWith(type))) {
        ElMessage.error(`文件 ${f.name} 类型不支持`)
        return null
      }
      
      return {
        file: fileObj,
        name: f.name,
        type: fileType,
        url: fileType.startsWith('image/') ? URL.createObjectURL(fileObj) : null
      }
    }).filter(item => item !== null)
    
    console.log('✓ 文件预览已更新，共', uploadPreview.value.length, '个文件')
    if (uploadPreview.value.length > 0) {
      ElMessage.success(`已选择 ${uploadPreview.value.length} 个文件`)
    }
  } catch (error) {
    console.error('❌ 处理文件变更时出错:', error)
    ElMessage.error('文件处理失败: ' + error.message)
    uploadPreview.value = []
  }
}

const removeUpload = (index) => {
  try {
    console.log('=== 删除上传的文件 ===', index)
    
    // 兼容处理：如果 index 为 undefined，删除所有
    if (index === undefined) {
      if (Array.isArray(uploadPreview.value)) {
        uploadPreview.value.forEach(preview => {
          if (preview?.url) {
            URL.revokeObjectURL(preview.url)
          }
        })
      } else if (uploadPreview.value?.url) {
        URL.revokeObjectURL(uploadPreview.value.url)
      }
      uploadPreview.value = []
      
      // 重置上传组件
      if (uploadRef.value) {
        uploadRef.value.clearFiles()
        console.log('✓ 上传组件已重置')
      }
      return
    }
    
    // 删除指定索引的文件
    if (Array.isArray(uploadPreview.value) && uploadPreview.value[index]) {
      if (uploadPreview.value[index]?.url) {
        URL.revokeObjectURL(uploadPreview.value[index].url)
      }
      uploadPreview.value.splice(index, 1)
      
      // 同时从 el-upload 的文件列表中移除
      if (uploadRef.value && uploadRef.value.fileList) {
        uploadRef.value.fileList.splice(index, 1)
      }
      
      console.log('✓ 文件已删除，剩余', uploadPreview.value.length, '个文件')
    }
  } catch (error) {
    console.error('❌ 删除文件时出错:', error)
    // 即使出错也要清空状态，防止界面卡死
    uploadPreview.value = []
    ElMessage.warning('删除文件失败，但已重置')
  }
}

// 语音录制相关
let mediaRecorder = null
let audioChunks = []
let recordingTimer = null
let audioStream = null
let speechRecognition = null
const recognizedText = ref('')
const showRecordingOptions = ref(false)
const recordedAudioFile = ref(null)
const recordedAudioUrl = ref('')
const isTranscribing = ref(false)  // 语音转文字加载状态

const toggleRecording = () => {
  if (isRecording.value) {
    stopRecording()
  } else {
    startRecording()
  }
}

const startRecording = async () => {
  try {
    // 请求麦克风权限
    audioStream = await navigator.mediaDevices.getUserMedia({ audio: true })
    
    // 初始化语音识别
    await initSpeechRecognition()
    
    // 创建MediaRecorder
    mediaRecorder = new MediaRecorder(audioStream)
    audioChunks = []
    recordingDuration.value = 0
    recognizedText.value = ''
    
    // 监听数据可用事件
    mediaRecorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        audioChunks.push(event.data)
      }
    }
    
    // 监听录制停止事件
    mediaRecorder.onstop = async () => {
      console.log('录音停止事件触发')
      
      // 停止计时器
      if (recordingTimer) {
        clearInterval(recordingTimer)
        recordingTimer = null
      }
      
      // 停止语音识别
      if (speechRecognition) {
        speechRecognition.stop()
      }
      
      // 停止所有音轨
      if (audioStream) {
        audioStream.getTracks().forEach(track => track.stop())
        audioStream = null
      }
      
      // 将识别到的文字显示在输入框中
      if (recognizedText.value.trim()) {
        inputMessage.value = recognizedText.value
        console.log('识别文字已填入输入框:', recognizedText.value)
      }
      
      // 如果有录音数据，显示选择对话框
      if (audioChunks.length > 0) {
        console.log('✅ 录音数据收集完成:', {
          chunks: audioChunks.length,
          totalSize: audioChunks.reduce((sum, chunk) => sum + chunk.size, 0)
        })
        
        // 创建音频文件用于预览和发送
        const audioBlob = new Blob(audioChunks, { type: 'audio/webm' })
        recordedAudioFile.value = new File([audioBlob], `recording_${Date.now()}.webm`, {
          type: 'audio/webm'
        })
        recordedAudioUrl.value = URL.createObjectURL(audioBlob)
        
        console.log('✅ 录音文件创建成功:', {
          fileName: recordedAudioFile.value.name,
          fileSize: recordedAudioFile.value.size,
          blobSize: audioBlob.size,
          blobType: audioBlob.type,
          url: recordedAudioUrl.value,
          urlType: typeof recordedAudioUrl.value
        })
        
        // 延迟显示对话框，确保状态更新完成
        await nextTick()
        showRecordingOptions.value = true
        console.log('✅ 录音选择对话框已显示')
        
        // 再次确认URL是否有效
        console.log('🔍 验证recordedAudioUrl:', {
          value: recordedAudioUrl.value,
          hasValue: !!recordedAudioUrl.value,
          length: recordedAudioUrl.value?.length
        })
      } else {
        console.log('❌ 没有录音数据')
        ElMessage.warning('录音数据为空，请重新录音')
      }
      
      recordingDuration.value = 0
    }
    
    // 开始录制 - 设置时间片以确保数据收集
    mediaRecorder.start(1000) // 每1秒收集一次数据
    isRecording.value = true
    
    // 启动语音识别
    if (speechRecognition) {
      try {
        speechRecognition.start()
        console.log('✅ 语音识别已启动')
      } catch (error) {
        console.error('❌ 启动语音识别失败:', error)
        ElMessage.warning('语音识别启动失败，但录音继续')
      }
    } else {
      console.log('⚠️ 语音识别未初始化或浏览器不支持')
      ElMessage.info('当前浏览器不支持语音识别，仅录音')
    }
    
    // 启动计时器
    recordingTimer = setInterval(() => {
      recordingDuration.value++
      
      // 最长录音60秒
      if (recordingDuration.value >= 60) {
        stopRecording()
        ElMessage.warning('录音时长已达上限（60秒）')
      }
    }, 1000)
    
    ElMessage.success('开始录音...')
    
  } catch (error) {
    console.error('录音失败:', error)
    if (error.name === 'NotAllowedError') {
      ElMessage.error('请允许使用麦克风权限')
    } else if (error.name === 'NotFoundError') {
      ElMessage.error('未检测到麦克风设备')
    } else {
      ElMessage.error('录音启动失败: ' + error.message)
    }
    isRecording.value = false
  }
}

const stopRecording = () => {
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    mediaRecorder.stop()
    isRecording.value = false
    ElMessage.success('录音已停止，正在处理...')
  }
}

const cancelRecording = () => {
  // 清空录音数据
  audioChunks = []
  recognizedText.value = ''
  
  // 停止录制
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    // 移除onstop事件处理器，避免上传
    mediaRecorder.onstop = () => {
      if (recordingTimer) {
        clearInterval(recordingTimer)
        recordingTimer = null
      }
      if (speechRecognition) {
        speechRecognition.stop()
      }
      if (audioStream) {
        audioStream.getTracks().forEach(track => track.stop())
        audioStream = null
      }
      recordingDuration.value = 0
      recognizedText.value = ''
    }
    
    mediaRecorder.stop()
  }
  
  isRecording.value = false
  ElMessage.info('录音已取消')
}

// 发送文字消息
const sendTextMessage = async () => {
  if (inputMessage.value.trim()) {
    await sendMessage()
    closeRecordingOptions()
  }
}

// 发送语音消息
const sendVoiceMessage = async () => {
  console.log('🎤 准备发送语音消息', recordedAudioFile.value)
  
  if (!recordedAudioFile.value) {
    ElMessage.warning('没有录音文件可发送')
    return
  }
  
  try {
    console.log('📤 开始上传语音文件')
    await uploadAudioFile(recordedAudioFile.value)
    console.log('✅ 语音消息上传成功，关闭对话框')
    closeRecordingOptions()
  } catch (error) {
    console.error('❌ 发送语音消息失败:', error)
    ElMessage.error('发送语音消息失败: ' + (error.message || '未知错误'))
    // 不关闭对话框，让用户可以重试
  }
}

// 语音识别API调用示例（可选功能）
const recognizeAudioFromUrl = async (audioUrl) => {
  try {
    console.log('开始语音识别:', audioUrl)
    const response = await chatAPI.recognizeAudioFromUrl(audioUrl)
    console.log('语音识别结果:', response)
    
    if (response.success && response.data.recognized_text) {
      // 将识别结果填入输入框
      inputMessage.value = response.data.recognized_text
      ElMessage.success('语音识别完成')
    } else {
      ElMessage.warning('语音识别失败')
    }
     } catch (error) {
      console.error('语音识别失败:', error)
      ElMessage.error('语音识别失败: ' + (error.response?.data?.detail || error.message))
    }
}

// 语音转文字（使用后端API）- 仅识别，不发送消息
const transcribeAudio = async () => {
  if (!recordedAudioFile.value) {
    ElMessage.warning('没有录音文件可识别')
    return
  }
  
  isTranscribing.value = true
  ElMessage.info('正在识别语音，请稍候...')
  
  try {
    console.log('🔤 开始后端语音识别:', recordedAudioFile.value.name)
    
    // 先上传文件，使用一个临时session_id（不发送给AI）
    const tempSessionId = 'transcribe-only-' + Date.now()
    const formData = new FormData()
    formData.append('file', recordedAudioFile.value)
    formData.append('session_id', tempSessionId)
    formData.append('message', '这是一段语音消息')  // 使用默认消息触发识别
    
    // 调用上传接口，但获取识别结果后不继续处理AI响应
    const response = await chatAPI.sendFileMessage(formData)
    console.log('✅ 语音识别响应:', response)
    
    // 从响应的metadata中获取识别文字
    if (response && response.metadata && response.metadata.recognized_text) {
      const recognized_text = response.metadata.recognized_text
      
      if (recognized_text && recognized_text.trim()) {
        recognizedText.value = recognized_text
        inputMessage.value = recognized_text
        ElMessage.success('语音转文字成功！文字已填入输入框，您可以编辑后发送')
        console.log('✅ 识别文字:', recognized_text)
      } else {
        ElMessage.warning('识别到的文字为空')
      }
    } else {
      // 如果metadata中没有，说明识别失败
      ElMessage.warning('未识别到文字内容，请检查音频质量或重试')
    }
  } catch (error) {
    console.error('❌ 语音转文字失败:', error)
    ElMessage.error('语音转文字失败: ' + (error.response?.data?.detail || error.message || '未知错误'))
  } finally {
    isTranscribing.value = false
  }
}

// 关闭录音选择对话框
// 音频加载成功
const handleAudioLoaded = (event) => {
  console.log('✅ 录音预览加载成功:', {
    duration: event.target.duration,
    src: event.target.src,
    readyState: event.target.readyState
  })
}

// 音频加载错误
const handleAudioError = (event) => {
  console.error('❌ 录音预览加载失败:', {
    error: event.target.error,
    src: event.target.src,
    networkState: event.target.networkState
  })
  ElMessage.error('录音预览加载失败，但您仍可以发送语音消息')
}

const closeRecordingOptions = () => {
  console.log('🔄 关闭录音选择对话框')
  showRecordingOptions.value = false
  recognizedText.value = ''
  recordedAudioFile.value = null
  if (recordedAudioUrl.value) {
    URL.revokeObjectURL(recordedAudioUrl.value)
    recordedAudioUrl.value = ''
  }
  // 清除输入框中的识别文字
  inputMessage.value = ''
  
  // 重置录音状态，允许再次录音
  isRecording.value = false
  recordingDuration.value = 0
  console.log('✅ 录音状态已重置，可以再次录音')
}

// 初始化语音识别
const initSpeechRecognition = async () => {
  return new Promise((resolve, reject) => {
    // 检查浏览器支持
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    
    if (!SpeechRecognition) {
      console.warn('浏览器不支持语音识别，将使用音频上传模式')
      resolve()
      return
    }
    
    try {
      speechRecognition = new SpeechRecognition()
      
      // 配置语音识别
      speechRecognition.continuous = true  // 持续识别
      speechRecognition.interimResults = true  // 显示中间结果
      speechRecognition.lang = 'zh-CN'  // 中文识别
      
      // 监听识别结果
      speechRecognition.onresult = (event) => {
        console.log('🎤 收到语音识别结果')
        let finalTranscript = ''
        let interimTranscript = ''
        
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const transcript = event.results[i][0].transcript
          const confidence = event.results[i][0].confidence
          const isFinal = event.results[i].isFinal
          
          console.log(`  结果[${i}]: "${transcript}" | 置信度: ${confidence} | 最终: ${isFinal}`)
          
          if (isFinal) {
            finalTranscript += transcript
          } else {
            interimTranscript += transcript
          }
        }
        
        // 更新识别文本并实时显示在输入框中
        if (finalTranscript) {
          recognizedText.value = finalTranscript
          inputMessage.value = finalTranscript
          console.log('✅ 最终识别文字:', finalTranscript)
        } else if (interimTranscript) {
          recognizedText.value = interimTranscript
          inputMessage.value = interimTranscript
          console.log('⏳ 临时识别文字:', interimTranscript)
        }
      }
      
      // 监听错误
      speechRecognition.onerror = (event) => {
        console.error('❌ 语音识别错误')
        console.error('  错误类型:', event.error)
        console.error('  错误消息:', event.message)
        
        if (event.error === 'not-allowed') {
          ElMessage.error('语音识别权限被拒绝，请允许浏览器访问麦克风')
        } else if (event.error === 'network') {
          ElMessage.error('网络错误，语音识别失败')
        } else if (event.error === 'no-speech') {
          console.log('⚠️ 未检测到语音输入')
        } else {
          console.error('其他错误:', event.error)
        }
      }
      
      // 监听结束
      speechRecognition.onend = () => {
        console.log('语音识别结束')
      }
      
      resolve()
      
    } catch (error) {
      console.error('语音识别初始化失败:', error)
      resolve()  // 不阻塞录音功能
    }
  })
}

const uploadAudioFile = async (audioFile) => {
  try {
    console.log('🎤 开始发送语音消息:', audioFile.name, '大小:', audioFile.size)
    isSending.value = true
    isTyping.value = true
    
    // 验证音频文件
    if (!audioFile || !audioFile.name) {
      throw new Error('音频文件无效')
    }
    
    // 添加用户语音消息到本地显示
    const userMessage = {
      id: Date.now(),
      conversation_id: chatStore.currentConversationId || 0,
      content: '[语音消息]',
      message_type: 'audio',
      role: 'user',
      file_url: URL.createObjectURL(audioFile),
      file_name: audioFile.name,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    }
    chatStore.messages.push(userMessage)
    
    // 创建FormData用于上传和聊天（使用files参数名，与后端保持一致）
    const formData = new FormData()
    formData.append('files', audioFile)  // 修复：使用'files'而不是'file'，因为后端期望List[UploadFile]
    formData.append('session_id', chatStore.sessionId)
    formData.append('message', recognizedText.value || '发送了一段语音消息')
    // user_id不添加，后端会处理为None
    
    console.log('📤 FormData创建完成')
    console.log('  session_id:', chatStore.sessionId)
    console.log('  message:', recognizedText.value || '[语音消息]')
    console.log('  file:', audioFile.name, audioFile.type, audioFile.size)
    console.log('  FormData keys:', Array.from(formData.keys()))
    console.log('📡 调用upload-and-chat API')
    
    // 直接使用upload-and-chat API
    const response = await chatAPI.sendFileMessage(formData)
    console.log('✅ 收到API响应:', response)
    console.log('  响应数据:', JSON.stringify(response, null, 2))
    
    // 检查响应格式
    if (!response) {
      throw new Error('API响应为空')
    }
    
    // 更新用户消息ID（使用后端返回的真实ID）
    const userMsgIndex = chatStore.messages.findIndex(m => m.id === userMessage.id)
    if (userMsgIndex !== -1 && response.user_message_id) {
      chatStore.messages[userMsgIndex].id = response.user_message_id
      console.log('✅ 更新语音消息ID:', {
        old_id: userMessage.id,
        new_id: response.user_message_id
      })
    }
    
    // 安全地处理响应数据
    const aiResponse = response.response || response.message || response.data?.response || '收到您的语音消息'
    console.log('  AI回复内容:', aiResponse)
    
    const aiMessage = {
      id: response.message_id || Date.now() + 1,
      conversation_id: chatStore.currentConversationId || 0,
      content: aiResponse,
      message_type: 'text',
      role: 'assistant',
      intent: response.intent || null,
      confidence: typeof response.confidence === 'number' ? response.confidence : null,
      processing_time: response.processing_time || null,
      metadata: response.metadata || {},
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    }
    
    console.log('  添加AI消息到聊天:', aiMessage.content)
    chatStore.messages.push(aiMessage)
    
    // 滚动到底部以显示新消息
    nextTick(() => scrollToBottom())
    
    ElMessage.success('语音消息发送成功')
    
  } catch (error) {
    console.error('❌ 语音消息发送失败:', error)
    console.error('  错误详情:', error.response?.data || error.message)
    console.error('  状态码:', error.response?.status)
    
    let errorMessage = '语音消息发送失败'
    if (error.response?.status === 422) {
      // 422错误通常是参数验证失败
      const detail = error.response?.data?.detail
      if (Array.isArray(detail)) {
        // FastAPI验证错误格式
        const errors = detail.map(e => `${e.loc?.join('.')}: ${e.msg}`).join('; ')
        errorMessage = `语音消息格式错误: ${errors}`
      } else if (typeof detail === 'string') {
        errorMessage = `语音消息格式错误: ${detail}`
      } else {
        errorMessage = '语音消息格式错误，请检查文件格式和参数'
      }
    } else if (error.message && error.message.includes('setAttribute')) {
      errorMessage = '语音消息数据格式错误，请重试'
    } else if (error.response?.data?.detail) {
      errorMessage += ': ' + error.response.data.detail
    } else if (error.message) {
      errorMessage += ': ' + error.message
    }
    
    ElMessage.error(errorMessage)
    
    // 发送失败时从消息列表中移除用户消息（如果已添加）
    const userMsgIndex = chatStore.messages.findIndex(m => m.id === userMessage.id)
    if (userMsgIndex !== -1) {
      chatStore.messages.splice(userMsgIndex, 1)
    }
  } finally {
    isSending.value = false
    isTyping.value = false
  }
}

const startNewChat = async () => {
  console.log('🔄 点击刷新按钮')
  
  try {
    await ElMessageBox.confirm('确定要开始新的对话吗？', '开始新对话', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    
    console.log('✅ 用户确认开始新对话')
    await chatStore.createNewConversation()
    ElMessage.success('已开始新对话')
    console.log('✅ 新对话已开始')
  } catch (error) {
    console.log('⚠️ 用户取消或操作失败:', error)
  }
}

const refreshPage = () => {
  console.log('🔁 刷新当前界面')
  window.location.reload()
}

// 处理新建对话
const handleCreateNewConversation = async () => {
  try {
    await chatStore.createNewConversation()
    showConversationList.value = false
    ElMessage.success('新对话已创建')
  } catch (error) {
    console.error('创建新对话失败:', error)
  }
}

// 处理选择对话
const handleSelectConversation = async (sessionId) => {
  try {
    await chatStore.loadConversation(sessionId)
    showConversationList.value = false
    ElMessage.success('对话已加载')
    // 滚动到底部
    nextTick(() => {
      scrollToBottom()
    })
  } catch (error) {
    console.error('加载对话失败:', error)
    // 错误消息已在store中显示，这里不需要再次显示
  }
}

// 处理删除对话
const handleDeleteConversation = async (sessionId) => {
  try {
    await ElMessageBox.confirm(
      '确定要删除此对话吗？删除后将无法恢复。',
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    
    const success = await chatStore.deleteConversation(sessionId)
    if (success) {
      showConversationList.value = false
    }
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除对话失败:', error)
    }
  }
}

const scrollToBottom = () => {
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

// 格式化为完整时间戳
const formatFullTime = (time) => {
  if (!time) return ''
  try {
    const date = parseTime(time)
    if (!date) return '时间无效'
    
    const now = new Date()
    const isToday = date.getFullYear() === now.getFullYear() &&
                    date.getMonth() === now.getMonth() &&
                    date.getDate() === now.getDate()
    
    const year = date.getFullYear()
    const month = String(date.getMonth() + 1).padStart(2, '0')
    const day = String(date.getDate()).padStart(2, '0')
    const hours = String(date.getHours()).padStart(2, '0')
    const minutes = String(date.getMinutes()).padStart(2, '0')
    const seconds = String(date.getSeconds()).padStart(2, '0')
    
    // 如果是今天，只显示时间；否则显示完整日期时间
    if (isToday) {
      return `${hours}:${minutes}:${seconds}`
    } else {
      return `${year}-${month}-${day} ${hours}:${minutes}:${seconds}`
    }
  } catch (error) {
    console.error('格式化完整时间失败:', error)
    return '时间无效'
  }
}

// 解析时间字符串为Date对象
const parseTime = (time) => {
  if (!time) return null
  const timeStr = typeof time === 'string' ? time : time.toString()
  
  // 尝试直接解析
  let date = new Date(timeStr)
  if (!isNaN(date.getTime())) return date
  
  // 尝试添加Z（UTC标识）
  date = new Date(timeStr + 'Z')
  if (!isNaN(date.getTime())) return date
  
  return null
}

const formatTime = (time) => {
  if (!time) return ''
  try {
    const date = parseTime(time)
    if (!date) return '时间无效'
    
    // formatDistanceToNow会自动转换为本地时间
    return formatDistanceToNow(date, { 
      addSuffix: true, 
      locale: zhCN 
    })
  } catch (error) {
    console.error('格式化时间失败:', error)
    return '时间无效'
  }
}

const formatMessage = (content) => {
  // 调试日志
  console.log('📝 formatMessage 调用:', { content, type: typeof content, isNull: content === null, isUndefined: content === undefined })
  
  // null 或 undefined 返回空
  if (content == null) {
    console.warn('formatMessage: content为null或undefined')
    return ''
  }
  
  let text = content
  
  // 如果不是字符串，尝试转换
  if (typeof content !== 'string') {
    try {
      text = JSON.stringify(content)
      console.log('formatMessage: 非字符串已转换:', text)
    } catch {
      text = String(content)
    }
  }
  
  // 确保是字符串类型
  if (typeof text !== 'string') {
    text = String(text)
  }
  
  try {
    const formatted = marked(text, { breaks: true, gfm: true })
    const result = formatted || text
    console.log('formatMessage: 格式化结果长度:', result ? result.length : 0)
    return result
  } catch (error) {
    console.error('Markdown解析错误:', error, '内容:', text)
    return String(text).replace(/</g, '&lt;').replace(/>/g, '&gt;')
  }
}

// 获取意图标签（优先使用后端返回的intent_label，如果没有则使用本地映射）
const getIntentLabel = (intent, intentLabel = null) => {
  // 优先使用后端返回的intent_label（后端统一管理）
  if (intentLabel) {
    return intentLabel
  }
  // 如果没有，尝试从本地映射获取（兼容旧数据或离线场景）
  if (intent && intentLabels.value[intent]) {
    return intentLabels.value[intent]
  }
  // 最后返回意图名称本身
  return intent || '未知'
}

// 获取意图对应的标签类型（用于显示不同颜色）
const getIntentTagType = (intent) => {
  const typeMap = {
    'pre_sales': 'primary',      // 蓝色 - 售前
    'after_sales': 'warning',    // 橙色 - 售后
    'order_query': 'success',    // 绿色 - 订单
    'product_recommend': 'info', // 灰色 - 产品推荐
    'problem_solve': 'danger',   // 红色 - 问题解决
    'complaint': 'danger',       // 红色 - 投诉
    'chat': ''                   // 默认 - 闲聊
  }
  return typeMap[intent] || ''
}

// 处理对话列表搜索（防抖处理）
let searchTimer = null
const handleConversationSearch = () => {
  // 清除之前的定时器
  if (searchTimer) {
    clearTimeout(searchTimer)
  }
  
  // 防抖：300ms后执行搜索
  searchTimer = setTimeout(() => {
    console.log('🔍 对话搜索/过滤:', {
      keyword: conversationSearchKeyword.value,
      intent: conversationFilterIntent.value,
      date: conversationFilterDate.value,
      total: chatStore.conversations?.length || 0,
      filtered: filteredConversations.value.length
    })
  }, 300)
}

// 获取文件URL（处理相对路径和完整URL）
const getFileUrl = (url) => {
  if (!url) return ''
  
  // 如果已经是完整URL（http/https开头），直接返回
  if (url.startsWith('http://') || url.startsWith('https://')) {
    return url
  }
  
  // 如果是blob URL，直接返回（用于本地预览）
  if (url.startsWith('blob:')) {
    return url
  }
  
  // 处理/uploads路径 - vite代理会转发到后端
  if (url.startsWith('/uploads/')) {
    return url
  }
  
  // 如果已经有/api前缀，直接返回
  if (url.startsWith('/api/')) {
    return url
  }
  
  // 其他相对路径，尝试添加/uploads（如果是文件路径）
  if (url.includes('uploads') || url.includes('audio') || url.includes('images') || url.includes('documents')) {
    return url.startsWith('/') ? url : `/${url}`
  }
  
  // 如果路径以/开头但不是/uploads，尝试作为相对路径处理
  if (url.startsWith('/')) {
    return url
  }
  
  // 最后兜底：尝试添加/uploads前缀（常见情况）
  return `/uploads/${url}`
}

const getMessageFileUrl = (message) => {
  if (!message) return ''
  
  // 优先使用 file_urls（多文件）
  if (message.file_urls && Array.isArray(message.file_urls) && message.file_urls.length > 0) {
    const firstUrl = message.file_urls.find(url => url !== null && url !== undefined && url !== '')
    if (firstUrl) {
      return getFileUrl(firstUrl)
    }
  }
  
  // 检查 all_files 数组中的第一个有效文件
  if (message.all_files && Array.isArray(message.all_files) && message.all_files.length > 0) {
    const firstFile = message.all_files.find(f => f && f.url && f.url !== '')
    if (firstFile && firstFile.url) {
      return getFileUrl(firstFile.url)
    }
  }
  
  // 单文件情况
  const candidates = [
    message.file_url,
    message.metadata?.file_url,
    message.metadata?.fileInfo?.url,
    message.metadata?.file?.url,
    message.file_info?.url
  ].filter(url => url !== null && url !== undefined && url !== '')
  
  // 检查 file_info.files（多文件情况）
  if (message.file_info?.files && Array.isArray(message.file_info.files) && message.file_info.files.length > 0) {
    const firstFileInFiles = message.file_info.files.find(f => f && f.url)
    if (firstFileInFiles && firstFileInFiles.url) {
      candidates.push(firstFileInFiles.url)
    }
  }
  
  if (!candidates.length) {
    return ''
  }
  
  return getFileUrl(candidates[0])
}

const getMessageFileName = (message) => {
  if (!message) return '下载文件'
  return (
    message.file_name ||
    message.metadata?.file_name ||
    message.metadata?.fileInfo?.name ||
    message.metadata?.file?.name ||
    '下载文件'
  )
}

const formatFileSize = (bytes) => {
  if (typeof bytes !== 'number' || bytes <= 0) return null
  const units = ['B', 'KB', 'MB', 'GB']
  let size = bytes
  let unitIndex = 0
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024
    unitIndex++
  }
  return `${size % 1 === 0 ? size : size.toFixed(1)} ${units[unitIndex]}`
}

const getFileMeta = (message) => {
  const filename = getMessageFileName(message)
  const ext = filename.includes('.') ? filename.split('.').pop().toUpperCase() : 'FILE'
  const sizeCandidate = [
    message.file_size,
    message.metadata?.file_size,
    message.metadata?.file?.size,
    message.metadata?.fileInfo?.size
  ].find(value => typeof value === 'number' && value > 0)
  
  const sizeText = formatFileSize(sizeCandidate)
  return sizeText ? `${ext} · ${sizeText}` : ext
}

const toggleTheme = () => {
  document.documentElement.classList.toggle('dark', isDarkMode.value)
}

const updateFontSize = () => {
  document.documentElement.style.setProperty('--chat-font-size', `${fontSize.value}px`)
}

const loadSettings = () => {
  const settings = localStorage.getItem('chat-settings')
  if (settings) {
    const parsed = JSON.parse(settings)
    isDarkMode.value = parsed.isDarkMode || false
    fontSize.value = parsed.fontSize || 14
    autoScroll.value = parsed.autoScroll !== false
    
    toggleTheme()
    updateFontSize()
  }
}

const saveSettings = () => {
  const settings = {
    isDarkMode: isDarkMode.value,
    fontSize: fontSize.value,
    autoScroll: autoScroll.value
  }
  localStorage.setItem('chat-settings', JSON.stringify(settings))
}

// 用户相关方法
const goToLogin = () => {
  router.push('/login')
}

const goToRegister = () => {
  router.push('/register')
}

const handleUserCommand = async (command) => {
  console.log('🔧 用户命令:', command)
  
  try {
    switch (command) {
      case 'profile':
        console.log('📝 跳转到个人资料页面')
        router.push('/profile')
        break
        
      case 'logout':
        console.log('🚪 开始退出登录流程')
        try {
          await ElMessageBox.confirm('确定要退出登录吗？', '确认', {
            confirmButtonText: '确定',
            cancelButtonText: '取消',
            type: 'warning'
          })
          
          console.log('✅ 用户确认退出')
          await userStore.logout()
          ElMessage.success('已退出登录')
          console.log('✅ 退出成功，跳转到登录页')
          
          // 跳转到登录页面
          router.push('/login')
        } catch (error) {
          console.log('⚠️ 用户取消退出或退出失败:', error)
        }
        break
        
      default:
        console.log('⚠️ 未知命令:', command)
    }
  } catch (error) {
    console.error('❌ 处理用户命令时出错:', error)
    ElMessage.error('操作失败: ' + error.message)
  }
}
</script>

<style scoped>
.chat-container {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #f5f7fa;
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  background: white;
  border-bottom: 1px solid #e4e7ed;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-info h3 {
  margin: 0;
  font-size: 16px;
  color: #303133;
}

.status {
  font-size: 12px;
  color: #67c23a;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.1);
}

.username {
  font-size: 14px;
  color: #303133;
  font-weight: 500;
}

.user-dropdown {
  padding: 4px !important;
  margin-left: 4px;
}

.auth-buttons {
  display: flex;
  gap: 8px;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  background: #f5f7fa;
}

.welcome-message {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 100%;
}

.quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
  margin-top: 16px;
}

.message-item {
  display: flex;
  margin-bottom: 20px;
  animation: fadeIn 0.3s ease-in;
}

.user-message {
  justify-content: flex-end;
}

/* 用户消息：头像在右侧 */
.user-message .message-avatar {
  order: 2;
}

.user-message .message-content {
  order: 1;
  background: #409eff;
  color: white;
  margin-left: 60px;
}

.assistant-message .message-content {
  background: white;
  margin-right: 60px;
  color: #303133;
}

.assistant-message .text-message {
  color: #303133;
}

.message-avatar {
  flex-shrink: 0;
  margin: 0 8px;
}

.message-content {
  max-width: 70%;
  padding: 12px 16px;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.message-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 12px;
  opacity: 0.8;
}

.message-body {
  font-size: var(--chat-font-size, 14px);
  line-height: 1.5;
}

.text-message {
  word-wrap: break-word;
}

.text-message * {
  color: inherit !important;
}

.text-message p {
  margin: 8px 0;
  line-height: 1.6;
}

.text-message ul,
.text-message ol {
  margin: 8px 0;
  padding-left: 20px;
}

.text-message li {
  margin: 4px 0;
}

.image-message,
.audio-message,
.file-message {
  margin-top: 8px;
}

.image-message .multiple-images {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.image-message .image-item {
  position: relative;
  border-radius: 8px;
  overflow: hidden;
  transition: transform 0.2s ease;
}

.image-message .image-item:hover {
  transform: scale(1.02);
}

.image-message .image-placeholder,
.image-message .image-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: #f5f7fa;
  border-radius: 8px;
  color: #909399;
  gap: 8px;
}

.image-message .image-error {
  background: #fef0f0;
  color: #f56c6c;
}

.image-message .el-image {
  display: block;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.image-message .el-image:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.file-message .file-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 14px;
  background: linear-gradient(135deg, #f4f9ff 0%, #ffffff 100%);
  border: 1px solid #d7e6ff;
  box-shadow: 0 6px 18px -12px rgba(64, 158, 255, 0.6);
  text-decoration: none;
  transition: all 0.2s ease;
}

.file-message .file-card:hover {
  border-color: #409eff;
  box-shadow: 0 10px 24px -12px rgba(64, 158, 255, 0.75);
  transform: translateY(-2px);
}

.file-message .file-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  background: rgba(64, 158, 255, 0.12);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409eff;
  flex-shrink: 0;
}

.file-message .file-icon .el-icon {
  font-size: 24px;
}

.file-message .file-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.file-message .file-name {
  font-size: 14px;
  font-weight: 600;
  color: #1f2d3d;
  line-height: 1.4;
  word-break: break-all;
}

.file-message .file-meta {
  font-size: 12px;
  color: #7f8fa4;
  letter-spacing: 0.3px;
}

.file-message .file-action {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409eff;
  background: rgba(64, 158, 255, 0.12);
  width: 32px;
  height: 32px;
  border-radius: 50%;
  flex-shrink: 0;
}

.file-message .file-action .el-icon {
  font-size: 18px;
}

.file-message .file-placeholder {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  border-radius: 12px;
  background: #f5f7fa;
  color: #909399;
  font-size: 13px;
  border: 1px dashed #dcdfe6;
}

.file-message .file-placeholder .el-icon {
  font-size: 18px;
  color: #c0c4cc;
}

.recalled-message {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #909399;
  font-style: italic;
  padding: 8px 12px;
  background: #f5f7fa;
  border-radius: 6px;
  border-left: 3px solid #e4e7ed;
}

.message-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  font-size: 12px;
}

.confidence {
  color: #909399;
}

.typing-indicator {
  display: flex;
  align-items: center;
  margin-bottom: 20px;
  animation: fadeIn 0.3s ease-in;
}

.typing-indicator .message-content {
  background: white;
  margin-right: 60px;
  color: #303133;
}

.typing-indicator .message-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 12px;
}

.typing-indicator .message-header .sender-name {
  font-weight: 500;
  color: #409eff;
}

.typing-indicator .message-header .message-time {
  color: #909399;
}

.typing-dots {
  display: flex;
  gap: 4px;
}

.typing-dots span {
  width: 8px;
  height: 8px;
  background: #409eff;
  border-radius: 50%;
  animation: typing 1.4s infinite;
}

.typing-dots span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-dots span:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 60%, 100% {
    transform: translateY(0);
    opacity: 0.5;
  }
  30% {
    transform: translateY(-10px);
    opacity: 1;
  }
}

.chat-input {
  background: white;
  border-top: 1px solid #e4e7ed;
  padding: 16px 20px;
}

.upload-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  padding: 8px;
  background: #fafbfc;
  border-radius: 8px;
  border: 1px dashed #dcdfe6;
}

.preview-item {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px;
  background: white;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
  transition: all 0.2s ease;
}

.preview-item:hover {
  border-color: #409eff;
  box-shadow: 0 4px 8px rgba(64, 158, 255, 0.15);
}

.preview-item img {
  max-width: 80px;
  max-height: 80px;
  border-radius: 4px;
  object-fit: cover;
}

.preview-item .file-preview {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  color: #606266;
}

.preview-item .file-preview .el-icon {
  font-size: 20px;
  color: #409eff;
}

.preview-item .remove-btn {
  position: absolute;
  top: -8px;
  right: -8px;
  z-index: 10;
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
}

.file-preview {
  display: flex;
  align-items: center;
  gap: 8px;
}

.input-container {
  display: flex;
  align-items: flex-end;
  gap: 12px;
}

.input-actions {
  display: flex;
  gap: 8px;
}

.input-container .el-textarea {
  flex: 1;
}

.input-container .el-textarea .el-textarea__inner {
  color: #303133 !important;
  font-weight: 500;
  font-size: 14px;
  line-height: 1.5;
}

.input-container .el-textarea .el-textarea__inner::placeholder {
  color: #909399 !important;
  font-weight: 400;
}

.recording-indicator {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: #fef0f0;
  border: 1px solid #fde2e2;
  border-radius: 8px;
  margin-bottom: 8px;
  animation: pulse 1.5s ease-in-out infinite;
}

.recording-controls {
  display: flex;
  gap: 8px;
}

.recording-icon {
  color: #f56c6c;
  font-size: 20px;
  animation: recording-pulse 1s ease-in-out infinite;
  flex-shrink: 0;
}

.recording-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.recognized-text {
  font-size: 12px;
  color: #666;
  background: rgba(255, 255, 255, 0.8);
  padding: 4px 8px;
  border-radius: 4px;
  max-height: 40px;
  overflow-y: auto;
}

@keyframes recording-pulse {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.6;
    transform: scale(1.1);
  }
}

@keyframes pulse {
  0%, 100% {
    background: #fef0f0;
  }
  50% {
    background: #fde2e2;
  }
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes typing {
  0%, 60%, 100% {
    transform: translateY(0);
  }
  30% {
    transform: translateY(-10px);
  }
}

/* 录音选择对话框样式 */
.recording-options {
  padding: 20px 0;
}

.recognized-section {
  margin-bottom: 20px;
}

.recognized-section h4 {
  margin: 0 0 10px 0;
  color: #303133;
  font-size: 16px;
}

.recognized-content {
  background: #f5f7fa;
  border: 1px solid #dcdfe6;
  border-radius: 8px;
  padding: 12px;
  margin-bottom: 8px;
  color: #606266;
  line-height: 1.5;
  min-height: 40px;
}

.tip {
  font-size: 12px;
  color: #909399;
  margin: 0;
}

.no-text-section {
  margin-bottom: 20px;
  padding: 16px;
  background: #f9f9f9;
  border-radius: 8px;
  border-left: 4px solid #e6a23c;
}

.no-text-tip {
  font-size: 14px;
  color: #e6a23c;
  margin: 0;
  font-weight: 500;
}

.audio-section {
  margin-bottom: 20px;
}

.audio-section h4 {
  margin: 0 0 10px 0;
  color: #303133;
  font-size: 16px;
}

.action-buttons {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid #ebeef5;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .chat-messages {
    padding: 12px;
  }
  
  .message-content {
    max-width: 85%;
  }
  
  .user-message .message-content {
    margin-left: 40px;
  }
  
  .assistant-message .message-content {
    margin-right: 40px;
  }
  
  .chat-input {
    padding: 12px;
  }
  
  .input-container {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  
  .input-actions {
    justify-content: center;
  }

  .action-buttons {
    flex-direction: column;
  }
  
  .action-buttons .el-button {
    width: 100%;
  }
}

/* 对话列表样式 */
.conversation-list-container {
  padding: 0;
}

/* 对话搜索框样式 */
.conversation-search {
  padding: 0 16px 16px 16px;
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
}

.conversation-search .el-input {
  margin-bottom: 12px;
}

.filter-row {
  display: flex;
  gap: 8px;
  justify-content: space-between;
}

/* 搜索结果信息 */
.search-result-info {
  padding: 8px 16px;
  font-size: 12px;
  color: #909399;
  background: #f0f2f5;
  text-align: center;
  border-bottom: 1px solid #ebeef5;
}

/* 无对话提示 */
.no-conversations {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
  color: #909399;
  text-align: center;
}

.no-conversations p {
  margin-top: 16px;
  font-size: 14px;
}

.conversation-list {
  max-height: calc(100vh - 280px); /* 减少高度为搜索框留空间 */
  overflow-y: auto;
}

.conversation-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid #eee;
  transition: background-color 0.2s;
  position: relative;
}

.conversation-item:hover {
  background-color: #f5f7fa;
}

.conversation-item.active {
  background-color: #e6f7ff;
  border-left: 3px solid #409eff;
}

.conversation-content {
  flex: 1;
  cursor: pointer;
  min-width: 0;
}

.conversation-item .delete-btn {
  opacity: 0;
  transition: opacity 0.2s;
  margin-left: 8px;
}

.conversation-item:hover .delete-btn {
  opacity: 1;
}

.conversation-title {
  font-size: 14px;
  font-weight: 500;
  color: #303133;
  margin-bottom: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.conversation-title .intent-label {
  color: #409eff;
  font-weight: 600;
}

.conversation-meta {
  display: flex;
  justify-content: flex-start;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #909399;
  margin-top: 8px;
  flex-wrap: wrap;
}

.message-count {
  color: #606266;
  font-size: 12px;
}

.time {
  color: #909399;
  font-size: 11px;
  font-family: 'Courier New', monospace; /* 使用等宽字体，时间戳更清晰 */
  white-space: nowrap; /* 时间戳不换行 */
  margin-left: auto; /* 时间靠右对齐 */
}

/* 消息头部样式 */
.message-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.sender-name {
  font-weight: 600;
  font-size: 14px;
  color: #303133;
}

.message-time {
  font-size: 11px;
  font-weight: 600;
  color: #606266;
  font-family: 'Courier New', monospace; /* 使用等宽字体，时间戳更清晰 */
  white-space: nowrap; /* 时间戳不换行 */
}

.typing-time {
  color: #666666;
}

.message-footer {
  display: flex;
  margin-top: 6px;
}

.assistant-message .message-footer {
  justify-content: flex-start;
}

.user-message .message-footer {
  justify-content: flex-end;
}

/* 流式消息样式 */
.streaming-message {
  display: inline-block;
}

.streaming-content {
  animation: fadeIn 0.3s ease-in;
}

.streaming-cursor {
  display: inline-block;
  animation: blink 1s infinite;
  color: #409eff;
  font-weight: bold;
  margin-left: 2px;
}

@keyframes blink {
  0%, 50% { opacity: 1; }
  51%, 100% { opacity: 0; }
}

/* 右键菜单样式 */
.context-menu {
  position: fixed;
  z-index: 2000;
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
}
.context-menu ul {
  list-style: none;
  padding: 6px 0;
  margin: 0;
}
.context-menu li {
  padding: 8px 16px;
  cursor: pointer;
  font-size: 13px;
  color: #606266;
  transition: all 0.2s;
}
.context-menu li:hover:not(.disabled) {
  background: #f5f7fa;
  color: #409eff;
}
.context-menu li.disabled {
  color: #c0c4cc;
  cursor: not-allowed;
  opacity: 0.6;
}
.context-menu li.disabled:hover {
  background: transparent;
  color: #c0c4cc;
}
.context-menu-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 1999;
  background: transparent;
}
</style>
