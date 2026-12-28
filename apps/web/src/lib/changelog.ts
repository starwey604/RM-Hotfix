export type SiteUpdate = {
  id: string
  date: string
  kind: 'feature' | 'improvement' | 'milestone'
  title: string
  detail: string
  links?: { label: string; href: string; external?: boolean }[]
}

export const siteLaunchedAt = '2026-12-20'

export const siteUpdateKindLabels = {
  feature: '新功能',
  improvement: '体验优化',
  milestone: '里程碑',
} satisfies Record<SiteUpdate['kind'], string>

// 最新在前，站点公告自动取前两条。
export const siteUpdates: SiteUpdate[] = [
  {
    id: 'pwa',
    date: '2026-12-28',
    kind: 'feature',
    title: '支持安装到本地应用（PWA）',
    detail:
      '新增轻量实用版 PWA：可在目录侧栏底部一键安装或按平台指引添加到主屏幕（适配 Android / 桌面原生安装、iOS Safari 及微信/QQ/飞书/B 站等内置浏览器）；支持全屏独立窗口阅读与移动端安全区适配，断网或弱网时也能查阅已浏览规则、书签与最近 50 页原页图。',
  },
  {
    id: 'mcp',
    date: '2026-12-26',
    kind: 'feature',
    title: '支持接入本地 AI Agent（MCP）',
    detail:
      '新增公开只读 /mcp（Streamable HTTP）端点与 /llms.txt 索引；在「AI 答疑 → MCP」提供「发给 Agent」提示词及 Claude Code、Codex、Cursor 等一键配置，让本地工具免密钥查证规则条款、官方答疑与冲突记录。',
    links: [{ label: '查看 llms.txt', href: '/llms.txt' }],
  },
  {
    id: 'api-key-storage',
    date: '2026-12-24',
    kind: 'improvement',
    title: 'AI 答疑 API 密钥本地持久化',
    detail:
      'DeepSeek API Key 默认保存在当前浏览器 localStorage，刷新页面或跨标签页自动同步，并保留随时一键清除密钥功能。',
  },
  {
    id: 'announcement',
    date: '2026-12-22',
    kind: 'feature',
    title: '新增站点公告与勘误入口',
    detail:
      '上线站点公告弹窗，汇总近期更新、项目支持与 GitHub 勘误指引，支持“一周内不再弹出”、同会话免重复弹出及目录侧栏底部随时重新查看。',
  },
  {
    id: 'review-sync',
    date: '2026-12-21',
    kind: 'feature',
    title: '技术评审文章每日自动同步',
    detail:
      '接入 RMUC / RMUL 论坛技术评审文章每日同步与自动校验，支持按原帖顺序浏览目录与全文检索。',
  },
  {
    id: 'page-turn',
    date: '2026-12-21',
    kind: 'improvement',
    title: '移动端滑动翻页与按需加载加速',
    detail:
      '支持手机端左右滑动翻页与桌面端空格翻页（避免表格和划词误触）；手册文本与答疑改为按需加载、版本化长期缓存与 WebP 原页预览，弱网加载时提供骨架屏。',
  },
  {
    id: 'launch',
    date: siteLaunchedAt,
    kind: 'milestone',
    title: 'RM Hotfix 正式上线',
    detail:
      '首发上线 rmhotfix.tech，支持 2027 赛季多本规则与参赛手册的阅读版/原页对照、条款内嵌官方答疑与附图直链、全文检索与本地书签、内置 BYOK DeepSeek AI 答疑，以及更新动态（含 RSS 订阅）、异常答疑对照、历史版本对比和统计分析专题页。',
    links: [
      { label: '阅读器首页', href: '/' },
      { label: '统计分析', href: '/stats' },
      { label: '历史版本对比', href: '/versions' },
    ],
  },
]
