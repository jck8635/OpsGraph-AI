import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import type { Core } from 'cytoscape'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { defaultQuestion, LanguageContext, useTranslation, type Language } from './i18n'
import { apiFetch, apiOrigin, clearDemoSession, connectDemo, hasDemoSession } from './api'
import './style.css'

type Row = { timestamp: string; cpu: number; memory: number; latency: number; error_rate: number; requests: number; score: number; alert: boolean }
type Service = Row & { id: string }
type Evidence = { id: string; title: string; service: string; kind: string; text: string; graph_hops?: number | null }
type Report = {
  service: string; summary: string; provider: string; tools: string[]; affected: Record<string, number>;
  language?: Language;
  evidence: Evidence[]; candidates: { hypothesis: string; next_step: string; evidence_ids: string[] }[];
}
type Run = { state: string; run_id: string; report?: Report }
type Model = {
  model: string; scaler: string; selected: boolean; validation_f1: number; f1: number; precision: number;
  recall: number; pr_auc: number; training_ms: number; inference_ms: number; false_positive_rate: number;
  scenarios: Record<string, { rows: number; alert_rate: number }>;
  loss: { epoch: number; train: number; validation: number }[]; score_summary: Record<string, number[]>;
}
const pages = ['대시보드', '모델 비교', '서비스 관계도', 'AI 장애 분석', '실험 결과'] as const
const percent = (value: number) => (value * 100).toFixed(1) + '%'
const metricLabels: Record<string, string> = {
  cpu: 'CPU 사용률', memory: '메모리 사용률', latency: '응답 시간', error_rate: '오류율',
  requests: '요청 수', score: '이상 점수', train: '학습', validation: '검증', normal: '정상', anomaly: '이상',
}
const scenarioLabels: Record<string, string> = {
  normal: '정상', cpu_overload: 'CPU 과부하', memory_leak: '메모리 누수', db_delay: 'DB 지연',
  api_errors: 'API 오류', traffic_spike: '트래픽 급증', compound: '복합 장애',
  normal_growth: '정상 트래픽 증가', gradual: '점진적 이상',
}
const stepLabels: Record<string, string> = {
  observe: '상태 확인', retrieve: '근거 검색', assess: '영향 평가', review: '보고서 검토', __interrupt__: '승인 대기',
}
const errorLabels: Record<string, string> = {
  'AI 모델의 응답 시간이 초과됐습니다. 잠시 후 다시 시도해 주세요.': 'AI 모델의 응답 시간이 초과됐습니다. 잠시 후 다시 시도해 주세요.',
  'Analysis failed. Check tool and provider configuration.': '분석에 실패했습니다. 도구와 AI 제공자 설정을 확인하세요.',
  'Knowledge retrieval failed. Check graph configuration.': '분석 근거를 불러오지 못했습니다. 그래프 설정을 확인하세요.',
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(path, init)
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new Error(errorLabels[error.detail] ?? '요청에 실패했습니다 (' + response.status + ')')
  }
  return response.json()
}

function Chart({ rows, fields, label, threshold }: { rows: object[]; fields: string[]; label: string; threshold?: number }) {
  const { t } = useTranslation()
  return <section className="panel"><h2>{label}</h2><div className="chart">
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={rows}>
        <CartesianGrid strokeDasharray="3 5" stroke="#28364e" />
        <XAxis dataKey={'timestamp' in (rows[0] ?? {}) ? 'timestamp' : 'epoch'} tickFormatter={value => String(value).includes('T') ? value.slice(11, 16) : value} />
        <YAxis width={58} />
        <Tooltip contentStyle={{ background: '#17243a', border: '1px solid #314565' }} />
        {threshold != null && <ReferenceLine y={threshold} stroke="#fb8b75" strokeDasharray="6 4" />}
        {fields.map((field, index) => <Line key={field} dataKey={field} name={t(metricLabels[field])} stroke={['#6ee7c8', '#86a9ff', '#ffc17d'][index]} dot={false} isAnimationActive={false} />)}
      </LineChart>
    </ResponsiveContainer>
  </div><div className="muted">{fields.map(field => t(metricLabels[field])).join(' · ')}{threshold != null && t(" · 점선은 경보 기준")}</div></section>
}

function Topology({ active, services }: { active: string; services: Service[] }) {
  const { t } = useTranslation()
  const ref = useRef<HTMLDivElement>(null)
  const [edges, setEdges] = useState<{ nodes: string[]; edges: [string, string][] }>()
  const [affected, setAffected] = useState<Record<string, number>>({})
  const [error, setError] = useState('')
  useEffect(() => { api<typeof edges>('/graph').then(setEdges).catch(error => setError(error.message)) }, [])
  useEffect(() => {
    let current = true
    api<{ affected: Record<string, number> }>('/graph/' + active + '/impact')
      .then(result => { if (current) setAffected(result.affected) })
      .catch(error => { if (current) setError(error.message) })
    return () => { current = false }
  }, [active])
  useEffect(() => {
    if (!ref.current || !edges) return
    let graph: Core | undefined
    let disposed = false
    import('cytoscape').then(({ default: cytoscape }) => {
      if (!ref.current || disposed) return
      graph = cytoscape({
      container: ref.current,
      elements: [
        ...edges.nodes.map(id => ({ data: { id }, classes: [id === active ? 'active' : '', id in affected ? 'affected' : '', services.find(s => s.id === id)?.alert ? 'alert' : ''].join(' ') })),
        ...edges.edges.map(([source, target]) => ({ data: { source, target } })),
      ],
      layout: { name: 'breadthfirst', directed: true, padding: 45 },
      style: [
        { selector: 'node', style: { label: 'data(id)', color: '#e8f1ff', 'background-color': '#526f9b', 'font-size': 13, 'text-margin-y': 5 } },
        { selector: 'node.active', style: { 'background-color': '#6ee7c8' } },
        { selector: 'node.affected', style: { 'background-color': '#ffc17d' } },
        { selector: 'node.alert', style: { 'border-color': '#fb8b75', 'border-width': 4 } },
        { selector: 'edge', style: { 'curve-style': 'bezier', 'target-arrow-shape': 'triangle', 'target-arrow-color': '#537196', 'line-color': '#537196', width: 2 } },
      ],
      })
    }).catch(error => { if (!disposed) setError(error.message) })
    return () => { disposed = true; graph?.destroy() }
  }, [edges, active, affected, services])
  return <section className="panel"><h2>{t("서비스 의존 관계")}</h2>{error && <p role="alert">{t(error)}</p>}
    <div className="topology" ref={ref} aria-label={t("서비스 의존 관계 그래프")} />
    <p className="muted">{t("화살표는 서비스를 사용하는 쪽에서 의존 대상으로 향합니다. 초록색은 선택한 서비스, 주황색은 영향받는 서비스, 빨간 테두리는 경보가 발생한 서비스를 뜻합니다.")}</p>
    <h3>{t("{service} 장애 시 영향 범위", { service: active })}</h3><p>{Object.entries(affected).map(([id, hops]) => id + ' · ' + hops + t("홉")).join(' / ') || t("영향받는 서비스가 없습니다.")}</p>
  </section>
}

function Models() {
  const { t } = useTranslation()
  const [models, setModels] = useState<Model[] | null>()
  const [error, setError] = useState('')
  useEffect(() => { api<{ data: Model[] | null }>('/experiments/models').then(value => setModels(value.data)).catch(error => setError(error.message)) }, [])
  if (error) return <p role="alert">{t(error)}</p>
  if (!models) return <p>{t(models === null ? "모델 학습을 실행하면 결과가 표시됩니다." : "모델 결과를 불러오는 중…")}</p>
  const selected = models.find(model => model.selected)
  return <><section className="panel"><h2>{t("테스트 데이터 평가 결과")}</h2>
    {selected && <p className="muted">{t("검증 F1이 가장 높은 {model}({f1})을 선택했습니다. 동률이면 학습 시간이 짧은 모델을 선택합니다.", { model: selected.model, f1: percent(selected.validation_f1) })}</p>}
    <div className="scroll"><table><thead><tr>{['모델', '정밀도', '재현율', 'F1', 'PR-AUC', '오탐률', '학습 시간 (ms)', '추론 시간 (ms)'].map(title => <th key={title}>{t(title)}</th>)}</tr></thead>
      <tbody>{models.map(model => <tr key={model.model + model.scaler}><th>{model.model}<small>{model.scaler}</small></th>
        {[model.precision, model.recall, model.f1, model.pr_auc, model.false_positive_rate].map((value, index) => <td key={index}>{percent(value)}</td>)}
        <td>{model.training_ms.toFixed(1)}</td><td>{model.inference_ms.toFixed(1)}</td></tr>)}</tbody>
    </table></div></section>
    <section className="panel"><h2>{t("시나리오별 경보율")}</h2><div className="scroll"><table><thead><tr><th>{t("모델")}</th>{Object.keys(models[0].scenarios).map(label => <th key={label}>{t(scenarioLabels[label] ?? label)}</th>)}</tr></thead>
      <tbody>{models.map(model => <tr key={model.model + model.scaler}><th>{model.model} · {model.scaler}</th>{Object.keys(models[0].scenarios).map(label => <td key={label}>{percent(model.scenarios[label].alert_rate)}</td>)}</tr>)}</tbody></table></div></section>
    {models.filter(model => model.loss.length).map(model => <div className="grid" key={model.model}>
      <Chart rows={model.loss} fields={['train', 'validation']} label={model.model + t(" 학습 손실")} />
      <Chart rows={[10, 50, 90].map((epoch, index) => ({ epoch, normal: model.score_summary.normal[index], anomaly: model.score_summary.anomaly[index] }))} fields={['normal', 'anomaly']} label={model.model + t(" 재구성 오차 백분위수")} />
    </div>)}</>
}

function Agent({ service }: { service: string }) {
  const { language, t } = useTranslation()
  const [draft, setQuestion] = useState<string>()
  const question = draft ?? t(defaultQuestion)
  const [review, setReview] = useState(false)
  const [run, setRun] = useState<Run>()
  const [history, setHistory] = useState<(Report & { id: number })[]>([])
  const [steps, setSteps] = useState<string[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = () => api<typeof history>('/history').then(setHistory).catch(error => setError(error.message))
  useEffect(() => { void refresh() }, [])

  async function analyze() {
    setBusy(true); setError(''); setRun(undefined); setSteps([])
    try {
      const response = await apiFetch('/analysis/stream', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ service, question, review, language }),
      })
      if (!response.ok || !response.body) throw new Error('분석을 시작할 수 없습니다.')
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
      let buffer = ''
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += value
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''
        for (const frame of frames) {
          if (!frame.startsWith('data: ')) continue
          const event = JSON.parse(frame.slice(6))
          if (event.error) throw new Error(errorLabels[event.error] ?? '분석에 실패했습니다.')
          if (event.node) setSteps(previous => [...previous, stepLabels[event.node] ?? event.node])
          if (event.result) setRun(event.result)
        }
      }
      await refresh()
    } catch (exception) { setError((exception as Error).message) }
    finally { setBusy(false) }
  }

  async function approve(approved: boolean) {
    if (!run) return
    setBusy(true); setError('')
    try {
      setRun(await api<Run>('/analysis/' + run.run_id + '/review', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ approved }),
      }))
      await refresh()
    } catch (exception) { setError((exception as Error).message) }
    finally { setBusy(false) }
  }

  const report = run?.report
  return <><form className="panel" onSubmit={event => { event.preventDefault(); void analyze() }}>
    <h2>{t("{service} 장애 분석", { service })}</h2><label htmlFor="question">{t("분석 질문")}</label>
    <textarea id="question" value={question} required maxLength={600} onChange={event => setQuestion(event.target.value)} />
    <label className="check"><input type="checkbox" checked={review} onChange={event => setReview(event.target.checked)} /> {t("저장 전에 승인 받기")}</label>
    <button className="primary" disabled={busy || run?.state === 'review' || !question.trim()}>{t(busy ? "분석 중…" : "분석 시작")}</button>
    {steps.length > 0 && <p className="muted" aria-live="polite">{steps.map(tStep => t(tStep)).join(' → ')}</p>}{error && <p role="alert">{t(error)}</p>}
  </form>
  {run?.state === 'review' && <section className="panel"><h2>{t("보고서 승인 대기")}</h2><button disabled={busy} onClick={() => void approve(true)}>{t("승인")}</button> <button disabled={busy} onClick={() => void approve(false)}>{t("반려")}</button></section>}
  {run?.state === 'rejected' && <p>{t("보고서가 반려되었습니다.")}</p>}
  {report && <section className="panel"><h2>{t("분석 결과 · ")}{report.provider}</h2><p lang={report.language}>{report.summary}</p>
    <p className="muted">{t("사용한 도구 · ")}{report.tools.join(', ')}</p><p>{t("영향 가능성이 있는 서비스 · ")}{Object.keys(report.affected).join(', ') || t("확인된 서비스 없음")}</p>
    {report.candidates.map(candidate => <article key={candidate.hypothesis}><h3>{candidate.hypothesis}</h3><p>{candidate.next_step} [{candidate.evidence_ids.join(', ')}]</p></article>)}
    <h3>{t("분석 근거")}</h3>{report.evidence.map(item => <details key={item.id}><summary>{item.title} · {t(item.kind)}{item.graph_hops != null && ' · ' + item.graph_hops + t("홉")}</summary><p>{item.text}</p></details>)}</section>}
  <section className="panel"><h2>{t("분석 이력")}</h2>{history.length ? history.map(item => <details key={item.id}><summary>#{item.id} · {item.service} · {item.provider}</summary><p>{item.summary}</p></details>) : <p>{t("저장된 보고서가 없습니다.")}</p>}</section></>
}

const experiments = ['rag', 'rag-answers', 'database', 'algorithms', 'agent', 'performance']
const experimentTitles: Record<string, string> = {
  rag: 'RAG', 'rag-answers': 'RAG 답변 평가', database: '데이터베이스', algorithms: '탐색 알고리즘',
  agent: '에이전트 실행 방식', performance: '처리 성능',
}
const experimentColumns: Record<string, string> = {
  nodes: '노드 수', depth: '탐색 깊이', reachable: '도달 노드 수', bfs_ms: 'BFS (ms)', dfs_ms: 'DFS (ms)',
  postgres_ms: 'PostgreSQL (ms)', postgres_unindexed_ms: 'PostgreSQL 인덱스 미적용 (ms)', neo4j_ms: 'Neo4j (ms)',
  python_bfs_ms: 'Python BFS (ms)', keys: '조회 키 수', rows: '행 수', repeated_ms: '반복 조회 (ms)', batch_ms: '일괄 조회 (ms)',
  mode: '검색 방식', recall_at_4: 'Recall@4', mrr: 'MRR', unknown_abstention_rate: '답 없음 질문에서 빈 결과 비율',
  exact_evidence_correctness: '근거 ID 일치율', verbatim_quote_faithfulness: '원문 인용 일치율',
  unsupported_answer_rate: '근거 없는 답변 비율', mean_total_ms: '평균 응답 시간 (ms)', input_tokens: '입력 토큰',
  output_tokens: '출력 토큰', workflow: '실행 방식', median_ms: '중앙값 (ms)', operations: '작업 수',
  delay_ms: '작업당 대기 시간 (ms)', sequential_ms: '순차 처리 (ms)', concurrent_ms: '동시 처리 (ms)',
  items: '항목 수', loop_ms: '반복문 (ms)', vector_ms: '벡터 연산 (ms)', conditions: '실험 조건',
}
const experimentValues: Record<string, string> = {
  vector: '벡터 검색', graph: '그래프 검색', hybrid: '혼합 검색', 'Preallocated array, median of 12': '사전 할당된 배열, 12회 측정 중앙값',
}
const experimentNotes: Record<string, string> = {
  rag: '검색 누락을 줄이기 위해 기본값은 혼합 검색입니다. 그래프 검색은 지정된 서비스에서 시작합니다.',
  'rag-answers': '정답 근거의 ID 일치 여부와 원문 인용 여부로 답변을 평가했습니다.',
  database: '분석 이력은 SQLite에 저장하며, Neo4j에서 근거를 조회할 수 있습니다. 측정 시간에는 데이터베이스 요청과 응답이 포함됩니다.',
  algorithms: '영향 분석에서 BFS로 최소 홉을 구합니다. 두 방식의 측정 시간에 인접 리스트 생성 시간이 포함됩니다.',
  agent: 'LangGraph는 승인 대기 시 분석 상태를 저장합니다. 두 방식에 동일한 조회 도구와 모의 응답을 사용했습니다.',
  performance: 'I/O 실험은 대기 시간을 모의로 재현했습니다. NumPy 실험은 배열을 할당한 상태에서 시작했습니다.',
}
type ExperimentData = {
  conditions?: string
  model?: string
  rows?: Record<string, unknown>[]
  batch_reads?: Record<string, unknown>[]
  modes?: Record<string, Record<string, unknown>>
  median_ms?: Record<string, number>
  simulated_io?: Record<string, number>
  numpy?: Record<string, unknown>
}

function ExperimentTable({ rows }: { rows: Record<string, unknown>[] }) {
  const { t } = useTranslation()
  const columns = Object.keys(rows[0] ?? {}).filter(key => rows[0][key] === null || typeof rows[0][key] !== 'object')
  return <div className="scroll"><table><thead><tr>{columns.map(key => <th scope="col" key={key}>{t(experimentColumns[key] ?? key)}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={index}>{columns.map(key => {
      const value = row[key]
      const displayed = typeof value === 'number' && !Number.isInteger(value) ? value.toFixed(4) : String(value ?? '—')
      return <td key={key}>{t(experimentValues[displayed] ?? displayed)}</td>
    })}</tr>)}</tbody></table></div>
}

function Experiments() {
  const { t } = useTranslation()
  const [results, setResults] = useState<Record<string, ExperimentData | null>>({})
  const [error, setError] = useState('')
  useEffect(() => {
    Promise.all(experiments.map(async name => [name, (await api<{ data: ExperimentData | null }>('/experiments/' + name)).data] as const))
      .then(entries => setResults(Object.fromEntries(entries))).catch(error => setError(error.message))
  }, [])
  return <>{error && <p role="alert">{t(error)}</p>}{experiments.map(name => {
    const data = results[name]
    return <section className="panel" key={name}><h2>{t(experimentTitles[name])}</h2>
      {data === undefined ? <p>{t("불러오는 중…")}</p> : data === null ? <p>{t("아직 실험 결과가 없습니다.")}</p> : <>
        {data.model && <p>{t("모델 · ")}{data.model}</p>}
        <p className="muted">{t(experimentNotes[name])}</p>
        {data.rows && <ExperimentTable rows={data.rows} />}
        {data.modes && <ExperimentTable rows={Object.entries(data.modes).map(([mode, values]) => ({ mode, ...values }))} />}
        {data.batch_reads && <><h3>{t("일괄 조회")}</h3><ExperimentTable rows={data.batch_reads} /></>}
        {data.median_ms && <ExperimentTable rows={Object.entries(data.median_ms).map(([workflow, median_ms]) => ({ workflow, median_ms }))} />}
        {data.simulated_io && <ExperimentTable rows={[data.simulated_io]} />}
        {data.numpy && <ExperimentTable rows={[data.numpy]} />}
        <details><summary>{t("상세 원본 데이터")}</summary><pre>{JSON.stringify(data, null, 2)}</pre></details>
      </>}
    </section>
  })}</>
}

function App({ setLanguage, disconnect }: { setLanguage: (language: Language) => void; disconnect?: () => void }) {
  const { language, t } = useTranslation()
  const [page, setPage] = useState<(typeof pages)[number]>('대시보드')
  const [service, setService] = useState('api')
  const [range, setRange] = useState(180)
  const [services, setServices] = useState<Service[]>([])
  const [metrics, setMetrics] = useState<{ model: string; threshold: number; rows: Row[] }>()
  const [error, setError] = useState('')
  useEffect(() => { api<Service[]>('/services').then(setServices).catch(error => setError(error.message)) }, [])
  useEffect(() => {
    let current = true
    setMetrics(undefined)
    api<typeof metrics>('/services/' + service + '/metrics?limit=' + range).then(data => { if (current) setMetrics(data) })
      .catch(error => { if (current) setError(error.message) })
    return () => { current = false }
  }, [service, range])
  const alerts = services.filter(item => item.alert).length
  const latest = metrics?.rows.at(-1)
  return <div className="shell">
    <aside><div className="brand"><span aria-hidden="true">◈</span> OpsGraph AI</div><nav aria-label={t("화면 메뉴")}>
      {pages.map(entry => <button key={entry} aria-current={entry === page ? 'page' : undefined} onClick={() => setPage(entry)}>{t(entry)}</button>)}
    </nav><div className="environment"><i /> {t("시뮬레이션 환경")}</div></aside>
    <main><header><h1>{t(page)}</h1><div className="header-controls">
      {disconnect && <button onClick={disconnect}>{language === 'ko' ? '연결 종료' : 'Disconnect'}</button>}
      {['대시보드', '서비스 관계도', 'AI 장애 분석'].includes(page) && <label htmlFor="service">{t("서비스")} <select id="service" aria-label={t("서비스")} value={service} onChange={event => setService(event.target.value)}>{['frontend', 'api', 'postgres', 'redis', 'ai', 'llm'].map(id => <option key={id}>{id}</option>)}</select></label>}
      <label htmlFor="language">{t('언어')} <select id="language" aria-label={t('언어')} value={language} onChange={event => setLanguage(event.target.value === 'en' ? 'en' : 'ko')}>
        <option value="ko" lang="ko">한국어</option><option value="en" lang="en">English</option>
      </select></label>
    </div></header>
      {error && <p role="alert">{t(error)}</p>}
      {page === '대시보드' && <>
        <div className="stats">{([['전체 서비스', services.length], ['정상', services.length - alerts], ['경보 발생', alerts], ['응답 지연', latest ? latest.latency.toFixed(0) + ' ms' : '…']] as const).map(([label, value]) => <section className="panel stat" key={label}><span>{t(label)}</span><strong>{value}</strong></section>)}</div>
        <div className="metric-options"><p className="muted">{metrics ? t("탐지 모델 · ") + metrics.model + " / UTC" : t("메트릭을 불러오는 중…")}</p>
        <label htmlFor="range">{t("조회 구간")} <select id="range" aria-label={t("조회 구간")} value={range} onChange={event => setRange(Number(event.target.value))}>
          <option value={60}>{t("60분")}</option><option value={180}>{t("180분")}</option><option value={700}>{t("700분")}</option>
        </select></label></div>
        {metrics && <><div className="grid">
          <Chart rows={metrics.rows} fields={['cpu', 'memory']} label={t("리소스 사용률 (%)")} />
          <Chart rows={metrics.rows} fields={['latency']} label={t("응답 시간 (ms)")} />
          <Chart rows={metrics.rows.map(row => ({ ...row, error_rate: row.error_rate * 100 }))} fields={['error_rate']} label={t("오류율 (%)")} />
          <Chart rows={metrics.rows} fields={['score']} label={t("이상 점수")} threshold={metrics.threshold} />
          <Chart rows={metrics.rows} fields={['requests']} label={t("분당 요청 수")} />
        </div></>}
      </>}
      {page === '모델 비교' && <Models />}
      {page === '서비스 관계도' && <Topology active={service} services={services} />}
      {page === 'AI 장애 분석' && <Agent service={service} />}
      {page === '실험 결과' && <Experiments />}
    </main>
  </div>
}

function DemoAccess({ onConnect }: { onConnect: () => void }) {
  const { language } = useTranslation()
  const ko = language === 'ko'
  const [token, setToken] = useState('')
  const [status, setStatus] = useState<'idle' | 'loading' | 'denied' | 'unavailable'>('idle')
  const messages = ko
    ? { denied: '접근 코드 또는 서버 상태를 확인하세요.', unavailable: '서버와 연결할 수 없습니다.' }
    : { denied: 'Check the access code or server status.', unavailable: 'Unable to connect to the server.' }
  return <main><form className="panel" onSubmit={async event => {
    event.preventDefault()
    setStatus('loading')
    try {
      if (await connectDemo(token.trim())) onConnect()
      else setStatus('denied')
    } catch { setStatus('unavailable') }
  }}>
    <h1>OpsGraph AI</h1>
    <p>{ko ? '시연 접근 코드를 입력하세요.' : 'Enter your demo access code.'}</p>
    <label htmlFor="demo-token">{ko ? '접근 코드' : 'Access code'} </label>
    <input id="demo-token" type="password" autoComplete="off" required value={token} onChange={event => setToken(event.target.value)} />
    <button disabled={status === 'loading'}>{ko ? '접속' : 'Connect'}</button>
    {(status === 'denied' || status === 'unavailable') && <p role="alert">{messages[status]}</p>}
  </form></main>
}

function LocalizedApp() {
  const [language, setLanguage] = useState<Language>(() => localStorage.getItem('opsgraph-language') === 'en' ? 'en' : 'ko')
  const [connected, setConnected] = useState(hasDemoSession)
  useEffect(() => {
    document.documentElement.lang = language
    localStorage.setItem('opsgraph-language', language)
  }, [language])
  return <LanguageContext.Provider value={language}>
    {apiOrigin && !connected ? <DemoAccess onConnect={() => setConnected(true)} />
      : <App setLanguage={setLanguage} disconnect={apiOrigin ? () => { clearDemoSession(); setConnected(false) } : undefined} />}
  </LanguageContext.Provider>
}

createRoot(document.getElementById('root')!).render(<LocalizedApp />)
