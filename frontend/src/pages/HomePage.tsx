import { PageTransition } from '../components/PageTransition'

interface HomePageProps {
  starting: boolean
  onStart: () => void
  onHistory: () => void
}

export function HomePage({ starting, onStart, onHistory }: HomePageProps) {
  return (
    <PageTransition>
    <main className="full-power-site content-page">
      <section className="content-shell home-shell">
        <header className="page-heading">
          <p className="site-eyebrow">研究图谱 · 智研通</p>
          <h1>从一句研究方向，开始一次可溯源的文献调研</h1>
          <p>
            确认研究用途、术语与年限后，系统会生成图谱仪表盘、提纲样章与正式交付物。
            每次研究都会记录在「研究历史」中，随时可以回来继续查看。
          </p>
        </header>
        <div className="home-actions">
          <button type="button" className="full-power-button" onClick={onStart} disabled={starting}>
            {starting ? '正在创建研究任务…' : '开始新研究'}
          </button>
          <button type="button" className="full-power-button" onClick={onHistory}>
            查看研究历史
          </button>
        </div>
      </section>
    </main>
    </PageTransition>
  )
}
