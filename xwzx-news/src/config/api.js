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
  // OpenAI API地址
  apiEndpoint: 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',
  
  // API Key (由开发人员指定)
  apiKey: import.meta.env.VITE_DASHSCOPE_API_KEY || 'your-api-key-here',
  
  // 使用的模型
  model: 'qwen3-max-preview'
}
