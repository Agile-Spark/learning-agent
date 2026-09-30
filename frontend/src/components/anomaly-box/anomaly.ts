export type AnomalyKind = '401' | '403' | '404' | '500' | '502' | 'network';

export const anomalyImages: Record<
  AnomalyKind,
  { src: string; width: number; height: number }
> = {
  '401': { src: '/anomaly/401.png', width: 506, height: 422 },
  '403': { src: '/anomaly/403.png', width: 460, height: 417 },
  '404': { src: '/anomaly/404.png', width: 1536, height: 1024 },
  '500': { src: '/anomaly/500.png', width: 520, height: 432 },
  '502': { src: '/anomaly/502.png', width: 590, height: 400 },
  network: { src: '/anomaly/network-error.png', width: 605, height: 405 },
};
