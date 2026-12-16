"""Frozen columns of the pre-retirement OCPP capture schema (0027)."""

LEGACY_OCPP_COLUMNS = {
    'ocpp_certificaterecord': 'certificate_type charger_id expires_at fingerprint id status updated_at',
    'ocpp_charger': 'active authority_cutover_at authorization_mode connected_at connection_token_hash enrolled_at id identity node_id protocol_mode station_model_id',
    'ocpp_chargerconnection': 'channel_name charger_id connected_at heartbeat_interval_seconds id last_seen_at lease_expires_at protocol',
    'ocpp_chargertimelineprogress': 'charger_id historical_events_seen id last_received_at newest_event_at observed_events state updated_at',
    'ocpp_chargervariable': 'attribute_type charger_id component id mutable updated_at value variable',
    'ocpp_chargingprofile': 'active charger_id id kind payload purpose remote_id stack_level updated_at',
    'ocpp_compatibilityevidence': 'action charger_id charger_identity details id kind observed_at protocol unique_id',
    'ocpp_connector': 'charger_id id number status',
    'ocpp_inboundprotocolrequest': 'action charger_id completed_at direction domain_identity error_code error_description error_details fingerprint id identity_key received_at replay_generation replay_policy request_payload response_kind response_payload stale_at status unique_id version',
    'ocpp_meterreadingbatch': 'charger_id evse_id id payload protocol received_at reported_at',
    'ocpp_metervalue': 'id measurand multiplier sampled_at source_fingerprint transaction_id unit value',
    'ocpp_monitoringrecord': 'charger_id component event_type id occurred_at payload reported_at severity variable',
    'ocpp_notificationrecord': 'action charger_id id payload received_at reported_at',
    'ocpp_ocpppolicy': 'card_mode charger_admission_mode id protocol_mode updated_at',
    'ocpp_ocpptransaction': 'account_id charger_id connector_id energy_derived_revision energy_kwh historical id id_tag last_activity_at meter_evidence_revision meter_start meter_stop recovery_clear_reason recovery_cleared_at recovery_state remote_id started_at stopped_at',
    'ocpp_operationalstatusrecord': 'charger_id id kind occurred_at payload reported_at source_action status',
    'ocpp_protocoloperation': 'action attempt_count attempt_token charger_id completed_at created_at delivery_owner direction error_code error_description first_attempt_at id last_attempt_at last_delivery_error reconciled_at reconciliation_basis reconciliation_checked_at reconciliation_resolution recovery_policy request_payload response_payload status unique_id version',
    'ocpp_reservation': 'charger_id connector_id expires_at id id_tag remote_id status updated_at',
    'ocpp_stationmodel': 'family id integration_notes model preferred_protocol vendor',
}
