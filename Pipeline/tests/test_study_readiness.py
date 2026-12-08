from step01_select_host.study_readiness import draft, readiness


def candidate(name='First office', identifier='first'):
    return {'id': identifier, 'name': name, 'address': 'Barcelona', 'lat': 41.4, 'lon': 2.2}


def reviewed_case():
    case = draft(candidate())
    case['host'].update(coordinate_verified=True, catastro_reference='reference')
    case['roof'].update(geometry_reviewed=True, geometry_source='roof', lidar_source='lidar',
                        lidar_date='2023', usable_area_m2=100, existing_pv_status='existing_verified',
                        existing_and_proposed_separated=True)
    case['solar'].update(generation_role='new_proposal_verified', capacity_kwp=10, hourly_source='pvgis',
                         timestamps_reviewed=True, site_evaluation_eligible=True)
    case['demand'].update(source_origin='synthetic', hourly_source='profile', timestamps_reviewed=True,
                          site_evaluation_eligible=True)
    return case


def test_independent_candidates_start_unassessed():
    first = draft(candidate())
    second = draft(candidate('Second office', 'second'))
    first['host']['catastro_reference'] = 'one'
    assert second['host']['catastro_reference'] is None
    assert not readiness(first)['sharing']['ready']
    assert not readiness(second)['host_only']['ready']


def test_additional_generation_does_not_require_unknown_existing_capacity():
    case = reviewed_case()
    assert readiness(case)['host_only']['ready']
    assert not readiness(case)['sharing']['ready']
    case['solar']['generation_role'] = 'existing_verified'
    assert 'verified installed PV capacity' in readiness(case)['host_only']['missing']


def test_sharing_and_finance_have_independent_readiness_requirements():
    case = reviewed_case()
    case['sharing'].update(participants_identified=True, distance_and_connection_reviewed=True,
                           consent_recorded=True, allocation_terms_reviewed=True)
    assert readiness(case)['sharing']['ready']
    assert not readiness(case)['sharing_investment']['ready']
    case['finance'].update(panel_cost_source='estimate', applicable_tariff_source='tariff',
                           capital_and_ownership_reviewed=True)
    assert readiness(case)['sharing_investment']['ready']
    case['demand']['site_evaluation_eligible'] = False
    assert not readiness(case)['sharing_investment']['ready']


def test_no_coordinate_source_is_invented_for_missing_coordinates():
    case = draft({'id': 'new', 'name': 'New', 'address': 'Barcelona'})
    assert case['host']['coordinate_source'] is None
