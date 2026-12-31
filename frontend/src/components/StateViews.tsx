import { ApiError } from '../api/client';

export function LoadingState({ label = 'Loading live workspace data...' }: { label?: string }) {
  return (
    <div className="state-box" role="status" aria-live="polite">
      <h3>{label}</h3>
      <p>Fetching verified data from the AccessTwin backend.</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="state-box">
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
  onReauth,
}: {
  error: unknown;
  onRetry?: () => void;
  onReauth?: () => void;
}) {
  const apiErr = error instanceof ApiError ? error : null;
  const status = apiErr?.status;

  let title = 'Request failed';
  let detail = apiErr?.message ?? (error instanceof Error ? error.message : 'An unexpected error occurred.');

  if (status === 401) {
    title = 'Session expired or unauthorized (401)';
    detail = 'Your Keycloak access token is missing, expired, or rejected by the API. Sign in again to continue.';
  } else if (status === 403) {
    title = 'Access denied (403)';
    detail = 'Your current Keycloak role or organization mapping does not permit this operation.';
  } else if (status === 503) {
    title = 'Service unavailable (503)';
    detail = 'The backend database, graph engine, or Keycloak signing keys are currently unavailable.';
  }

  return (
    <div className="state-box" role="alert">
      <h3>{title}</h3>
      <p>{detail}</p>
      <div style={{ display: 'flex', gap: '8px', justifyContent: 'center' }}>
        {status === 401 && onReauth && (
          <button type="button" className="btn btn-primary" onClick={onReauth}>
            Sign in with Keycloak
          </button>
        )}
        {onRetry && status !== 401 && (
          <button type="button" className="btn" onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    </div>
  );
}
