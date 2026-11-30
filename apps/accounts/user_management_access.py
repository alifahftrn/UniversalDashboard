from apps.accounts.access import (
    ROLE_ADMIN,
    get_user_role,
)


def can_manage_user(actor, target):
    if get_user_role(actor) != ROLE_ADMIN:
        return False

    if actor.pk == target.pk:
        return False

    if target.is_superuser or target.is_staff:
        return False

    if actor.is_superuser:
        return True

    if target.groups.filter(
        name=ROLE_ADMIN
    ).exists():
        return False

    return True