from django.contrib.auth.forms import SetPasswordForm


class ResetUserPasswordForm(SetPasswordForm):

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)

        self.fields["new_password1"].label = (
            "New Password"
        )

        self.fields["new_password2"].label = (
            "Confirm New Password"
        )

        for field in self.fields.values():
            field.widget.attrs.update(
                {
                    "class": "form-control",
                    "autocomplete": "new-password",
                }
            )