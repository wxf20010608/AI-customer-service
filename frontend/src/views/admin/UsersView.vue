<template>
  <div class="users">
    <h1>用户管理</h1>
    <el-table :data="users" style="width: 100%">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="username" label="用户名" />
      <el-table-column prop="email" label="邮箱" />
      <el-table-column prop="role" label="角色" />
      <el-table-column prop="created_at" label="注册时间" />
      <el-table-column label="操作" width="180">
        <template #default="scope">
          <el-button size="small" @click="editUser(scope.row)">编辑</el-button>
          <el-button size="small" type="danger" @click="deleteUser(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'

const users = ref([])

onMounted(() => {
  // TODO: 从API获取用户列表
  users.value = []
})

const editUser = (row) => {
  ElMessage.info('编辑用户：' + row.username)
}

const deleteUser = (row) => {
  ElMessage.warning('删除用户：' + row.username)
}
</script>

<style scoped>
.users h1 {
  margin-bottom: 20px;
}
</style>

