import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError, createTask, getTask } from './api'
import { ConnectionBanner } from './components/ConnectionBanner'
import { LoadingSkeleton } from './components/LoadingSkeleton'
import { SceneBackdrop } from './components/SceneBackdrop'
import { nextQualityMode, qualityModeLabel, readQualityMode, writeQualityMode } from './quality'
import type { QualityLevel, QualityMode } from './quality'
import type { TaskView } from './api'
import { InvitePage } from './pages/InvitePage'
import { TaskPage } from './pages/TaskPage'
import { HistoryPage } from './pages/HistoryPage'
import { HomePage } from './pages/HomePage'
import { AdminSkillPage } from './pages/AdminSkillPage'

// 临时隐藏 Skill 管理入口（仅管理员维护用）；恢复导航入口时改回 true，页面与 /admin/skill 路由始终保留。
const SHOW_SKILL_ADMIN = false

type Route =
  | { type: 'home' }
  | { type: 'task'; id: string }
  | { type: 'history' }
  | { type: 'admin' }

function readRoute(): Route {
  const path = window.location.pathname
  if (path === '/history') return { type: 'history' }
  if (path === '/admin/skill') return { type: 'admin' }
  const match = path.match(/^\/tasks\/([^/]+)/)
  return match ? { type: 'task', id: match[1] } : { type: 'home' }
}

export function App() {
  const [sessionReady, setSessionReady] = useState(false)
  const [route, setRoute] = useState<Route>(readRoute)
  const [task, setTask] = useState<TaskView | null>(null)
  const [qualityMode, setQualityMode] = useState<QualityMode>(() => readQualityMode())
  const [effectiveQuality, setEffectiveQuality] = useState<QualityLevel>('full')
  const [badgeIntroActive, setBadgeIntroActive] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const startingRef = useRef(false)
  const idempotencyKeyRef = useRef<string | null>(null)
  // Bumped whenever navigation happens, so a slow `openTask` response for a
  // previous route can never overwrite the route the user moved to.
  const openSequenceRef = useRef(0)

  useEffect(() => {
    const update = () => {
      openSequenceRef.current += 1
      setRoute(readRoute())
    }
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])

  const updateTask = useCallback((next: TaskView) => setTask(next), [])

  const handleSessionExpired = useCallback(() => setSessionReady(false), [])

  const resetToHome = useCallback(() => {
    openSequenceRef.current += 1
    setTask(null)
    setError('')
    setRoute({ type: 'home' })
    window.history.replaceState({}, '', '/')
  }, [])

  // Every non-task navigation goes through here so that it also invalidates an
  // in-flight openTask(); otherwise a slow response would push the user back.
  const goTo = useCallback((next: Route, path: string) => {
    openSequenceRef.current += 1
    setRoute(next)
    window.history.pushState({}, '', path)
  }, [])

  const cycleQuality = useCallback(() => {
    setQualityMode((current) => {
      const next = nextQualityMode(current)
      writeQualityMode(next)
      return next
    })
  }, [])

  const openTask = useCallback(async (id: string) => {
    const sequence = ++openSequenceRef.current
    setError('')
    try {
      const loaded = await getTask(id)
      // A newer navigation (back button, another task, home) owns the route now.
      if (sequence !== openSequenceRef.current) return
      setTask(loaded)
      setRoute({ type: 'task', id })
      window.history.pushState({}, '', `/tasks/${id}`)
    } catch (error) {
      if (sequence !== openSequenceRef.current) return
      if (error instanceof ApiError && error.status === 401) {
        setSessionReady(false)
        return
      }
      if (error instanceof ApiError && error.status === 404) {
        setTask(null)
        setRoute({ type: 'home' })
        window.history.replaceState({}, '', '/')
        setError('这条研究记录不可用或已被清理，请从研究历史中重新选择。')
        return
      }
      setError('任务暂时无法打开，请稍后重试。')
    }
  }, [])

  const startTask = useCallback(async (newResearch = false) => {
    if (startingRef.current) return
    // Creating a task invalidates any in-flight open so it cannot redirect away.
    openSequenceRef.current += 1
    if (newResearch || !idempotencyKeyRef.current) {
      idempotencyKeyRef.current = globalThis.crypto?.randomUUID?.()
        ?? `research-${Date.now()}-${Math.random().toString(36).slice(2)}`
    }
    const idempotencyKey = idempotencyKeyRef.current
    startingRef.current = true
    setLoading(true)
    setError('')
    try {
      const created = await createTask(idempotencyKey)
      idempotencyKeyRef.current = null
      setTask(created)
      setRoute({ type: 'task', id: created.id })
      window.history.pushState({}, '', `/tasks/${created.id}`)
    } catch {
      // Keep the same key for a later retry after a timeout or server failure.
      setError('研究任务暂时无法创建，请稍后重试。')
    } finally {
      setLoading(false)
      startingRef.current = false
    }
  }, [])

  useEffect(() => {
    if (!sessionReady) return
    if (route.type === 'task' && task?.id !== route.id) void openTask(route.id)
  }, [sessionReady, route, task?.id, openTask])

  const qualityText = qualityMode === 'auto'
    ? `自动${effectiveQuality === 'lite' ? '·流畅' : ''}`
    : qualityModeLabel(qualityMode).replace('优先', '')

  if (!sessionReady) {
    return (
      <div className="app-root">
        <SceneBackdrop paused={badgeIntroActive} qualityMode={qualityMode} onQualityChange={setEffectiveQuality} />
        <ConnectionBanner />
        <InvitePage
          onSuccess={() => {
            // Only mark the session ready. A deep link to a task must survive the
            // login step: the effect below re-runs openTask() for the current
            // route, and a genuinely stale id is handled by its own 404 branch.
            setSessionReady(true)
          }}
          onBadgeIntroActiveChange={setBadgeIntroActive}
        />
      </div>
    )
  }

  return (
    <div className="app-root">
      <SceneBackdrop paused={badgeIntroActive} qualityMode={qualityMode} onQualityChange={setEffectiveQuality} />
      <ConnectionBanner />
      <nav className="app-nav" aria-label="应用导航">
        <span className="app-nav__brand">研究图谱</span>
        <button type="button" onClick={resetToHome}>首页</button>
        <button type="button" onClick={() => goTo({ type: 'history' }, '/history')}>研究历史</button>
        {SHOW_SKILL_ADMIN && (
          <button type="button" onClick={() => goTo({ type: 'admin' }, '/admin/skill')}>Skill 管理</button>
        )}
        <button
          type="button"
          className="app-nav__quality"
          onClick={cycleQuality}
          title={`性能模式：${qualityModeLabel(qualityMode)}。自动模式会根据设备与帧率自动降档；点击切换。`}
          aria-label="性能模式"
        >
          性能：{qualityText}
        </button>
        <button type="button" onClick={() => void startTask(true)}>新建研究</button>
      </nav>
      {error && <p className="app-message app-message--error" role="alert">{error}</p>}
      {loading && <LoadingSkeleton label="正在创建研究任务…" />}
      {route.type === 'home' && (
        <HomePage
          starting={loading}
          onStart={() => void startTask(true)}
          onHistory={() => goTo({ type: 'history' }, '/history')}
        />
      )}
      {route.type === 'history' && <HistoryPage onOpen={(id) => void openTask(id)} onSessionExpired={handleSessionExpired} />}
      {route.type === 'admin' && <AdminSkillPage />}
      {route.type === 'task' && task?.id === route.id && (
        <TaskPage task={task} onTask={updateTask} onHome={resetToHome} onSessionExpired={handleSessionExpired} />
      )}
    </div>
  )
}
