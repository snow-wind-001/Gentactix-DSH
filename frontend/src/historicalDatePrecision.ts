const labels = new Map([
  ['minute', '分钟'], ['hour', '小时'], ['day', '日'],
  ['period', '时段'], ['range', '日期范围'],
]);

export function historicalDatePrecision(value: string): string {
  return labels.get(value) ?? value;
}
