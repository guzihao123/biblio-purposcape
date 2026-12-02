import { useEffect, useState } from 'react'

import { ApiError, artifactUrl, getReport } from '../api'
import type { ReportPayload } from '../api'
import { PageTransition } from '../components/PageTransition'
import { ReportText } from '../components/ReportText'

const downloadLabels: Record<string, string> = {
  '综述初稿.docx': '下载 Word 报告',
  '标书-文献综述分析.docx': '下载 Word 报告',
  '调研报告.docx': '下载 Word 报告',
  'report.docx': '下载 Word 报告',
  'ppt_asset_manifest.json': '查看图源清单',
  'figure_acquisition_log.md': '查看图源日志',
  'C1_引言.docx': '下载 C1 引言 Word',
  'C2_文献综述.docx': '下载 C2 文献综述 Word',
  'slides.pptx': '下载 PPT',
  'dialogue.json': '下载对话要点',
  'verify_report.txt': '查看证据复核',
  'conformance.md': '查看需求对账',
}

export function ReportPage({
  taskId,
  onHome,
  onSessionExpired,
}: {
  taskId: string
  onHome?: () => void
  onSessionExpired?: () => void
}) {
  const [report, setReport] = useState<ReportPayload | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    let active = true
    getReport(taskId)
      .then((result) => {
        if (active) setReport(result)
      })
      .catch((cause) => {
        if (!active) return
        if (cause instanceof ApiError && cause.status === 401) onSessionExpired?.()
        else setError(true)
      })
    return () => {
      active = false
    }
  }, [taskId, onSessionExpired])

  if (error) {
    return <main className="full-power-site content-page"><p role="alert" className="app-message app-message--error">报告暂时无法读取，请稍后重试。</p></main>
  }
  if (!report) {
    return <main className="full-power-site content-page"><p className="app-message">正在读取提纲、样章与交付文件…</p></main>
  }

  return (
    <PageTransition>
    <main className="full-power-site content-page">
      <article className="content-shell report-shell">
        <header className="page-heading">
          <p className="site-eyebrow">提纲 → 样章 → 正文</p>
          <h1>调研交付</h1>
          <p>正文与参考文献保持相同引用编号，下载文件中含复核说明。</p>
        </header>
        {onHome && (
          <div className="report-actions">
            <button type="button" className="full-power-button" onClick={onHome}>
              返回首页
            </button>
          </div>
        )}
        {report.missing && report.missing.length > 0 && (
          <section className="full-power-card report-section">
            <p role="alert" className="app-message app-message--error">
              部分交付文件缺失或未同步：{report.missing.join('、')}。以下为可用内容，请重新运行任务或联系管理员。
            </p>
          </section>
        )}
        {report.figure_diagnosis?.available && (
          <section className="full-power-card report-section">
            <h2>图源诊断</h2>
            <p>成功取图 {report.figure_diagnosis.succeeded} 篇，未取得 {report.figure_diagnosis.failed} 篇。</p>
            <ul>
              {report.figure_diagnosis.items.map((item) => (
                <li key={`${item.ref_no}-${item.status}`}>
                  [{item.ref_no ?? '?'}] {item.status}，{item.figure_count} 张
                  {item.pdf_backend ? `，PDF 后端：${item.pdf_backend}` : ''}
                  {item.failures.length > 0 ? `；${item.failures.join('；')}` : ''}
                </li>
              ))}
            </ul>
          </section>
        )}
        <section className="full-power-card report-section">
          <h2>提纲</h2>
          <ReportText text={report.outline} />
        </section>
        <section className="full-power-card report-section">
          <h2>样章</h2>
          <ReportText text={report.sample} />
        </section>
        <section className="full-power-card report-section">
          <h2>正文</h2>
          <ReportText text={report.body} />
        </section>
        <nav className="download-list" aria-label="交付文件下载">
          {report.artifacts.map((artifact) => {
            const label = downloadLabels[artifact.name]
              ?? (artifact.name.endsWith('.pptx') ? '下载 PPT' : undefined)
              ?? (artifact.name.endsWith('-引言.docx') ? '下载引言 Word' : undefined)
              ?? (artifact.name.endsWith('-文献综述.docx') ? '下载文献综述 Word' : undefined)
              ?? (artifact.name.endsWith('.docx') ? '下载 Word 报告' : undefined)
            // Falling back to "download this file" keeps a newly added deliverable
            // reachable instead of silently hiding it because the label map lags
            // behind the backend.
            return (
              <a key={artifact.name} className="full-power-button" href={artifactUrl(artifact.url)} download>
                {label ?? `下载 ${artifact.name}`}
              </a>
            )
          })}
        </nav>
      </article>
    </main>
    </PageTransition>
  )
}
