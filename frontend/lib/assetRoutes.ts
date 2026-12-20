/** Stable links and labels for catalog assets (search results, analytics rows, discovery). */

export function hrefForSearchResult(item: { asset_type: string; id: string }): string | null {
  switch (item.asset_type) {
    case 'model':
      return `/models/${item.id}`;
    case 'dataset':
      return `/datasets/${item.id}`;
    case 'prompt':
      return `/prompts/${item.id}`;
    case 'artifact':
      return `/artifacts/${item.id}`;
    case 'application':
      return `/applications/${item.id}`;
    case 'tool':
      return `/tools/${item.id}`;
    case 'module':
      return `/modules/${item.id}`;
    case 'experiment_run':
      return `/experiments/${item.id}`;
    case 'evaluation_run':
      return `/evaluations/${item.id}`;
    case 'project':
      return `/admin/governance`;
    default:
      return null;
  }
}

export function labelForAssetType(t: string): string {
  const map: Record<string, string> = {
    model: 'Model',
    dataset: 'Dataset',
    prompt: 'Prompt',
    artifact: 'Artifact',
    application: 'Application',
    tool: 'Tool',
    module: 'Module',
    experiment_run: 'Experiment run',
    evaluation_run: 'Evaluation run',
    project: 'Project',
  };
  return map[t] ?? (t ? t.charAt(0).toUpperCase() + t.slice(1) : '');
}
