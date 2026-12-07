export type ProviderName = "groq" | "openai" | "anthropic" | "gemini" | "ollama";

export type AssessmentMode =
  | "free_text"
  | "mcq"
  | "hybrid"
  | "paired"
  | "rapid_fire";

export type DepthFocus = "conceptual" | "application" | "comparison" | "mixed";
export type DifficultyLevel = "easy" | "medium" | "hard" | "mixed";
export type GradingStrictness = "lenient" | "standard" | "interview_strict";
export type Verdict = "correct" | "partial" | "incorrect" | "needs_review" | "skipped";
export type PointStatus = "met" | "missing" | "contradicted" | "unclear";

export interface ErrorEnvelope {
  code: string;
  message: string;
  details: Record<string, unknown> | unknown[] | null;
}

export interface AuthProvidersResponse {
  email_password: boolean;
  google: boolean;
  github: boolean;
  dev_login: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  role: string;
  avatar_url: string | null;
  oauth_provider: string;
  daily_demo_calls: number;
  free_tier_daily_limit: number;
  demo_calls_remaining: number;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface ProviderValidateRequest {
  provider: ProviderName;
  api_key: string | null;
  model: string | null;
}

export interface ProviderValidateResponse {
  valid: boolean;
  provider: ProviderName;
  model: string;
  message: string;
}

export interface ByokConfig {
  provider: ProviderName;
  apiKey: string;
  model: string;
}

export interface IngestedPage {
  page_index: number;
  page_number: number;
  char_offset: number;
  char_count: number;
  text: string;
}

export interface DocumentIngestResponse {
  document_id: string;
  source_name: string;
  file_type: string;
  subject_tag: string | null;
  page_count: number;
  chunk_count: number;
  indexed: boolean;
  already_existed?: boolean;
  total_chars: number;
  pages: IngestedPage[];
}

export interface DocumentSummary {
  document_id: string;
  source_name: string;
  file_type: string;
  subject_tag: string | null;
  page_count: number;
  chunk_count: number;
  total_chars: number;
  created_at?: string | null;
}

export interface TextIngestRequest {
  text: string;
  title: string;
  subject_tag?: string | null;
  chunk_size?: number | null;
  chunk_overlap?: number | null;
}

export interface SessionConfigRequest {
  document_ids: string[];
  topic: string | null;
  assessment_mode: AssessmentMode;
  depth_focus: DepthFocus;
  difficulty: DifficultyLevel;
  question_count: number;
  strictness: GradingStrictness;
  allow_hints: boolean;
  require_confidence_rating: boolean;
  timed_seconds_per_question: number | null;
}

export interface PublicMCQOption {
  option_id: string;
  text: string;
}

export interface PublicQuestion {
  question_id: string;
  index: number;
  topic: string;
  question_type: "free_text" | "mcq";
  difficulty: "easy" | "medium" | "hard";
  question: string;
  options: PublicMCQOption[];
}

export interface SessionResponse {
  session_id: string;
  status: "active" | "completed";
  config: SessionConfigRequest;
  total_questions: number;
  insufficient_evidence_note: string | null;
  processing_ms: number;
  questions: PublicQuestion[];
}

export interface PointResult {
  point_index: number;
  status: PointStatus;
}

export interface SourceCitation {
  chunk_id: string;
  source_name: string;
  page_number: number;
  excerpt: string;
}

export interface FeedbackResponse {
  question_id: string;
  verdict: Verdict;
  points: PointResult[];
  explanation: string;
  improvement: string;
  reference_answer: string;
  hint_used: boolean;
  citations: SourceCitation[];
  processing_ms: number;
}

export interface HintResponse {
  question_id: string;
  hint: string;
  hint_used: boolean;
}

export interface AnswerSubmitRequest {
  answer_text?: string | null;
  selected_option_id?: string | null;
  is_skipped?: boolean;
  confidence_level?: number | null;
}

export interface SessionSummaryResponse {
  session_id: string;
  total_questions: number;
  correct: number;
  partial: number;
  incorrect: number;
  skipped: number;
  needs_review: number;
  first_attempt_accuracy: number;
  weak_topics: string[];
  concept_statuses: Record<string, string>;
}

export interface DueConceptItem {
  concept_id: string;
  document_id: string;
  topic: string;
  mastery_state: string;
  misconception_flag: boolean;
  streak: number;
  last_verdict: string | null;
  next_review_at: string;
  overdue_hours: number;
}

export interface ScheduleDayItem {
  date: string;
  due_count: number;
  topics: string[];
}

export interface QuickRevisionRequest {
  limit: number;
  assessment_mode: AssessmentMode;
  strictness: GradingStrictness;
}

export interface RevisionAnalyticsResponse {
  total_concepts: number;
  demonstrated: number;
  partially_demonstrated: number;
  needs_review: number;
  untested: number;
  misconception_count: number;
  total_attempts: number;
  first_attempt_accuracy: number;
  recurring_misconceptions: string[];
}
