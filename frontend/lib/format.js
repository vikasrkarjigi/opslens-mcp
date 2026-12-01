/** Display formatters shared across the console. */

/** Human-readable name of the reasoning engine behind the agents. */
export function engineLabel(health) {
  if (!health) return null;
  if (health.mock_llm) return "Rules engine";
  const model = health.llm_model || "LLM";
  // claude-sonnet-5-5 -> Claude Sonnet 5.5
  return model.replace(
    /^claude-([a-z]+)-(\d+)-(\d+)$/,
    (_, family, major, minor) => `Claude ${family[0].toUpperCase()}${family.slice(1)} ${major}.${minor}`
  );
}

/** Wall-clock time from a report's start to completion, e.g. "348 ms" or "4.2 s". */
export function reportDuration(report, digits = 1) {
  const seconds = (new Date(report.completed_at) - new Date(report.started_at)) / 1000;
  return seconds < 1 ? `${Math.round(seconds * 1000)} ms` : `${seconds.toFixed(digits)} s`;
}
