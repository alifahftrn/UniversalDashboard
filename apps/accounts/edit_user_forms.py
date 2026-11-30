from django import forms
from django.contrib.auth import get_user_model

from apps.accounts.access import ROLE_PRIORITY


User = get_user_model()


class EditUserForm(forms.ModelForm):

    role = forms.ChoiceField(
        label="Role",
        required=True,
    )

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "email",
            "role",
        )

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)

        choices = [
            ("", "Select role"),
            ("Editor", "Editor"),
            ("Viewer", "Viewer"),
        ]

        if actor.is_active and actor.is_superuser:
            choices.insert(
                1,
                ("Admin", "Admin"),
            )

        self.fields["role"].choices = choices

        assigned_roles = set(
            self.instance.groups.values_list(
                "name",
                flat=True,
            )
        )

        current_role = next(
            (
                role
                for role in ROLE_PRIORITY
                if role in assigned_roles
            ),
            "",
        )

        self.initial["role"] = current_role

        for field in self.fields.values():
            field.widget.attrs.update(
                {"class": "form-control"}
            )

        self.fields["role"].widget.attrs[
            "class"
        ] = "form-select"

    def clean_email(self):
        email = self.cleaned_data.get(
            "email",
            "",
        )

        return email.strip().lower()