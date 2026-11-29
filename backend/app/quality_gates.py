import json
import os
from dataclasses import dataclass, field
from pathlib import Path


def one_pass_enabled():
    return os.environ.get('ONE_PASS_DELIVERY', 'false').strip().lower() in {
        '1', 'true', 'yes', 'on',
    }


@dataclass(frozen=True)
class GateResult:
    gate_id: str
    stage: str
    status: str
    code: str
    message: str
    retryable: bool
    hard: bool
    attempt: int
    max_attempts: int
    evidence: tuple = ()


@dataclass(frozen=True)
class Issue:
    code: str
    stage: str
    severity: str
    message: str
    scope: str
    evidence: tuple = ()
    refs: tuple = ()


@dataclass(frozen=True)
class RepairAction:
    issue_code: str
    level: int
    handler: object
    max_attempts: int


@dataclass(frozen=True)
class RepairOutcome:
    issue: Issue
    action: RepairAction
    status: str
    attempts: tuple
    result: object
    receipt: dict


@dataclass(frozen=True)
class ReworkOutcome:
    result: object
    gate: GateResult
    attempts: tuple


def _changed(before, after):
    if not isinstance(after, dict):
        return after != before
    if after.get('removed') or after.get('repaired') or after.get('patches'):
        return True
    before_body = before.get('body') if isinstance(before, dict) else None
    return 'body' in after and after.get('body') != before_body


class RepairEngine:
    def __init__(self, receipt_path):
        self.receipt_path = Path(receipt_path)
        self.actions = {}

    def register(self, code, handler, level=0, max_attempts=2):
        self.actions[code] = RepairAction(code, level, handler, max_attempts)

    def repair(self, issue, context):
        action = self.actions.get(issue.code)
        if action is None:
            action = RepairAction(issue.code, 3, None, 1)
        attempts = []
        result = context
        status = 'blocked'
        if action.handler is not None:
            for index in range(action.max_attempts):
                result = action.handler(issue, result)
                attempts.append({'attempt': index + 1, 'code': issue.code})
                if _changed(context, result):
                    status = 'repaired'
                    break
        receipt = {
            'issue': issue.code,
            'stage': issue.stage,
            'status': status,
            'attempts': attempts,
            'level': action.level if status == 'repaired' else 3,
            'policy': '不得生成新证据；证据类修复只能替换为真实原句或删除',
        }
        self.receipt_path.parent.mkdir(parents=True, exist_ok=True)
        previous = []
        if self.receipt_path.is_file():
            previous = json.loads(self.receipt_path.read_text(encoding='utf-8'))
        previous.append(receipt)
        self.receipt_path.write_text(
            json.dumps(previous, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        return RepairOutcome(
            issue,
            RepairAction(issue.code, receipt['level'], action.handler, action.max_attempts),
            status,
            tuple(attempts),
            result,
            receipt,
        )


def run_rework(stage, operation, max_attempts):
    attempts = []
    feedback = ''
    result = None
    gate = None
    for index in range(max_attempts):
        result, gate = operation(index, feedback)
        if not isinstance(gate, GateResult):
            raise TypeError('rework operation must return GateResult')
        attempts.append(gate)
        if gate.status == 'pass':
            return ReworkOutcome(result, gate, tuple(attempts))
        if not gate.retryable:
            break
        feedback = f'{gate.code}: {gate.message}'
    return ReworkOutcome(result, gate, tuple(attempts))