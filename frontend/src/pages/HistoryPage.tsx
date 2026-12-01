import { useEffect, useState } from 'react'

import { listTasks } from '../api'
import { PageTransition } from '../components/PageTransition'
import type { TaskView } from '../api'

const stateLabels: Record<string, string> = {
  queued: '排队中',
  collecting_direction: '待确认方向',
  collecting_mode: '待确认用途',
  collecting_terms: '待确认术语',
  collecting_years: '待确认年限',
  collecting_adjustment: '待调整设定',
  collecting_delivery: '待确认交付形式',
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

export function HistoryPage({ onOpen }: { onOpen: (taskId: string) => void }) {
  const [tasks, setTasks] = useState<TaskView[]>([])
  const [error, setError] = useState(false)

  useEffect(() => {
    let active = true
    listTasks()
      .then((result) => {
        if (active) setTasks(result.tasks)
      })
      .catch(() => {
        if (active) setError(true)
      })
    return () => {
      active = false
    }
  }, [])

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
        {!error && tasks.length === 0 && <p className="app-message">当前会话还没有研究任务。</p>}
        <div className="history-list">
          {tasks.map((task) => (
            <button key={task.id} type="button" className="full-power-card history-item" onClick={() => onOpen(task.id)}>
              <span className="history-main">
                <strong>{task.direction?.trim() || '未填写方向的研究'}</strong>
                <small>{metaLine(task)}</small>
              </span>
              <span className="history-state">{stateLabels[task.state] ?? task.state}</span>
            </button>
          ))}
        </div>
      </section>
    </main>
    </PageTransition>
  )
}
