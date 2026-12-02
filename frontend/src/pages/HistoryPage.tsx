import { useEffect, useState } from 'react'

import { ApiError, listTasks } from '../api'
import { PageTransition } from '../components/PageTransition'
import type { TaskView } from '../api'

// `state` alone cannot describe where a task waits: `collecting_mode` covers both
// the direction card and the mode card, so the label is derived from `next_card`.
const cardLabels: Record<string, string> = {
  direction: '待确认方向',
  mode: '待确认用途',
  terms: '待确认术语',
  years: '待确认年限',
  adjustment: '待调整设定',
  delivery: '待确认交付形式',
}

const stateLabels: Record<string, string> = {
  searching: '检索中',
  generating: '生成中',
  verifying: '复核中',
  error: '需要处理',
  dashboard_ready: '待调整',
  adjusting: '待交付确认',
  done: '已完成',
}

const modeLabels: Record<string, string> = {
  A: 'A 选题摸底',
  B: 'B 标书依据',
  C: 'C 论文引言与讨论',
  D: 'D 组会调研',
}

const deliveryLabels: Record<string, string> = {
  A: '正式调研报告',
  B: '对话要点',
  C: '展示 PPT',
  D: '其他形态',
}

function metaLine(task: TaskView) {
  const chips = [
    task.mode ? modeLabels[task.mode.toUpperCase()] ?? `用途 ${task.mode}` : null,
    task.delivery ? deliveryLabels[task.delivery.toUpperCase()] ?? `交付 ${task.delivery}` : null,
    task.created_at ? new Date(task.created_at).toLocaleString('zh-CN') : '时间未记录',
  ]
  return chips.filter(Boolean).join(' · ')
}

export function HistoryPage({
  onOpen,
  onSessionExpired,
}: {
  onOpen: (taskId: string) => void
  onSessionExpired?: () => void
}) {
  const [tasks, setTasks] = useState<TaskView[]>([])
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    listTasks()
      .then((result) => {
        if (active) setTasks(result.tasks)
      })
      .catch((cause) => {
        if (!active) return
        if (cause instanceof ApiError && cause.status === 401) onSessionExpired?.()
        else setError(true)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [onSessionExpired])

  return (
    <PageTransition>
    <main className="full-power-site content-page">
      <section className="content-shell">
        <header className="page-heading">
          <p className="site-eyebrow">当前匿名会话</p>
          <h1>研究历史</h1>
          <p>这里只显示当前会话创建的任务，点击任意一条可以继续查看或恢复该研究。</p>
        </header>
        {error && <p role="alert" className="app-message app-message--error">历史记录暂时无法读取。</p>}
        {loading && !error && <p className="app-message" role="status">正在读取研究记录…</p>}
        {!loading && !error && tasks.length === 0 && <p className="app-message">当前会话还没有研究任务。</p>}
        <div className="history-list">
          {tasks.map((task) => (
            <button key={task.id} type="button" className="full-power-card history-item" onClick={() => onOpen(task.id)}>
              <span className="history-main">
                <strong>{task.direction?.trim() || '未填写方向的研究'}</strong>
                <small>{metaLine(task)}</small>
              </span>
              <span className="history-state">
                {task.next_card
                  ? cardLabels[task.next_card] ?? '待确认'
                  : stateLabels[task.state] ?? task.state}
              </span>
            </button>
          ))}
        </div>
      </section>
    </main>
    </PageTransition>
  )
}
