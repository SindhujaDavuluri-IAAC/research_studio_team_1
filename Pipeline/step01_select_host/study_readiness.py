"""Create and review a reusable office-study input record.

A map address is not a verified parcel, demand profile or investment result.
This module tracks missing case inputs; it does not run or authorize a model.
"""
import argparse
import json
import math
import re
from pathlib import Path


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def draft(candidate):
    candidate_id = candidate.get('id')
    if not isinstance(candidate_id, str) or not re.fullmatch(r'[a-z0-9_]+', candidate_id):
        raise ValueError('Candidate id must use lowercase letters, numbers and underscores')
    if not _text(candidate.get('name')) or not _text(candidate.get('address')):
        raise ValueError('Candidate name and address are required')
    lat, lon = candidate.get('lat'), candidate.get('lon')
    if lat is not None or lon is not None:
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('Coordinates must be a complete finite WGS84 latitude/longitude pair')
    return {
        'case_id': candidate_id, 'case_status': 'draft_unassessed',
        'host': {'name': candidate['name'], 'address': candidate['address'], 'building_use': candidate.get('kind'),
                 'lat': lat, 'lon': lon, 'coordinate_source': candidate.get('coordinate_provider', 'OpenStreetMap') if lat is not None else None,
                 'coordinate_verified': False, 'catastro_reference': None},
        'roof': {'geometry_source': None, 'lidar_source': None, 'lidar_date': None,
                 'usable_area_m2': None, 'existing_pv_status': 'unknown', 'installed_capacity_kwp': None,
                 'existing_and_proposed_separated': False, 'geometry_reviewed': False},
        'solar': {'generation_role': None, 'capacity_kwp': None, 'hourly_source': None,
                  'timestamps_reviewed': False, 'site_evaluation_eligible': False},
        'demand': {'source_origin': None, 'hourly_source': None, 'timestamps_reviewed': False,
                   'site_evaluation_eligible': False, 'measured_validation_available': False},
        'sharing': {'participants_identified': False, 'distance_and_connection_reviewed': False,
                    'consent_recorded': False, 'allocation_terms_reviewed': False},
        'finance': {'panel_cost_source': None, 'applicable_tariff_source': None,
                    'capital_and_ownership_reviewed': False},
    }


def readiness(case):
    """Return missing evidence by outcome; no status means legal approval."""
    host, roof, solar = case.get('host', {}), case.get('roof', {}), case.get('solar', {})
    demand, sharing, finance = case.get('demand', {}), case.get('sharing', {}), case.get('finance', {})
    roof_requirements = {
        'verified building coordinates': host.get('coordinate_verified') is True,
        'cadastral reference': _text(host.get('catastro_reference')),
        'reviewed roof geometry': roof.get('geometry_reviewed') is True and _text(roof.get('geometry_source')),
        'dated LiDAR source': _text(roof.get('lidar_source')) and _text(roof.get('lidar_date')),
        'positive usable roof area': _positive(roof.get('usable_area_m2')),
        'existing PV status and separate proposed generation': roof.get('existing_pv_status') in ('none_verified', 'existing_verified') and roof.get('existing_and_proposed_separated') is True,
    }
    if solar.get('generation_role') == 'existing_verified':
        roof_requirements['verified installed PV capacity'] = _positive(roof.get('installed_capacity_kwp'))
    solar_requirements = {
        'sourced hourly solar and valid capacity': _text(solar.get('hourly_source')) and _positive(solar.get('capacity_kwp')),
        'approved solar generation role': solar.get('generation_role') in ('existing_verified', 'new_proposal_verified'),
        'reviewed solar timestamps': solar.get('timestamps_reviewed') is True,
        'solar input eligible for site evaluation': solar.get('site_evaluation_eligible') is True,
    }
    demand_requirements = {
        'sourced hourly demand': _text(demand.get('source_origin')) and _text(demand.get('hourly_source')),
        'reviewed demand timestamps': demand.get('timestamps_reviewed') is True,
        'demand input eligible for site evaluation': demand.get('site_evaluation_eligible') is True,
    }
    sharing_requirements = {
        'identified participant inventory': sharing.get('participants_identified') is True,
        'reviewed distance and grid connection': sharing.get('distance_and_connection_reviewed') is True,
        'recorded participant consent': sharing.get('consent_recorded') is True,
        'reviewed allocation terms': sharing.get('allocation_terms_reviewed') is True,
    }
    financial_requirements = {
        'sourced panel cost': _text(finance.get('panel_cost_source')),
        'sourced applicable tariff': _text(finance.get('applicable_tariff_source')),
        'reviewed capital and ownership': finance.get('capital_and_ownership_reviewed') is True,
    }
    def missing(*groups):
        return [label for group in groups for label, satisfied in group.items() if not satisfied]
    host_missing = missing(roof_requirements, solar_requirements, demand_requirements)
    share_missing = host_missing + missing(sharing_requirements)
    return {'case_id': case.get('case_id'), 'host_only': {'ready': not host_missing, 'missing': host_missing},
            'sharing': {'ready': not share_missing, 'missing': share_missing},
            'host_investment': {'ready': not host_missing and not missing(financial_requirements),
                                'missing': host_missing + missing(financial_requirements)},
            'sharing_investment': {'ready': not share_missing and not missing(financial_requirements),
                                   'missing': share_missing + missing(financial_requirements)},
            'demand_validation_available': demand.get('measured_validation_available') is True,
            'note': 'Input-readiness checklist only; no engineering, legal, contractual or model-accuracy approval.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalogue', type=Path, default=Path('../website/data/candidate_offices.json'))
    parser.add_argument('--candidate', help='Candidate id to draft')
    parser.add_argument('--case', type=Path, help='Existing JSON case to review')
    args = parser.parse_args()
    if bool(args.candidate) == bool(args.case):
        parser.error('Choose exactly one of --candidate or --case')
    if args.candidate:
        catalogue = json.loads(args.catalogue.read_text(encoding='utf-8'))
        matches = [c for c in catalogue['buildings'] if c['id'] == args.candidate]
        if len(matches) != 1:
            raise SystemExit('Candidate not found uniquely in catalogue')
        case = draft(matches[0])
    else:
        case = json.loads(args.case.read_text(encoding='utf-8'))
    print(json.dumps({'case': case, 'readiness': readiness(case)}, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
