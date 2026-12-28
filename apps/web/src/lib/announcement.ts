import { siteUpdates, type SiteUpdate } from './changelog'

export const announcementStorageKey = 'rm-hotfix:announcement'
export const announcementSessionKey = 'rm-hotfix:announcement:seen'
export const announcementDismissMs = 7 * 24 * 60 * 60 * 1000

export type AnnouncementUpdate = Pick<SiteUpdate, 'title' | 'detail'>

export const announcement = {
  date: siteUpdates[0].date,
  updates: siteUpdates.slice(0, 2).map(({ title, detail }) => ({ title, detail })),
}

export function readAnnouncementDismissedUntil(now = Date.now()): number | undefined {
  try {
    const raw = localStorage.getItem(announcementStorageKey)
    if (!raw) return undefined
    const parsed = JSON.parse(raw) as { dismissedUntil?: unknown }
    if (
      typeof parsed?.dismissedUntil === 'number' &&
      Number.isFinite(parsed.dismissedUntil) &&
      parsed.dismissedUntil > now
    ) {
      return parsed.dismissedUntil
    }
    return undefined
  } catch {
    return undefined
  }
}

export function isAnnouncementDismissedForWeek(now = Date.now()): boolean {
  return readAnnouncementDismissedUntil(now) !== undefined
}

export function hasSeenAnnouncementInSession(): boolean {
  try {
    return sessionStorage.getItem(announcementSessionKey) === '1'
  } catch {
    return false
  }
}

export function markAnnouncementSeenInSession(): void {
  try {
    sessionStorage.setItem(announcementSessionKey, '1')
  } catch {
    // 浏览器禁用会话存储时静默忽略。
  }
}

export function shouldAutoOpenAnnouncement(now = Date.now()): boolean {
  return !isAnnouncementDismissedForWeek(now) && !hasSeenAnnouncementInSession()
}

export function saveAnnouncementDismissal(now = Date.now()): void {
  try {
    localStorage.setItem(
      announcementStorageKey,
      JSON.stringify({ dismissedUntil: now + announcementDismissMs }),
    )
  } catch {
    // 浏览器禁用本地存储时静默忽略。
  }
}

export function clearAnnouncementDismissal(): void {
  try {
    localStorage.removeItem(announcementStorageKey)
  } catch {
    // 浏览器禁用本地存储时静默忽略。
  }
}
