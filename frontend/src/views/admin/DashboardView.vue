<template>
  <div class="dashboard">
    <h1>数据概览</h1>
    <el-row :gutter="20">
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="总对话数" :value="stats.totalConversations" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="总用户数" :value="stats.totalUsers" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="今日对话" :value="stats.todayConversations" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <el-statistic title="活跃用户" :value="stats.activeUsers" />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'

const stats = ref({
  totalConversations: 0,
  totalUsers: 0,
  todayConversations: 0,
  activeUsers: 0
})

onMounted(() => {
  // TODO: 从API获取统计数据
  stats.value = {
    totalConversations: 1234,
    totalUsers: 567,
    todayConversations: 89,
    activeUsers: 45
  }
})
</script>

<style scoped>
.dashboard h1 {
  margin-bottom: 20px;
}
</style>

