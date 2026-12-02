import { useCallback, useEffect, useState } from 'react'

import { ApiError, answerTask, artifactUrl, getDashboard, getProjectThemeCandidates } from '../api'
import type { DashboardPayload, TaskView } from '../api'
import { MotionTabs } from '../components/MotionTabs'
import { PageTransition } from '../components/PageTransition'
import { TaskWizard } from '../components/TaskWizard'
import type { TaskAnswer } from '../components/TaskWizard'

interface DashboardPageProps {
  task: TaskView
  onTask: (task: TaskView) => void
  onSessionExpired?: () => void
}

export function DashboardPage({ task, onTask, onSessionExpired }: DashboardPageProps) {
  const [payload, setPayload] = useState<DashboardPayload | null>(null)
  const [version, setVersion] = useState('desktop')
  const [error, setError] = useState(false)
  const [frameReady, setFrameReady] = useState(false)
  const [frameTimedOut, setFrameTimedOut] = useState(false)

  useEffect(() => {
    let active = true
    setError(false)
    getDashboard(task.id)
      .then((result) => {
        if (active) setPayload(result)
      })
      .catch((cause) => {
        if (!active) return
        // 401 means the session is gone; presenting it as "graph unavailable"
        // sends the user to a dead end instead of back to the login screen.
        if (cause instanceof ApiError && cause.status === 401) onSessionExpired?.()
        else setError(true)
      })
    return () => {
      active = false
    }
  }, [task.id, onSessionExpired])

  const artifacts = payload?.artifacts ?? []
  const selected = artifacts.find((artifact) => artifact.name === `${version}.html`)
    ?? artifacts.find((artifact) => artifact.name === 'index.html')

  useEffect(() => {
    setFrameReady(false)
    setFrameTimedOut(false)
    if (!selected) return
    // onLoad clears the overlay on success. If it never fires (expired signature,
    // 404, blocked network) the timer turns into an explicit failure instead of
    // silently revealing a blank frame.
    const timer = window.setTimeout(() => setFrameTimedOut(true), 8000)
    return () => window.clearTimeout(timer)
  }, [selected?.url])

  const submit = async (answer: TaskAnswer) => {
    if (!task.card) return
    onTask(await answerTask(task.id, task.card.id, answer))
  }

  const loadProjectThemes = useCallback(
    async () => (await getProjectThemeCandidates(task.id)).options,
    [task.id],
  )

  return (
    <PageTransition>
      <main className="full-power-site content-page">
        <section className="content-shell">
          <header className="page-heading">
            <p className="site-eyebrow">七类图谱 · 双范围</p>
            <h1>文献图谱与检索后调整</h1>
            <p>{payload?.data?.overview ?? '正在读取真实图谱与统计口径…'}</p>
          </header>
          {error && <p role="alert" className="app-message app-message--error">图谱暂时无法读取，请稍后重试。</p>}
          {!error && (
            <section className="full-power-card dashboard-frame">
              <MotionTabs
                tabs={[{ value: 'desktop', label: '满血版' }, { value: 'mobile', label: '轻量版' }]}
                value={version}
                onChange={setVersion}
              />
              <div className="dashboard-frame__body">
                {selected ? (
                  <>
                    <iframe
                      key={artifactUrl(selected.url)}
                      title={version === 'desktop' ? '满血版文献图谱' : '轻量版文献图谱'}
                      src={artifactUrl(selected.url)}
                      sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"
                      onLoad={() => setFrameReady(true)}
                    />
                    {!frameReady && !frameTimedOut && (
                      <div className="dashboard-loading dashboard-loading--overlay" role="status">
                        <span className="dashboard-loading__spinner" aria-hidden="true" />
                        图谱正在加载中…
                      </div>
                    )}
                    {frameTimedOut && !frameReady && (
                      <div className="dashboard-loading dashboard-loading--overlay" role="alert">
                        图谱加载失败或链接已过期。
                        <button type="button" className="full-power-button" onClick={() => {
                          setFrameReady(false)
                          setFrameTimedOut(false)
                          setError(false)
                          setPayload(null)
                          getDashboard(task.id)
                            .then(setPayload)
                            .catch((cause) => {
                              if (cause instanceof ApiError && cause.status === 401) onSessionExpired?.()
                              else setError(true)
                            })
                        }}>重新加载</button>
                      </div>
                    )}
                  </>
                ) : (
                  <div className="dashboard-loading" role="status">
                    <span className="dashboard-loading__spinner" aria-hidden="true" />
                    图谱正在加载中…
                  </div>
                )}
              </div>
            </section>
          )}
          {task.card && (
            <TaskWizard
              card={task.card}
              onSubmit={submit}
              loadProjectThemes={loadProjectThemes}
              embedded
              onError={onSessionExpired ? (error) => {
                if (error instanceof ApiError && error.status === 401) onSessionExpired()
              } : undefined}
            />
          )}
        </section>
      </main>
    </PageTransition>
  )
}
