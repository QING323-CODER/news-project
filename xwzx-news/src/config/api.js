/**
 * API配置文件
 * 包含API基础URL和AI问答功能所需的API参数
 */

// API基础URL配置
export const apiConfig = {
  // 统一使用 /api 前缀，由 Vite 负责转发
  baseURL: '/api',
}

export const aiChatConfig = {
  apiEndpoint: `${apiConfig.baseURL}/api/ai/chat`
}
