<template>
  <div class="news-detail">
    <van-nav-bar
      title="新闻详情"
      left-text="返回"
      left-arrow
      @click-left="onClickLeft"
      fixed
    />
    
    <div class="detail-content" v-if="newsStore.newsDetail.id">
      <div class="title-container">
        <h1 class="title">{{ newsStore.newsDetail.title }}</h1>
        <van-button 
          class="favorite-btn" 
          :icon="isFavorite ? 'star' : 'star-o'" 
          :class="{ 'is-favorite': isFavorite }"
          @click="toggleFavorite"
        />
      </div>
      
      <div class="info">
        <span>{{ newsStore.newsDetail.author }}</span>
        <span>{{ newsStore.newsDetail.publishTime }}</span>
        <span>{{ newsStore.newsDetail.views }} 阅读</span>
      </div>

      <van-skeleton
        v-if="aiSummaryLoading"
        title
        :row="3"
        class="ai-summary-card"
      />
      <div v-else-if="aiSummary && aiSummary.summary" class="ai-summary-card">
        <div class="ai-summary-title">AI摘要</div>
        <div class="ai-summary-text">{{ aiSummary.summary }}</div>
        <div class="ai-summary-points" v-if="aiSummary.keyPoints?.length">
          <div class="ai-summary-subtitle">要点</div>
          <ul>
            <li v-for="(p, idx) in aiSummary.keyPoints" :key="idx">{{ p }}</li>
          </ul>
        </div>
        <div class="ai-summary-keywords" v-if="aiSummary.keywords?.length">
          <div class="ai-summary-subtitle">关键词</div>
          <div class="ai-keyword-list">
            <van-tag
              v-for="(k, idx) in aiSummary.keywords"
              :key="idx"
              plain
              type="primary"
              class="ai-keyword"
            >
              {{ k }}
            </van-tag>
          </div>
        </div>
      </div>
      
      <div class="cover" v-if="newsStore.newsDetail.image">
        <img :src="newsStore.newsDetail.image" :alt="newsStore.newsDetail.title">
      </div>
      
      <div class="content">
        <p v-for="(paragraph, index) in contentParagraphs" :key="index">
          {{ paragraph }}
        </p>
      </div>
      
      <div class="related-news" v-if="newsStore.newsDetail.relatedNews?.length">
        <h3>相关推荐</h3>
        <div class="related-list">
          <div 
            class="related-item" 
            v-for="item in newsStore.newsDetail.relatedNews" 
            :key="item.id"
            @click="goToRelatedNews(item.id)"
          >
            <div class="related-image">
              <img :src="item.image" :alt="item.title">
            </div>
            <div class="related-title">{{ item.title }}</div>
          </div>
        </div>
      </div>
    </div>
    
    <van-empty v-else description="加载中..." />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useNewsStore } from '../store/modules/news'
import { useHistoryStore } from '../store/modules/history'
import { useFavoriteStore } from '../store/modules/favorite'
import { useUserStore } from '../store/user'
import { showToast } from 'vant'
import axios from 'axios'
import { apiConfig } from '../config/api'

const route = useRoute()
const router = useRouter()
const newsStore = useNewsStore()
const historyStore = useHistoryStore()
const favoriteStore = useFavoriteStore()
const userStore = useUserStore()

// 获取路由参数中的新闻ID
const newsId = computed(() => Number(route.params.id))

// 将内容拆分为段落
const contentParagraphs = computed(() => {
  if (!newsStore.newsDetail.content) return []
  return newsStore.newsDetail.content.split('\n\n').filter(p => p.trim())
})

// 返回上一页
const onClickLeft = () => {
  router.back()
}

// 跳转到相关新闻
const goToRelatedNews = (id) => {
  router.push(`/news/detail/${id}`)
}

// 判断当前新闻是否已收藏
const isFavorite = computed(() => {
  return favoriteStore.isFavorite(newsId.value)
})

const aiSummaryLoading = ref(false)
const aiSummary = ref(null)

const fetchAiSummary = async (id) => {
  aiSummaryLoading.value = true
  aiSummary.value = null
  try {
    const response = await axios.get(`${apiConfig.baseURL}/api/ai/summary`, {
      params: { newsId: id }
    })
    if (response.data && response.data.code === 200) {
      aiSummary.value = response.data.data
    } else {
      aiSummary.value = null
    }
  } catch (e) {
    aiSummary.value = null
  } finally {
    aiSummaryLoading.value = false
  }
}

// 切换收藏状态
const toggleFavorite = async () => {
  // 判断用户是否已登录
  if (!userStore.getLoginStatus) {
    // 未登录则跳转到登录页
    showToast({
      message: '请先登录后再收藏',
      position: 'bottom',
    })
    router.push('/login')
    return
  }
  
  // 已登录则调用API切换收藏状态
  const status = await favoriteStore.toggleFavorite(newsStore.newsDetail)
  
  if (status === true) {
    showToast({
      message: '已添加到收藏',
      position: 'bottom',
    })
  } else if (status === false) {
    showToast({
      message: '已取消收藏',
      position: 'bottom',
    })
  } else {
    // status为null表示操作失败
    showToast({
      message: '操作失败，请稍后重试',
      position: 'bottom',
    })
  }
}

const loadNews = async (id) => {
  await newsStore.getNewsDetail(id)
  fetchAiSummary(id)

  if (newsStore.newsDetail.id) {
    if (userStore.getLoginStatus) {
      try {
        await historyStore.addHistoryApi(newsStore.newsDetail.id)
      } catch (error) {
        console.error('记录浏览历史API失败:', error)
      }
    }
  }

  favoriteStore.loadFavorites()

  if (userStore.getLoginStatus && newsStore.newsDetail.id) {
    const result = await favoriteStore.checkFavoriteStatusApi(newsStore.newsDetail.id)
    if (result.success && !result.isLocal) {
      if (result.isFavorite && !favoriteStore.isFavorite(newsStore.newsDetail.id)) {
        favoriteStore.addFavorite(newsStore.newsDetail)
      } else if (!result.isFavorite && favoriteStore.isFavorite(newsStore.newsDetail.id)) {
        favoriteStore.removeFavorite(newsStore.newsDetail.id)
      }
    }
  }
}

watch(newsId, (id) => {
  if (!id) return
  loadNews(id)
}, { immediate: true })
</script>

<style scoped>
.news-detail {
  padding-top: 46px;
  background-color: #fff;
  min-height: 100vh;
}

.detail-content {
  padding: 16px;
}

.title-container {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 12px;
}

.title {
  font-size: 22px;
  font-weight: bold;
  line-height: 1.4;
  margin: 0;
  flex: 1;
}

.favorite-btn {
  flex-shrink: 0;
  margin-left: 10px;
  padding: 0;
  width: 36px;
  height: 36px;
  border-radius: 50%;
}

.favorite-btn.is-favorite {
  color: #ff9500;
}

.info {
  display: flex;
  font-size: 12px;
  color: #999;
  margin-bottom: 16px;
}

.info span {
  margin-right: 12px;
}

.ai-summary-card {
  margin: 12px 0 16px;
  padding: 12px;
  background: #f7f8fa;
  border-radius: 8px;
}

.ai-summary-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 6px;
  color: #323233;
}

.ai-summary-text {
  font-size: 14px;
  line-height: 1.7;
  color: #323233;
}

.ai-summary-subtitle {
  margin-top: 10px;
  font-size: 13px;
  font-weight: 600;
  color: #646566;
}

.ai-summary-points ul {
  margin: 6px 0 0;
  padding-left: 18px;
}

.ai-summary-points li {
  margin: 4px 0;
  font-size: 13px;
  line-height: 1.6;
  color: #323233;
}

.ai-keyword-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.ai-keyword {
  border-radius: 14px;
}

.cover {
  margin-bottom: 16px;
}

.cover img {
  width: 100%;
  border-radius: 4px;
}

.content {
  font-size: 16px;
  line-height: 1.8;
  color: #333;
}

.content p {
  margin-bottom: 16px;
  text-align: justify;
}

.related-news {
  margin-top: 24px;
  padding-top: 16px;
  border-top: 8px solid #f5f5f5;
}

.related-news h3 {
  font-size: 18px;
  margin: 0 0 16px;
}

.related-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.related-item {
  display: flex;
  align-items: center;
}

.related-image {
  width: 80px;
  height: 60px;
  margin-right: 12px;
  flex-shrink: 0;
}

.related-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: 4px;
}

.related-title {
  font-size: 14px;
  line-height: 1.4;
  flex: 1;
}
</style>
