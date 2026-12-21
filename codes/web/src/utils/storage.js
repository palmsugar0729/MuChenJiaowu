/**
 * 会话存储适配器 —— 全项目唯一允许碰浏览器存储的地方。
 *
 * ★ 2026-12-21 用户反馈：登录后不退出直接关掉网页，再打开（甚至隔一天）
 *   还能直接进登录后的页面。原因是 token 存在 localStorage 里、永不过期，
 *   而 60 分钟无操作登出只活在页面内存里 —— 页面一关，计时器也没了。
 *   改成 **sessionStorage**：关闭标签页 / 浏览器就清空，重新打开要重新登录；
 *   同一个标签页刷新 / 站内跳转仍然保持登录。
 *
 * ⚠️ 将来移植 uniapp 时只改这一个文件（换成 uni.getStorageSync 系列），
 *    但要注意选**会话级**存储；uniapp 的本地存储默认是持久的，别直接照搬。
 * 其它代码一行都不用动，所以：**别在别处直接写 sessionStorage**。
 */
export const storage = {
  get(key) {
    try {
      return sessionStorage.getItem(key)
    } catch {
      return null
    }
  },

  set(key, value) {
    try {
      sessionStorage.setItem(key, value)
    } catch {
      // 隐私模式、存储配额满 —— 不值得让整个应用挂掉，静默降级为不持久化
    }
  },

  remove(key) {
    try {
      sessionStorage.removeItem(key)
    } catch {
      // 同上
    }
  },
}
