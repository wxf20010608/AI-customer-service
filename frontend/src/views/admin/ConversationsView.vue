<template>
  <div class="conversations">
    <h1>对话管理</h1>
    <el-table :data="conversations" style="width: 100%">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="user" label="用户" />
      <el-table-column prop="messages" label="消息数" />
      <el-table-column prop="created_at" label="创建时间" />
      <el-table-column label="操作" width="180">
        <template #default="scope">
          <el-button size="small" @click="viewConversation(scope.row)">查看</el-button>
          <el-button size="small" type="danger" @click="deleteConversation(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'

const conversations = ref([])

onMounted(() => {
  // TODO: 从API获取对话列表
  conversations.value = []
})

const viewConversation = (row) => {
  ElMessage.info('查看对话：' + row.id)
}

const deleteConversation = (row) => {
  ElMessage.warning('删除对话：' + row.id)
}
</script>

<style scoped>
.conversations h1 {
  margin-bottom: 20px;
}
</style>

