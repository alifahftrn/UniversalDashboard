from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm


User = get_user_model()


class CreateUserForm(UserCreationForm):

    role = forms.ChoiceField(
        label="Role",
        required=True,
    )

    is_active = forms.BooleanField(
        label="Active account",
        required=False,
        initial=True,
    )

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "username",
            "email",
            "role",
            "password1",
            "password2",
            "is_active",
        )

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)

        choices = [
            ("", "Select role"),
            ("Editor", "Editor"),
            ("Viewer", "Viewer"),
        ]

        if actor.is_active and actor.is_superuser:
            choices.insert(1, ("Admin", "Admin"))

        self.fields["role"].choices = choices

        for field in self.fields.values():
            if not isinstance(
                field.widget,
                forms.CheckboxInput,
            ):
                field.widget.attrs.update(
                    {"class": "form-control"}
                )

        self.fields["role"].widget.attrs[
            "class"
        ] = "form-select"

        self.fields["is_active"].widget.attrs[
            "class"
        ] = "form-check-input"

    def clean_email(self):
        email = self.cleaned_data.get("email", "")
        return email.strip().lower()