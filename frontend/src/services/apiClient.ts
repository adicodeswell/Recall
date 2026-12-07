import type {
  AnswerSubmitRequest,
  AuthProvidersResponse,
  ByokConfig,
  DocumentIngestResponse,
  DocumentSummary,
  DueConceptItem,
  ErrorEnvelope,
  FeedbackResponse,
  HintResponse,
  ProviderValidateRequest,
  ProviderValidateResponse,
  QuickRevisionRequest,
  RevisionAnalyticsResponse,
  ScheduleDayItem,
  SessionConfigRequest,
  SessionResponse,
  SessionSummaryResponse,
  TextIngestRequest,
  TokenResponse,
  UserProfile,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: Record<string, unknown> | unknown[] | null;

  constructor(status: number, envelope: ErrorEnvelope) {
    super(envelope.message);
    this.status = status;
    this.code = envelope.code;
    this.details = envelope.details;
  }
}

interface RequestOptions {
  method?: string;
  token?: string | null;
  byok?: ByokConfig | null;
  body?: BodyInit | null;
  json?: unknown;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};

  if (opts.token) {
    headers["Authorization"] = `Bearer ${opts.token}`;
  }
  if (opts.byok) {
    headers["X-LLM-Provider"] = opts.byok.provider;
    if (opts.byok.apiKey) {
      headers["X-LLM-API-Key"] = opts.byok.apiKey;
    }
    if (opts.byok.model) {
      headers["X-LLM-Model"] = opts.byok.model;
    }
  }
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method: opts.method ?? "GET",
    headers,
    body: opts.json !== undefined ? JSON.stringify(opts.json) : opts.body,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const data = (await response.json().catch(() => null)) as
    | { error?: ErrorEnvelope }
    | T
    | null;

  if (!response.ok) {
    const errPayload: ErrorEnvelope =
      data && typeof data === "object" && "error" in data && data.error
        ? data.error
        : {
            code: "REQUEST_FAILED",
            message: `Request failed with status ${response.status}`,
            details: null,
          };
    throw new ApiClientError(response.status, errPayload);
  }

  return data as T;
}

export const apiClient = {
  getAuthProviders(): Promise<AuthProvidersResponse> {
    return request<AuthProvidersResponse>("/auth/providers");
  },

  register(email: string, name: string, password: string): Promise<TokenResponse> {
    return request<TokenResponse>("/auth/register", {
      method: "POST",
      json: { email, name, password },
    });
  },

  login(email: string, password: string): Promise<TokenResponse> {
    return request<TokenResponse>("/auth/login", {
      method: "POST",
      json: { email, password },
    });
  },

  devLogin(email: string, name: string): Promise<TokenResponse> {
    return request<TokenResponse>("/auth/dev-login", {
      method: "POST",
      json: { email, name },
    });
  },

  getMe(token: string): Promise<UserProfile> {
    return request<UserProfile>("/auth/me", { token });
  },

  validateProvider(
    token: string,
    payload: ProviderValidateRequest
  ): Promise<ProviderValidateResponse> {
    return request<ProviderValidateResponse>("/providers/validate", {
      method: "POST",
      token,
      json: payload,
    });
  },

  listDocuments(token: string): Promise<DocumentSummary[]> {
    return request<DocumentSummary[]>("/documents", { token });
  },

  ingestFile(
    token: string,
    formData: FormData
  ): Promise<DocumentIngestResponse> {
    return request<DocumentIngestResponse>("/documents/ingest", {
      method: "POST",
      token,
      body: formData,
    });
  },

  ingestText(
    token: string,
    payload: TextIngestRequest
  ): Promise<DocumentIngestResponse> {
    return request<DocumentIngestResponse>("/documents/ingest-text", {
      method: "POST",
      token,
      json: payload,
    });
  },

  deleteDocument(token: string, documentId: string): Promise<void> {
    return request<void>(`/documents/${documentId}`, {
      method: "DELETE",
      token,
    });
  },

  createSession(
    token: string,
    payload: SessionConfigRequest,
    byok: ByokConfig | null
  ): Promise<SessionResponse> {
    return request<SessionResponse>("/sessions", {
      method: "POST",
      token,
      byok,
      json: payload,
    });
  },

  getSession(token: string, sessionId: string): Promise<SessionResponse> {
    return request<SessionResponse>(`/sessions/${sessionId}`, { token });
  },

  requestHint(
    token: string,
    sessionId: string,
    questionId: string
  ): Promise<HintResponse> {
    return request<HintResponse>(
      `/sessions/${sessionId}/questions/${questionId}/hint`,
      { method: "POST", token }
    );
  },

  submitAnswer(
    token: string,
    sessionId: string,
    questionId: string,
    payload: AnswerSubmitRequest,
    byok: ByokConfig | null
  ): Promise<FeedbackResponse> {
    return request<FeedbackResponse>(
      `/sessions/${sessionId}/questions/${questionId}/submit`,
      { method: "POST", token, byok, json: payload }
    );
  },

  retryWeakConcepts(
    token: string,
    sessionId: string,
    byok: ByokConfig | null
  ): Promise<SessionResponse> {
    return request<SessionResponse>(`/sessions/${sessionId}/retry-weak`, {
      method: "POST",
      token,
      byok,
    });
  },

  getSessionSummary(
    token: string,
    sessionId: string
  ): Promise<SessionSummaryResponse> {
    return request<SessionSummaryResponse>(`/sessions/${sessionId}/summary`, {
      token,
    });
  },

  getDueRevisions(token: string): Promise<DueConceptItem[]> {
    return request<DueConceptItem[]>("/revisions/due", { token });
  },

  getRevisionSchedule(token: string, days = 14): Promise<ScheduleDayItem[]> {
    return request<ScheduleDayItem[]>(`/revisions/schedule?days=${days}`, {
      token,
    });
  },

  startQuickRevision(
    token: string,
    payload: QuickRevisionRequest,
    byok: ByokConfig | null
  ): Promise<SessionResponse> {
    return request<SessionResponse>("/revisions/quick-session", {
      method: "POST",
      token,
      byok,
      json: payload,
    });
  },

  getRevisionAnalytics(token: string): Promise<RevisionAnalyticsResponse> {
    return request<RevisionAnalyticsResponse>("/revisions/analytics", {
      token,
    });
  },
};
