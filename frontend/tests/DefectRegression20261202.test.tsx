import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'

import { App } from '../src/App'
import type { TaskView } from '../src/api'
import type { TaskCard } from '../src/components/TaskWizard'
import { DashboardPage } from '../src/pages/DashboardPage'
import { HistoryPage } from '../src/pages/HistoryPage'
import { ReportPage } from '../src/pages/ReportPage'

const modeCard: TaskCard = {
  id: 'mode',
  eyebrow: '用途确认',
  title: '这次洞察用来做什么？',
  description: '选择最贴近当前目标的一项。',
  options: [
    { value: 'A', label: 'A 选题立项前摸底', description: '领域全景', preview: '摸底' },
    { value: 'B', label: 'B 撰写标书/立项依据', description: '项目论证', preview: '标书' },
  ],
}

const pendingTask: TaskView = {
  id: 'task-deep',
  state: 'collecting_mode',
  next_card: 'mode',
  card: modeCard,
}

function responseWith(status: number, payload: unknown): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(payload),
  } as unknown as Response
}

beforeEach(() => {
  window.history.replaceState({}, '', '/')
})

it('keeps a deep-linked task route after public session login', async () => {
  window.history.replaceState({}, '', '/tasks/task-deep')
  const user = userEvent.setup()
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url === '/api/session') return responseWith(201, { session_id: 'session-deep' })
    if (url === '/api/tasks/task-deep') return responseWith(200, pendingTask)
    throw new Error(`Unexpected request: ${url}`)
  }))

  render(<App />)
  await user.click(screen.getByRole('button', { name: '开始研究' }))

  expect(await screen.findByRole('heading', { name: modeCard.title })).toBeVisible()
  expect(window.location.pathname).toBe('/tasks/task-deep')
})

it('does not let a slow openTask hijack a route the user switched to', async () => {
  window.history.replaceState({}, '', '/tasks/task-deep')
  const user = userEvent.setup()
  let finishTask: (response: Response) => void = () => undefined
  const slowTask = new Promise<Response>((resolve) => { finishTask = resolve })
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url === '/api/session') return responseWith(201, { session_id: 'session-slow' })
    if (url === '/api/tasks/task-deep') return slowTask
    if (url === '/api/tasks') return responseWith(200, { tasks: [] })
    throw new Error(`Unexpected request: ${url}`)
  }))

  render(<App />)
  await user.click(screen.getByRole('button', { name: '开始研究' }))
  await user.click(await screen.findByRole('button', { name: '研究历史' }))
  expect(window.location.pathname).toBe('/history')

  await act(async () => { finishTask(responseWith(200, pendingTask)) })
  await waitFor(() => {
    expect(screen.queryByRole('heading', { name: modeCard.title })).not.toBeInTheDocument()
  })
  expect(window.location.pathname).toBe('/history')
  expect(screen.getByRole('heading', { name: '研究历史' })).toBeVisible()
})

it('hides the empty-history message until loading finishes', async () => {
  let finishList: (response: Response) => void = () => undefined
  const slowList = new Promise<Response>((resolve) => { finishList = resolve })
  vi.stubGlobal('fetch', vi.fn().mockReturnValue(slowList))

  render(<HistoryPage onOpen={() => undefined} />)

  expect(screen.getByRole('status')).toHaveTextContent('正在读取研究记录…')
  expect(screen.queryByText('当前会话还没有研究任务。')).not.toBeInTheDocument()

  await act(async () => { finishList(responseWith(200, { tasks: [] })) })
  expect(await screen.findByText('当前会话还没有研究任务。')).toBeVisible()
})

it('derives the history status label from next_card', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(responseWith(200, {
    tasks: [
      { id: 'task-mode', state: 'collecting_mode', next_card: 'mode', created_at: '2026-12-02T00:00:00Z' },
      { id: 'task-terms', state: 'collecting_mode', next_card: 'terms', created_at: '2026-12-01T00:00:00Z' },
    ],
  })))

  render(<HistoryPage onOpen={() => undefined} />)

  expect(await screen.findByText('待确认用途')).toBeVisible()
  expect(screen.getByText('待确认术语')).toBeVisible()
  expect(screen.queryByText('collecting_mode')).not.toBeInTheDocument()
})

it('keeps an unlabelled artifact downloadable by its file name', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(responseWith(200, {
    outline: '提纲',
    sample: '样章',
    body: '正文',
    references: '',
    verification: { clean: true, report: '', conformance: '' },
    artifacts: [
      {
        name: 'new_deliverable.xlsx',
        url: '/api/tasks/task-report/artifacts/new_deliverable.xlsx',
        size: 123,
      },
    ],
  })))

  render(<ReportPage taskId="task-report" />)

  const link = await screen.findByRole('link', { name: '下载 new_deliverable.xlsx' })
  expect(link).toHaveAttribute('href', '/api/tasks/task-report/artifacts/new_deliverable.xlsx')
  expect(link).toHaveAttribute('download')
})

it('does not grant the dashboard iframe same-origin access', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(responseWith(200, {
    data: { overview: '概览' },
    artifacts: [{ name: 'desktop.html', url: '/api/tasks/task-frame/artifacts/desktop.html', size: 100 }],
  })))

  render(<DashboardPage
    task={{ id: 'task-frame', state: 'dashboard_ready', next_card: 'adjustment', card: null }}
    onTask={() => undefined}
  />)

  const frame = await screen.findByTitle('满血版文献图谱')
  const sandbox = frame.getAttribute('sandbox') ?? ''
  expect(sandbox).toContain('allow-scripts')
  expect(sandbox).not.toContain('allow-same-origin')
})
