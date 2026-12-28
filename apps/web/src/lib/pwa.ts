export function installPlatform(userAgent: string, touchPoints: number) {
  const embedded =
    /MicroMessenger|QQ\/|QQ_iOS|Feishu|Lark|DingTalk|Weibo|AlipayClient|BytedanceWebview|BiliApp/i
  if (embedded.test(userAgent)) return 'embedded'
  if (/iPhone|iPad|iPod/i.test(userAgent) || (/Macintosh/.test(userAgent) && touchPoints > 1)) {
    return /Version\/.*Safari\//i.test(userAgent) && !/CriOS|EdgiOS|FxiOS|OPiOS/i.test(userAgent)
      ? 'safari'
      : 'ios'
  }
  return /Android/i.test(userAgent) ? 'android' : 'desktop'
}

export async function registerWorker() {
  if (import.meta.env.DEV || !('serviceWorker' in navigator)) return
  const workers = navigator.serviceWorker
  const firstVisit = !workers.controller
  await workers.register('/sw.js')
  if (!firstVisit) return

  const rememberVisit = () => {
    workers.controller?.postMessage({
      type: 'first-visit',
      resources: performance.getEntriesByType('resource').map((resource) => resource.name),
    })
  }
  if (workers.controller) rememberVisit()
  else workers.addEventListener('controllerchange', rememberVisit, { once: true })
}
