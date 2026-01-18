import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '../stores/user'

const routes = [
  {
    path: '/',
    name: 'Home',
    redirect: '/help'
  },
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('../views/ChatView.vue'),
    meta: {
      title: '智能客服系统'
    }
  },
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/LoginView.vue'),
    meta: {
      title: '登录',
      requiresGuest: true
    }
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('../views/RegisterView.vue'),
    meta: {
      title: '注册',
      requiresGuest: true
    }
  },
  {
    path: '/profile',
    name: 'Profile',
    component: () => import('../views/ProfileView.vue'),
    meta: {
      title: '个人资料',
      requiresAuth: true
    }
  },
  {
    path: '/admin',
    name: 'Admin',
    component: () => import('../views/AdminView.vue'),
    meta: {
      title: '管理后台',
      requiresAuth: true,
      requiresAdmin: true
    },
    children: [
      {
        path: '',
        name: 'AdminRedirect',
        redirect: '/admin/dashboard'
      },
      {
        path: 'dashboard',
        name: 'AdminDashboard',
        component: () => import('../views/admin/DashboardView.vue'),
        meta: {
          title: '数据概览'
        }
      },
      {
        path: 'conversations',
        name: 'AdminConversations',
        component: () => import('../views/admin/ConversationsView.vue'),
        meta: {
          title: '对话管理'
        }
      },
      {
        path: 'users',
        name: 'AdminUsers',
        component: () => import('../views/admin/UsersView.vue'),
        meta: {
          title: '用户管理'
        }
      },
      {
        path: 'knowledge',
        name: 'AdminKnowledge',
        component: () => import('../views/admin/KnowledgeView.vue'),
        meta: {
          title: '知识库管理'
        }
      },
      {
        path: 'settings',
        name: 'AdminSettings',
        component: () => import('../views/admin/SettingsView.vue'),
        meta: {
          title: '系统设置'
        }
      }
    ]
  },
  {
    path: '/about',
    name: 'About',
    component: () => import('../views/AboutView.vue'),
    meta: {
      title: '关于我们'
    }
  },
  {
    path: '/help',
    name: 'Help',
    component: () => import('../views/HelpView.vue'),
    meta: {
      title: '帮助中心'
    }
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: () => import('../views/NotFoundView.vue'),
    meta: {
      title: '页面不存在'
    }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) {
      return savedPosition
    } else {
      return { top: 0 }
    }
  }
})

// 路由守卫
router.beforeEach(async (to, from, next) => {
  const userStore = useUserStore()
  
  try {
    // 设置页面标题
    if (to.meta.title) {
      document.title = `${to.meta.title} - 智能客服系统`
    }
    
    // 检查认证状态（不阻塞路由跳转）
    if (!userStore.isAuthenticated) {
      try {
        await userStore.checkAuth()
      } catch (authError) {
        console.warn('⚠️ 认证检查失败（继续路由跳转）:', authError)
        // 即使认证失败，也继续路由跳转，让页面显示登录提示
      }
    }
    
    // 需要登录的页面
    if (to.meta.requiresAuth && !userStore.isAuthenticated) {
      next({
        name: 'Login',
        query: { redirect: to.fullPath }
      })
      return
    }
    
    // 需要管理员权限的页面
    if (to.meta.requiresAdmin && !userStore.isAdmin) {
      next({ name: 'Help' })
      return
    }
    
    // 只允许游客访问的页面（如登录、注册）
    if (to.meta.requiresGuest && userStore.isAuthenticated) {
      next({ name: 'Help' })
      return
    }
    
    next()
  } catch (error) {
    console.error('❌ 路由守卫出错:', error)
    // 即使出错也继续路由跳转，避免页面完全无法访问
    next()
  }
})

export default router
