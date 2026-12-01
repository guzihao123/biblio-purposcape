import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'

import type { TaskView } from '../src/api'
import { DashboardPage } from '../src/pages/DashboardPage'

it('shows a loading placeholder at the graph position until the iframe is ready', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: vi.fn().mockResolvedValue({
      data: { overview: '不限年限共 50 篇；主题分布以主干方向为主。' },
      artifacts: [{ name: 'desktop.html', url: '/signed/desktop', size: 100 }],
    }),
  }))
  const task: TaskView = { id: 'task-1', state: 'dashboard_ready', next_card: 'adjustment', card: null }

  render(<DashboardPage task={task} onTask={() => undefined} />)

  expect(screen.getAllByText('图谱正在加载中…').length).toBeGreaterThan(0)
  expect(await screen.findByTitle('满血版文献图谱')).toBeInTheDocument()
  expect(screen.getAllByText('图谱正在加载中…').length).toBeGreaterThan(0)
})
