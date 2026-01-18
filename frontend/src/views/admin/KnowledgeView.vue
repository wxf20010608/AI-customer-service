<template>
  <div class="knowledge">
    <h1>知识库管理</h1>
    <el-button type="primary" @click="addKnowledge">添加知识</el-button>
    <el-table :data="knowledgeList" style="width: 100%; margin-top: 20px;">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="title" label="标题" />
      <el-table-column prop="category" label="分类" />
      <el-table-column prop="created_at" label="创建时间" />
      <el-table-column label="操作" width="180">
        <template #default="scope">
          <el-button size="small" @click="editKnowledge(scope.row)">编辑</el-button>
          <el-button size="small" type="danger" @click="deleteKnowledge(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'

const knowledgeList = ref([])

onMounted(() => {
  // TODO: 从API获取知识库列表
  knowledgeList.value = []
})

const addKnowledge = () => {
  ElMessage.info('添加知识')
}

const editKnowledge = (row) => {
  ElMessage.info('编辑知识：' + row.title)
}

const deleteKnowledge = (row) => {
  ElMessage.warning('删除知识：' + row.title)
}
</script>

<style scoped>
.knowledge h1 {
  margin-bottom: 20px;
}
</style>

