from apps.core.models import AuditLog


def record_user_event(
    *,
    actor,
    target,
    action,
    previous_role="",
    new_role="",
):
    if action not in AuditLog.Action.values:
        raise ValueError(
            "Unsupported audit action."
        )

    if actor.pk is None or target.pk is None:
        raise ValueError(
            "Audit accounts must have valid IDs."
        )

    if action == AuditLog.Action.CHANGE_ROLE:
        if previous_role not in AuditLog.Role.values:
            raise ValueError(
                "Invalid previous role."
            )

        if new_role not in AuditLog.Role.values:
            raise ValueError(
                "Invalid new role."
            )

        if previous_role == new_role:
            raise ValueError(
                "The role has not changed."
            )

    elif previous_role or new_role:
        raise ValueError(
            "Role details are only allowed for role changes."
        )

    return AuditLog.objects.create(
        actor_id=str(actor.pk),
        actor_username=actor.get_username(),
        target_id=str(target.pk),
        target_username=target.get_username(),
        action=action,
        previous_role=previous_role,
        new_role=new_role,
    )