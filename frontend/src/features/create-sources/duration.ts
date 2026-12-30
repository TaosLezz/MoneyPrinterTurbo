// Mirrors webui/features/audio/duration.py. Only measured audio may be used for quotes.
export function estimateNarration(text: string, rate: number): [number, number] | null {
  const script = /[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]/gu;
  const characters = text.match(script)?.length ?? 0;
  const words = text.replace(script, " ").match(/[\p{L}\p{N}_]+(?:[-'’][\p{L}\p{N}_]+)*/gu)?.length ?? 0;
  const pauses = text.match(/[,，.。!?！？;；:：]/g)?.length ?? 0;
  const seconds = (characters / 4.2 + words / 2.6 + pauses * 0.12) / Math.max(rate || 1, 0.1);
  if (!seconds) return null;
  const bound = (factor: number) => Number(Math.max(1, seconds * factor).toFixed(1));
  return [bound(0.85), bound(1.15)];
}
