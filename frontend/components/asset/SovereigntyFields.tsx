'use client';

const JURISDICTIONS = ['IN', 'EU', 'US', 'SG', 'AE', 'GB', 'AU', 'CA', 'JP', 'BR'];
const RESIDENCY_REGIONS = [
  'ap-south-1',
  'eu-west-1',
  'eu-central-1',
  'us-east-1',
  'us-west-2',
  'ap-southeast-1',
  'me-central-1',
  'ca-central-1',
];
const SOVEREIGNTY_CLASSES = ['Standard', 'Sovereign', 'Top-Secret'];
const RISK_CATEGORIES = ['minimal', 'limited', 'high', 'unacceptable'];

type SovereigntyFieldsProps = {
  jurisdiction?: string;
  dataResidencyRegion?: string;
  sovereigntyClass?: string;
  euAiActRiskCategory?: string;
  dataSensitivity?: string;
  onChange: (updates: {
    jurisdiction?: string;
    data_residency_region?: string;
    sovereignty_class?: string;
    eu_ai_act_risk_category?: string;
    data_sensitivity?: string;
  }) => void;
  disabled?: boolean;
};

export function SovereigntyFields({
  jurisdiction,
  dataResidencyRegion,
  sovereigntyClass,
  euAiActRiskCategory,
  dataSensitivity,
  onChange,
  disabled,
}: SovereigntyFieldsProps) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '0.875rem' }}>
      <div>
        <label className="label" htmlFor="sf-jurisdiction">Jurisdiction</label>
        <select
          id="sf-jurisdiction"
          className="input"
          value={jurisdiction ?? ''}
          onChange={(e) => onChange({ jurisdiction: e.target.value || undefined })}
          disabled={disabled}
        >
          <option value="">— None —</option>
          {JURISDICTIONS.map((j) => <option key={j} value={j}>{j}</option>)}
        </select>
      </div>

      <div>
        <label className="label" htmlFor="sf-residency">Data residency region</label>
        <select
          id="sf-residency"
          className="input"
          value={dataResidencyRegion ?? ''}
          onChange={(e) => onChange({ data_residency_region: e.target.value || undefined })}
          disabled={disabled}
        >
          <option value="">— None —</option>
          {RESIDENCY_REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </div>

      <div>
        <label className="label" htmlFor="sf-sovereignty">Sovereignty class</label>
        <select
          id="sf-sovereignty"
          className="input"
          value={sovereigntyClass ?? ''}
          onChange={(e) => onChange({ sovereignty_class: e.target.value || undefined })}
          disabled={disabled}
        >
          <option value="">— None —</option>
          {SOVEREIGNTY_CLASSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <div>
        <label className="label" htmlFor="sf-risk">EU AI Act risk category</label>
        <select
          id="sf-risk"
          className="input"
          value={euAiActRiskCategory ?? ''}
          onChange={(e) => onChange({ eu_ai_act_risk_category: e.target.value || undefined })}
          disabled={disabled}
        >
          <option value="">— None —</option>
          {RISK_CATEGORIES.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </div>

      <div>
        <label className="label" htmlFor="sf-sensitivity">Data sensitivity</label>
        <select
          id="sf-sensitivity"
          className="input"
          value={dataSensitivity ?? ''}
          onChange={(e) => onChange({ data_sensitivity: e.target.value || undefined })}
          disabled={disabled}
        >
          <option value="">— None —</option>
          <option value="public">Public</option>
          <option value="internal">Internal</option>
          <option value="confidential">Confidential</option>
          <option value="restricted">Restricted</option>
        </select>
      </div>
    </div>
  );
}
