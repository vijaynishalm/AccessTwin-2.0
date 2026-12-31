
export class LatestRequest {
  private controller?: AbortController;
  cancel = () => { this.controller?.abort(); };
  begin() {
    this.cancel();
    this.controller = new AbortController();
    return this.controller.signal;
  }
}

export function scopeKey(generation: number, organization: string | null, snapshot: string | null) {
  return JSON.stringify([generation, organization, snapshot]);
}

export function declaration(identity: string, roles: string[], declare: boolean, confirmEmpty: () => boolean) {
  if (!declare) return {};
  if (!roles.length && !confirmEmpty()) return null;
  return { [identity]: [...roles] };
}

export const emptyWarning = 'Declare zero required roles? This allows removal of ALL effective roles for this identity while still reporting declared access preserved.';
