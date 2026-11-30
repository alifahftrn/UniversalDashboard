from django.db.models import Q
from django.shortcuts import get_object_or_404

from apps.accounts.access import get_user_role


def scope_objects(
    queryset,
    user,
    *,
    owner_lookup=None,
    granted_ids=None,
):
    if user is None:
        return queryset.none()

    if not user.is_authenticated:
        return queryset.none()

    if not user.is_active:
        return queryset.none()

    if get_user_role(user) is None:
        return queryset.none()

    condition = Q(pk__in=[])

    if owner_lookup:
        condition |= Q(
            **{owner_lookup: user.pk}
        )

    if granted_ids is not None:
        condition |= Q(
            pk__in=granted_ids
        )

    return queryset.filter(condition)


def get_scoped_object(
    queryset,
    user,
    resource_id,
    *,
    owner_lookup=None,
    granted_ids=None,
):
    scoped_queryset = scope_objects(
        queryset,
        user,
        owner_lookup=owner_lookup,
        granted_ids=granted_ids,
    )

    return get_object_or_404(
        scoped_queryset,
        pk=resource_id,
    )
