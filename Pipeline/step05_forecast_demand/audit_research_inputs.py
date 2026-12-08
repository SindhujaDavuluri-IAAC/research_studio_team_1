"""Reproducibly summarize the imported A160 and CEP9 synthetic demand files."""
import hashlib
import json
from pathlib import Path

from step05_forecast_demand.demand_dataset import errors, load, report

ROOT = Path('../Datasets/synthetic/a160_pseudo_demand_bcn_2025')
OUTPUT = Path('../Project Notes/references/DEMAND_INPUT_AUDIT_2DEC.json')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    result = {'source_revision': 'f942d10acdfffd91d81448680cf06c13011a359e',
              'interpretation': 'Synthetic scenario profiles; source sharing flags are assumptions, not verified consent or eligibility.', 'datasets': {}}
    for case in ('a160', 'cep9'):
        path = ROOT / f'{case}_hourly_demand_scenarios.csv'
        sidecar = path.with_suffix('.provenance.json')
        data = load(path)
        rows = report(data)
        if any(errors(series) for series in data.values()):
            raise SystemExit(f'{case} has a contract error; no audit written')
        result['datasets'][case] = {'file': str(path), 'sha256': sha(path), 'provenance_sha256': sha(sidecar), 'series': rows}
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Wrote 27 building-scenario checks to {OUTPUT}')


if __name__ == '__main__':
    main()
