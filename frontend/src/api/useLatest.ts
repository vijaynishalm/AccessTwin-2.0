import { useLayoutEffect, useState } from 'react';
import { LatestRequest } from './scope';

export function useLatest() {
  const [request] = useState(() => new LatestRequest());
  useLayoutEffect(() => request.cancel, [request]);
  return request;
}
