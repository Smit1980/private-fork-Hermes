"""Small deterministic boundary around Hermes skills and permissions."""
from __future__ import annotations

from dataclasses import dataclass


TOPIC_SKILLS = {
    "Диспетчер": "dispatcher",
    "Руководитель": "executive-brief",
    "ПТО": "pto-document-review",
    "Сметы": "estimate-review",
    "Договоры": "contract-review",
    "Контрагенты": "counterparty-check",
    "Закупки": "procurement-review",
    "Совещания": "meeting-protocol",
    "Обучение": "training-coach",
    "AI-демо": "value-demo",
}

PERMISSIONS = {
    "analyze_internal_document": "auto",
    "transcribe_meeting": "auto",
    "compare_document_versions": "auto",
    "create_internal_draft": "auto",
    "write_audit_log": "auto",
    "update_internal_allowlisted_register": "confirm",
    "send_email": "confirm",
    "publish_message": "confirm",
    "modify_external_system": "confirm",
    "sign_or_accept_obligation": "deny",
    "initiate_payment": "deny",
    "delete_source_data": "deny",
}


@dataclass(frozen=True)
class PermissionDecision:
    allowed: bool
    confirmation_required: bool
    reason: str


def route_topic(topic: str) -> str:
    return TOPIC_SKILLS.get(topic, "dispatcher")


def authorize(action: str, *, stopped: bool = False) -> PermissionDecision:
    if stopped:
        return PermissionDecision(False, False, "Работа остановлена командой /stop")
    policy = PERMISSIONS.get(action, "deny")
    if policy == "auto":
        return PermissionDecision(True, False, "Внутреннее обратимое действие")
    if policy == "confirm":
        return PermissionDecision(True, True, "Требуется подтверждение пользователя")
    return PermissionDecision(False, False, "Действие запрещено политикой")

