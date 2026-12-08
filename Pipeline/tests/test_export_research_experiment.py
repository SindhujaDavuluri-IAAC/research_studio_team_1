import json

import pytest

from step09_publish_report.export_research_experiment import build, sha


def test_export_rejects_research_report_if_source_inputs_changed(tmp_path):
    paths = {}
    for key in ('case', 'prices', 'costs', 'planning_solar_csv', 'planning_demand_csv', 'evaluation_solar_csv', 'evaluation_demand_csv'):
        path = tmp_path / key; path.write_text(key, encoding='utf-8'); paths[key] = path
    report = {'case_id': 'a160_repeated_year_integration_demo', 'research_only': True, 'hypothetical': True,
              'energy_sharing_eligible': False, 'not_a_recommendation': True,
              'price_csv': str(paths['prices']), 'cost_csv': str(paths['costs']),
              'planning_source': {'solar_csv': str(paths['planning_solar_csv']), 'demand_csv': str(paths['planning_demand_csv'])},
              'evaluation_source': {'solar_csv': str(paths['evaluation_solar_csv']), 'demand_csv': str(paths['evaluation_demand_csv'])},
              'input_sha256': {k: sha(v) for k, v in paths.items()}}
    report_path = tmp_path / 'report.json'; report_path.write_text(json.dumps(report), encoding='utf-8')
    paths['prices'].write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError, match='inputs have changed'):
        build(report_path, paths['case'])


def test_export_refuses_report_that_is_not_research_only(tmp_path):
    path = tmp_path / 'report.json'; path.write_text(json.dumps({'case_id': 'a160_repeated_year_integration_demo', 'research_only': False}), encoding='utf-8')
    with pytest.raises(ValueError, match='labelled A160'):
        build(path, tmp_path / 'case.json')
