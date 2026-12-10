export type Verdict = 'UNSAFE' | 'SUSPICIOUS' | 'NOT_FLAGGED' | 'INCONCLUSIVE'
export type AnalysisStatus = 'pending' | 'running' | 'completed' | 'partial' | 'failed' | 'unsupported' | 'rate_limited'
export interface LiveStage {
  label: string
  checkId?: string
  status?: AnalysisStatus | null
}
export type Coverage = 'covered' | 'no_data' | 'not_checked' | 'unavailable'
export type ArtifactKind = 'message' | 'screenshot' | 'url' | 'qr' | 'file' | 'hash'
export type Method = 'context' | 'extraction' | 'lookup' | 'static' | 'dynamic' | 'authenticity'
export type Signal = 'strong_flag' | 'warning' | 'no_flag' | 'unknown'
export type Specialist = 'message' | 'url' | 'file'
export type LiveFileTool = 'file' | 'qr' | 'image' | 'email'
export type ImageScope = 'authenticity' | 'security' | 'combined'

export interface Artifact {
  id: string
  kind: ArtifactKind
  label: string
  parentId?: string
  displayValue: string
  extractionStatus: 'not_needed' | 'needs_confirmation' | 'confirmed'
  sha256?: string
  imageInfo?: { format: string; size: number }
  verdict?: Verdict
  authenticity?: {
    assessment: 'possible_ai_generated' | 'possible_manipulated' | 'no_indication' | 'inconclusive' | 'not_checked'
    evidenceIds: string[]
    scores?: { aiGenerated?: number; deepfake?: number }
    generators?: Record<string, number>
  }
}

export interface ConsentScope {
  data: string
  recipient: string
  purpose: string
  visibility: string
}

export interface CheckPlan {
  id: string
  artifactId: string
  label: string
  source: string
  method: Method
  required: boolean
  external?: ConsentScope
}

export interface Check extends Omit<CheckPlan, 'external'> {
  status: AnalysisStatus | null
  coverage: Coverage
  reason?: string
  attemptId?: string
  retryAt?: string
  retryable?: boolean
  consent?: ConsentScope & { decision: 'pending' | 'granted' | 'declined' }
}

export interface Evidence {
  id: string
  checkId: string
  attemptId: string
  signal: Signal
  finding: string
  rawResult?: string
  retrievedAt: string
  analyzedAt?: string
  limitations: string[]
}

export interface Action {
  text: string
  evidenceIds: string[]
}

export interface CaseReport {
  id: string
  createdAt: string
  mode: 'mock' | 'live'
  imageScope?: ImageScope
  status: AnalysisStatus
  verdict: Verdict | null
  summary: string
  artifacts: Artifact[]
  checks: Check[]
  evidence: Evidence[]
  actions: Action[]
}

export type DemoInput =
  | { kind: 'text'; value: string }
  | { kind: 'file'; name: string; mime: string; size: number; digest?: string; publicPath?: string }

export interface DemoExample {
  id: string
  title: string
  detail: string
  specialist: Specialist
  input: DemoInput
  preview?: 'P1'
}

export interface AnalysisPlan {
  example: DemoExample
  artifacts: Artifact[]
  checks: CheckPlan[]
  externalConsent?: 'per-check'
  imageScope?: ImageScope
  notice?: string
  confirmation?: {
    label: string
    initialText?: string
    exampleText?: string
    preview?: string
  }
}

export interface AnalysisRequest {
  exampleId: string
  allowExternal: boolean
  approvedExternalChecks?: string[]
  imageScope?: ImageScope
  optionalChecks: string[]
  confirmed: boolean
  existing?: CaseReport
}

/** Asal teks yang diperiksa bila bukan ketikan/tempelan langsung. */
export interface TextSource {
  kind: 'screenshot'
  name: string
}

/** Hasil OCR lokal dari backend (/api/extract-text). */
export interface ExtractedText {
  status: 'completed' | 'empty' | 'unavailable' | 'failed'
  text: string
  lines: number
  confidence: number | null
  reason: string
}

/** Bantuan insiden: pohon keputusan lokal di backend/cekdulu/incident.py. */
export interface IncidentScenario {
  id: string
  label: string
}

export interface IncidentStep {
  id: string
  text: string
  why: string
  refs: { label: string; url: string }[]
}

export type IncidentUrgency = 'tinggi' | 'sedang' | 'rendah'

export interface IncidentPlan {
  selected: string[]
  urgency: IncidentUrgency | null
  summary: string
  groups: { when: 'sekarang' | 'hari_ini' | 'berikutnya'; label: string; steps: IncidentStep[] }[]
}

export interface AnalysisService {
  examples: readonly DemoExample[]
  prepare(exampleId: string, signal?: AbortSignal): Promise<AnalysisPlan>
  run(request: AnalysisRequest, onUpdate: (report: CaseReport) => void, signal: AbortSignal, onStage?: (stage: LiveStage) => void): Promise<CaseReport>
  retry(exampleId: string, report: CaseReport, onUpdate: (report: CaseReport) => void, signal: AbortSignal, onStage?: (stage: LiveStage) => void, allowExternal?: boolean): Promise<CaseReport>
  nextExample(exampleId: string): string | undefined

  /** Opsional: buat kasus live dari teks bebas (source: asal teks, mis. hasil OCR tangkapan layar). */
  createLive?(text: string, source?: TextSource): DemoExample

  /** Opsional: baca teks dari gambar secara lokal di backend (OCR). */
  extractText?(file: File, signal?: AbortSignal): Promise<ExtractedText>

  /** Opsional: kejadian dan langkah aman setelah pengguna terlanjur bertindak. */
  incidentScenarios?(signal?: AbortSignal): Promise<IncidentScenario[]>
  incidentPlan?(selected: string[], signal?: AbortSignal): Promise<IncidentPlan>

  /** Opsional: buat kasus live dari file yang di-upload. */
  createLiveFile?(file: File, tool?: LiveFileTool): DemoExample

  /** Lepaskan masukan mentah setelah kasus selesai atau dibuang. */
  release?(exampleId: string): void
}
