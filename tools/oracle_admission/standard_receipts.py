"""Rebind the existing construction/model receipt chain for the STANDARD admission successor.

This module performs no I/O. It accepts only the exact reviewed durable-admission
predecessor receipt bytes and the exact two-file STANDARD successor. Historical
receipt schemas are preserved: only existing sha256 / receipt_sha256 references
are updated. Guard and generic receipts remain byte-for-byte unchanged.
"""
import hashlib
import json

import standard_admission_patch

STANDARD_REVISION = standard_admission_patch.STANDARD_REVISION
CURRENT = standard_admission_patch.BEFORE

CONSTRUCTION_RECEIPT = '.worldifact-standard-construction.json'
MODEL_RECEIPT = '.worldifact-studio-execution-runtime.json'
GUARD_RECEIPT = '.worldifact-astra-guard.json'
GENERIC_RECEIPT = 'tools/codex/verified.json'

COMPLETION_SOURCES = frozenset((
    'server.py','codex_runner.py','blender_mcp.py','astra_spend_v2.py','completion_policy.py'))
PREBUILD_SOURCES = COMPLETION_SOURCES | {'prebuild_policy.py'}
PRICING_SOURCES = PREBUILD_SOURCES | {'studio_pricing.py','terminal_budget.py'}
CORE_SOURCES = frozenset((
    'server.py','codex_runner.py','blender_mcp.py','astra_spend_v2.py','completion_policy.py',
    'prebuild_policy.py','studio_pricing.py','terminal_budget.py','context_policy.py'))
RUNTIME_HELPERS = frozenset((
    'construction_policy.py','construction_payload.py','phased_controller.py',
    'runtime_controller.py','construction_health.py'))
SOURCES = CORE_SOURCES | RUNTIME_HELPERS
CHAIN_LAYOUT = {
    '.worldifact-model-completion.json': ('worldifact-reference-completion-v1', COMPLETION_SOURCES),
    '.worldifact-prebuild.json': ('worldifact-cabinet-prebuild-v1', PREBUILD_SOURCES),
    '.worldifact-terminal-budget-runtime.json': ('worldifact-terminal-budget-v1', PRICING_SOURCES),
    '.worldifact-studio-pricing-runtime.json': ('studio-pricing-v1', PRICING_SOURCES),
    '.worldifact-standard-context.json': ('worldifact-standard-context-v2', CORE_SOURCES),
}
CHAIN_RECEIPTS = frozenset(CHAIN_LAYOUT) | {GUARD_RECEIPT, GENERIC_RECEIPT}
ALL_RECEIPTS = CHAIN_RECEIPTS | {CONSTRUCTION_RECEIPT, MODEL_RECEIPT}
WRITES = frozenset(CHAIN_LAYOUT) | {CONSTRUCTION_RECEIPT, MODEL_RECEIPT}
GATES = ('offline_generic_pipeline','offline_cabinet_pipeline','offline_phased_standard_pipeline')


class ReceiptError(ValueError):
    pass


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    try:
        value = json.loads(raw.decode('utf-8'))
    except Exception:
        raise ReceiptError('receipt_json_invalid') from None
    if not isinstance(value, dict):
        raise ReceiptError('receipt_object_invalid')
    return value


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def successor_manifest(changed):
    if set(changed) != {'server.py','durable_admission.py'}:
        raise ReceiptError('unexpected_successor_files')
    after = dict(CURRENT)
    after.update({name:digest(raw) for name,raw in changed.items()})
    if after['server.py'] == CURRENT['server.py'] or after['durable_admission.py'] == CURRENT['durable_admission.py']:
        raise ReceiptError('successor_not_changed')
    return after


def validate_current(originals):
    if set(originals) != ALL_RECEIPTS:
        raise ReceiptError('receipt_set_invalid')
    current = CURRENT
    for name,(revision,coverage) in CHAIN_LAYOUT.items():
        proof = decode(originals[name])
        if proof.get('revision') != revision or proof.get('sha256') != {n:current[n] for n in coverage}:
            raise ReceiptError('chain_receipt_mismatch')
    construction = decode(originals[CONSTRUCTION_RECEIPT])
    if (construction.get('revision') != 'worldifact-standard-construction-v1'
            or construction.get('sha256') != {n:current[n] for n in SOURCES}
            or construction.get('receipt_sha256') != {n:digest(originals[n]) for n in CHAIN_RECEIPTS}
            or not all(construction.get(gate) is True for gate in GATES)):
        raise ReceiptError('construction_receipt_mismatch')
    model = decode(originals[MODEL_RECEIPT])
    if (model.get('revision') != 'studio-execution-v1'
            or model.get('sha256') != {n:current[n] for n in ('server.py','codex_runner.py','studio_execution.py')}
            or model.get('construction_receipt_sha256') != digest(originals[CONSTRUCTION_RECEIPT])
            or model.get('offline_model_pipeline') is not True
            or model.get('models') != ['astra','sol','luna']
            or model.get('modes') != ['standard','fast']):
        raise ReceiptError('model_receipt_mismatch')
    return True


def rebound(originals, changed):
    validate_current(originals)
    after = successor_manifest(changed)
    values = {}
    for name,(revision,coverage) in CHAIN_LAYOUT.items():
        proof = decode(originals[name])
        proof['sha256'] = {n:after[n] for n in coverage}
        values[name] = encoded(proof)
    construction = decode(originals[CONSTRUCTION_RECEIPT])
    construction['sha256'] = {n:after[n] for n in SOURCES}
    construction['receipt_sha256'] = {
        n: digest(values[n] if n in values else originals[n]) for n in CHAIN_RECEIPTS
    }
    values[CONSTRUCTION_RECEIPT] = encoded(construction)
    model = decode(originals[MODEL_RECEIPT])
    model['sha256'] = {n:after[n] for n in ('server.py','codex_runner.py','studio_execution.py')}
    model['construction_receipt_sha256'] = digest(values[CONSTRUCTION_RECEIPT])
    values[MODEL_RECEIPT] = encoded(model)
    if set(values) != WRITES:
        raise ReceiptError('receipt_write_set_invalid')
    return values


def validate_rebound(originals, changed, values):
    if set(values) != WRITES:
        raise ReceiptError('receipt_write_set_invalid')
    after = successor_manifest(changed)
    combined = {name:(values[name] if name in values else originals[name]) for name in ALL_RECEIPTS}
    for name,(revision,coverage) in CHAIN_LAYOUT.items():
        proof = decode(combined[name])
        if proof.get('revision') != revision or proof.get('sha256') != {n:after[n] for n in coverage}:
            raise ReceiptError('rebound_chain_invalid')
    construction = decode(combined[CONSTRUCTION_RECEIPT])
    if (construction.get('sha256') != {n:after[n] for n in SOURCES}
            or construction.get('receipt_sha256') != {n:digest(combined[n]) for n in CHAIN_RECEIPTS}):
        raise ReceiptError('rebound_construction_invalid')
    model = decode(combined[MODEL_RECEIPT])
    if (model.get('sha256') != {n:after[n] for n in ('server.py','codex_runner.py','studio_execution.py')}
            or model.get('construction_receipt_sha256') != digest(combined[CONSTRUCTION_RECEIPT])):
        raise ReceiptError('rebound_model_invalid')
    if combined[GUARD_RECEIPT] != originals[GUARD_RECEIPT] or combined[GENERIC_RECEIPT] != originals[GENERIC_RECEIPT]:
        raise ReceiptError('immutable_receipt_changed')
    return True
